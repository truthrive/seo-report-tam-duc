"""Số liệu cho báo cáo PDF tổng hợp của một tháng (trang Báo cáo › Tháng). Đọc SQLite đã lưu + GA4 Data API
(miễn phí); không gọi DataForSEO / AI. Mỗi khối lỗi thì trả {"error"} hoặc None để các khối khác vẫn có."""
from datetime import date, timedelta

from . import report as RP


def _months_back(ws: date, n: int) -> list[tuple[date, date]]:
    out, d = [], ws
    for _ in range(n):
        e = (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        out.append((d, e))
        d = (d - timedelta(days=1)).replace(day=1)
    return out[::-1]


def _site_movers(con, site: str, cur, prev, n: int = 8):
    def q(s, e):
        return {u: c for u, c in con.execute(
            """SELECT u.url, SUM(d.clicks) FROM gsc_page_daily d JOIN page_url pu ON pu.page_id = d.page_id
               JOIN urls u ON u.id = pu.url_id WHERE u.site = ? AND d.date BETWEEN ? AND ? GROUP BY u.id""",
            (site, s.isoformat(), e.isoformat()))}
    a, b = q(*cur), q(*prev)
    mv = [{"url": u, "clicks": a.get(u, 0), "prev": b.get(u, 0), "diff": a.get(u, 0) - b.get(u, 0)}
          for u in set(a) | set(b) if max(a.get(u, 0), b.get(u, 0)) >= RP.MIN_CLICKS_FOR_MOVERS]
    return (sorted([x for x in mv if x["diff"] > 0], key=lambda x: -x["diff"])[:n],
            sorted([x for x in mv if x["diff"] < 0], key=lambda x: x["diff"])[:n])


def _brand(con, site: str, terms: list[str], s: date, e: date) -> list[int]:
    rows = con.execute(
        """SELECT qq.text, SUM(d.clicks) FROM gsc_query_daily d JOIN pages p ON p.id = d.page_id
           JOIN queries qq ON qq.id = d.query_id WHERE p.site = ? AND d.date BETWEEN ? AND ? GROUP BY d.query_id""",
        (site, s.isoformat(), e.isoformat())).fetchall()
    b = sum(c for t, c in rows if any(x in (t or "").lower() for x in terms))
    return [b, sum(c for _, c in rows) - b]


def _ga4(cfg, con, cur, prev) -> dict:
    from . import ai_classifier as AC
    from . import auth, ga4_query
    from .ai_analytics import AIAnalytics, Filters
    client = ga4_query.GA4Client(auth.build_ga4_data(auth.get_credentials(cfg, need=auth.ALL_SCOPES)),
                                 cfg.ga4_property, con)
    aa = AIAnalytics(client)

    def side(s, e):
        ch = client.run(["sessionDefaultChannelGroup"], ["sessions", "keyEvents", "engagedSessions"], s, e,
                        limit=500).rows
        tot = client.run([], ["ecommercePurchases", "purchaseRevenue", "userEngagementDuration", "screenPageViews"],
                         s, e).rows
        ai = client.run([], ["sessions"], s, e, aa._ai(Filters())).rows
        ke = client.run(["eventName"], ["keyEvents"], s, e, order_by="keyEvents", limit=30).rows
        ev = client.run(["eventName"], ["eventCount", "sessions"], s, e, order_by="eventCount", limit=200).rows
        return {"channels": ch, "total": tot[0] if tot else {}, "ai": ai[0]["sessions"] if ai else 0,
                "key_events": {r["eventName"]: r["keyEvents"] for r in ke if r["keyEvents"]},
                "events": {r["eventName"]: (r["eventCount"], r["sessions"]) for r in ev}}
    out = {"cur": side(*cur), "prev": side(*prev)}
    out["landing"] = client.run(["landingPagePlusQueryString"], ["sessions", "keyEvents"], *cur,
                                AC.channel_filter("Organic Search"), order_by="sessions", limit=10).rows
    try:
        src = aa.sources(*cur)["data"].get("sources", [])[:6]
        old = {x["source"]: x["sessions"] for x in aa.sources(*prev)["data"].get("sources", [])}
        out["ai_sources"] = [{**x, "prev": old.get(x["source"], 0)} for x in src]
    except Exception:  # noqa: BLE001
        out["ai_sources"] = []
    return out


def collect(cfg, con, rep, today: date | None = None) -> dict:
    """rep: WeeklyReport tháng (report.build_month), để số GSC trùng với màn Báo cáo."""
    today = today or date.today()
    site = cfg.site_url
    (ws, we), (ps, pe) = rep.week, rep.prev_week
    ga_end = min(we, today - timedelta(days=1))
    ga_prev_end = min(pe, ps + (ga_end - ws)) if ga_end < we else pe  # tháng chưa hết: so cùng số ngày
    d: dict = {"rep": rep, "cur": (ws, we), "prev": (ps, pe), "ga_cur": (ws, ga_end), "ga_prev": (ps, ga_prev_end)}

    def safe(key, fn):
        try:
            d[key] = fn()
        except (Exception, SystemExit) as e:  # noqa: BLE001
            d[key] = {"error": str(e)[:200]}

    safe("movers", lambda: _site_movers(con, site, (ws, we), (ps, pe)))
    terms = [t.lower() for t in cfg.keywords.brand_terms]
    safe("brand", lambda: {"terms": terms, "cur": _brand(con, site, terms, ws, we),
                           "prev": _brand(con, site, terms, ps, pe)} if terms else None)

    def aio_months():
        from . import ai_gsc_import as G
        if not G.imports(con, site):
            return None
        rows = []
        for s, e in _months_back(ws, 4):
            e = min(e, we)
            t = G.period_total(con, site, s, e)
            rows.append({"label": f"T{s.month}/{s:%y}", "impressions": t["impressions"], "clicks": t.get("clicks"),
                         "covered": t["covered"],
                         "days": t["days"], "web": sum(G.web_daily(con, site, s, e).values())})
        return rows
    safe("aio_months", aio_months)
    if cfg.ga4_property:
        safe("ga4", lambda: _ga4(cfg, con, d["ga_cur"], d["ga_prev"]))

    from .web_dashboard import index_snapshot, rank_snapshot
    end = min(we, rep.data_until)
    safe("rank", lambda: rank_snapshot(con, site, end))

    def ranked():
        from . import rank as R
        kws = [k for k in R.primary_keywords(con, site, end) if not k.get("draft") and k.get("rank") is not None]
        return sorted(({"keyword": k["keyword"], "rank": k["rank"], "url": k.get("ranking_url") or k.get("url")}
                       for k in kws), key=lambda x: (x["rank"], x["keyword"]))[:20]
    safe("ranked", ranked)

    safe("index", lambda: index_snapshot(con, site))

    def local():
        """Local SEO trong tháng: số hồ sơ Google Maps (lượt xem, gọi, chỉ đường), đánh giá mới, top 3 Bản đồ, bảng
        chấm tiêu chuẩn (tình trạng hiện tại, không dựng lại theo tháng)."""
        from . import gbp as G
        from . import gbp_reviews as GR
        from . import local_branches as LB
        from . import local_standard as LS
        locs = G.linked(con)
        if not locs:
            return None
        names = [x["name"] for x in locs]
        cmp_ = LB.compare(con, locs, site, period=(ws, we), prev=(ps, pe), today=today)
        sc = LS.scorecard(con, site, locs, today)
        acts = ("CALL_CLICKS", "BUSINESS_DIRECTION_REQUESTS", "WEBSITE_CLICKS")
        return {"now": G.totals(con, names, ws, we), "prev": G.totals(con, names, ps, pe), "acts": acts,
                "rows": sorted(cmp_["rows"], key=lambda r: -r["views"]), "reviews": cmp_["totals"]["reviews"],
                "reviews_prev": LB.review_block(GR.rows(con, names), ps, pe),
                "pack": sc["local_pack"], "groups": LS.group_counts(LS.rows_for(sc)),
                "group_titles": {g["key"]: g["title"] for g in LS.standard()["groups"]},
                "todos": LS.todo_items(sc)[:10]}
    safe("local", local)

    def okr():
        from . import okr as O
        if not O.items(con):
            return None
        return O.overview(con, today, (ws, we))
    safe("okr", okr)
    return d
