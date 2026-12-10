"""Màn Tổng quan: nhịp số liệu của website theo khoảng 7 / 28 / 90 ngày gần nhất (so với cùng số ngày liền trước).

Khác Báo cáo (bản chốt theo tuần / tháng để gửi đi): Tổng quan gom mọi nguồn vào một màn để theo dõi hằng ngày:
các khối xếp theo nhóm menu: Report (KPI, OKR) · Website (GSC, GA4, Local SEO) · Keywords SEO (thứ hạng) · AI & GEO
(AI Overview, truy cập từ AI, AI Prompts, Thương hiệu) · Technical SEO (điểm, index, tốc độ) · Content SEO (Ưu tiên,
Đã làm, Content Decay) · Backlink SEO. Số GSC / rank / index / OKR đọc từ SQLite nên hiện ngay; GA4 và KPI tải nền.
"""
import re
from datetime import date, timedelta

from . import access as A
from . import ai_format as F
from . import keywords as K
from . import rank as R
from . import ui_theme as T
from .report import change

WINDOWS = (7, 28, 90)
AI_PURPLE = "#7C3AED"


def windows(end: date, days: int) -> tuple[tuple[date, date], tuple[date, date]]:
    """(kỳ này, kỳ trước): `days` ngày đến hết `end`, và cùng số ngày liền trước."""
    cur = (end - timedelta(days=days - 1), end)
    return cur, (cur[0] - timedelta(days=days), cur[0] - timedelta(days=1))


def buckets(cur: tuple[date, date], days: int) -> list[tuple[date, date]]:
    """Các điểm của biểu đồ nhỏ: mỗi ngày một điểm, phủ đúng cả kỳ (7 / 28 / 90 điểm). Không gộp theo tuần: 90 ngày
    không chia hết cho 7, gộp tuần thì hoặc có một tuần thiếu ngày (cột thấp giả), hoặc phải bỏ bớt ngày (biểu đồ lệch
    với số tổng). Kỳ so sánh cùng số ngày nên điểm thứ i của hai kỳ là hai ngày cách nhau đúng `days` ngày.
    `days` giữ trong chữ ký cho các chỗ gọi cũ."""
    out, d = [], cur[0]
    while d <= cur[1]:
        out.append((d, d))
        d += timedelta(days=1)
    return out


def fill_days(daily: dict, lo: date, hi: date, zero=0) -> dict:
    """Số theo ngày cho PD.group: ngày từ ngày đầu có số tới `hi` mà nguồn không trả dòng nào là 0 (không có lượt
    nào); ngày trước ngày đầu có số giữ trống (khúc không có số vẽ khoảng trống, không phải 0)."""
    if not daily:
        return {}
    out = dict(daily)
    d = max(lo, min(daily))
    while d <= hi:
        out.setdefault(d, zero)
        d += timedelta(days=1)
    return out


def series(daily: dict, ax: dict, i: int | None = None) -> tuple[list, list]:
    """(kỳ này, kỳ so sánh) theo khúc của trục PD.axis, cộng số theo ngày (v[i] khi số ngày là bộ nhiều số)."""
    from . import periods as PD
    one = {d: (v if i is None or v is None else v[i]) for d, v in daily.items()}
    return PD.group(one, ax["cur"]), PD.group(one, ax["prev"])


def gsc_daily(con, site: str, lo: date, hi: date) -> dict[date, tuple[int, int]]:
    rows = con.execute("SELECT date, clicks, impressions FROM gsc_site_daily WHERE site = ? AND date BETWEEN ? AND ?",
                       (site, lo.isoformat(), hi.isoformat())).fetchall()
    return {date.fromisoformat(d): (c or 0, i or 0) for d, c, i in rows}


def rank_snapshot(con, site: str, end: date) -> dict:
    """Ô Thứ hạng ở Tổng quan, tính giống màn Thứ hạng: Top 3 / 5 / 10 trên tổng số từ khóa (mỗi từ khóa một lần,
    ưu tiên bộ Cam kết); lên / rớt hạng so với lần check trước của chính từ khóa đó, kể cả khi một phía nằm ngoài độ
    sâu check (vào top N / rớt khỏi top N). Không có "Top 30": từ khóa chỉ check top 10 mà không thấy thì không biết
    có trong top 30 hay không."""
    from .report import rank_change
    kws = [k for k in R.primary_keywords(con, site, end) if not k.get("draft")]  # bộ Nháp chưa tính
    checked = [k for k in kws if k["date"]]
    ranked = [k["rank"] for k in checked if k["rank"] is not None]
    moves = [rank_change(k["date"], k["rank"], k["last_depth"], k["prev"], k["prev_depth"])[2] for k in checked]
    return {"total": len(kws), "checked": len(checked), "last": max((k["date"] for k in checked), default=None),
            "top3": sum(r <= 3 for r in ranked), "top5": sum(r <= 5 for r in ranked),
            "top10": sum(r <= 10 for r in ranked),
            "up": sum(m > 0 for m in moves), "down": sum(m < 0 for m in moves)}


def index_snapshot(con, site: str) -> dict:
    """Lần kiểm tra mới nhất của mỗi URL: số đã index (verdict PASS) và các lý do chưa index nhiều nhất."""
    from . import indexing as IX
    IX.ensure_tables(con)
    rows = con.execute(
        """SELECT c.verdict = 'PASS', c.coverage, COUNT(*) FROM index_checks c JOIN urls u ON u.id = c.url_id
           JOIN (SELECT url_id, MAX(checked_at) m FROM index_checks GROUP BY url_id) l
             ON l.url_id = c.url_id AND l.m = c.checked_at
           WHERE u.site = ? GROUP BY 1, 2 ORDER BY 3 DESC""", (site,)).fetchall()
    bad = [(cov, n) for ok, cov, n in rows if not ok]
    return {"total": sum(n for *_, n in rows), "ok": sum(n for ok, _, n in rows if ok),
            "fix": sum(n for cov, n in bad if not IX.intentional(cov)),  # cùng cách chia với màn Index
            "rows": [(cov, n) for cov, n in bad if not IX.intentional(cov)][:3]}


def kpi_rank_line(p: dict | None) -> str:
    """Dòng Top N theo KPI (bộ cam kết, lần check cuối của tháng dự án) cho ô Thứ hạng, để người xem không lẫn với
    Top N theo lần check mới nhất ở trên. Trả "" khi không có KPI thứ hạng."""
    from . import kpi as KP
    if not p or not p.get("months"):
        return ""
    months = [m for m in p["months"] if m["status"] != "future"]
    if not months:
        return ""
    m = next((x for x in months if x["status"] == "running"), months[-1])
    parts = []
    for line in p["lines"]:
        ch = (m.get("checks") or {}).get(KP.line_id(line))
        if line["kind"] != "rank" or not ch or not ch.get("checked") or not ch.get("total"):
            continue
        name = ("Đạt Top mục tiêu" if line.get("mode") == "own" else
                f"Top {line['top']}" + (" (bộ riêng)" if line.get("mode") == "per_tier" else ""))
        parts.append(f"{name} <b>{ch['count']}/{ch['total']}</b>")
    if not parts:
        return ""
    when = "lần check mới nhất trong tháng, tháng đang chạy" if m["status"] == "running" else "lần check cuối tháng"
    return f"Theo KPI tháng dự án {m['n']} (bộ cam kết, {when}): " + " · ".join(parts)


def kpi_rank_value(p: dict | None) -> tuple[str, str] | None:
    """(nhãn, số) gọn cho dòng KPI thứ hạng: ("KPI tháng 1", "Top 3 <b>9/50</b> · Top 10 <b>15/50</b>")."""
    line = kpi_rank_line(p)
    if not line:
        return None
    m = re.search(r"tháng dự án (\d+)", line)
    return (f"KPI tháng {m.group(1)}" if m else "KPI"), line.split("): ", 1)[-1]


def kpi_counts(p: dict | None) -> tuple[int, int, int, bool] | None:
    """(số cam kết đang đạt / đã đạt, số cam kết có mục tiêu tháng này, số tháng dự án, tháng đang chạy?) của tháng
    dự án đang chạy (hoặc tháng gần nhất đã chốt), cùng cách chấm với khối KPI (KP.status). None khi chưa có KPI."""
    from . import kpi as KP
    if not p or not p.get("months"):
        return None
    months = [m for m in p["months"] if m["status"] != "future"]
    if not months:
        return None
    m = next((x for x in months if x["status"] == "running"), months[-1])
    running = m["status"] == "running"
    ok = total = 0
    for line in p["lines"]:
        ch = (m.get("checks") or {}).get(KP.line_id(line))
        if not ch or ch.get("target") is None:
            continue
        total += 1
        ok += KP.status(ch, running)[1] == "green"
    return ok, total, m["n"], running


def build_dashboard_page(ui, cfg, connect, user, ctx: dict, days: int,
                         cur: tuple[date, date] | None = None, prev: tuple[date, date] | None = None) -> None:
    """days: kỳ N ngày gần nhất. cur / prev: kỳ tự chọn và kỳ so sánh (thay cho `days`) từ thanh chọn kỳ; mã kỳ và
    cách so (ctx["dash_code"] / ctx["dash_compare"]) dùng để đặt tên kỳ so sánh và dời kỳ cho nguồn trễ hơn GSC."""
    from nicegui import background_tasks, run

    from . import periods as PD
    site = cfg.site_url
    code = (ctx or {}).get("dash_code") or f"d{days}"
    cmp = (ctx or {}).get("dash_compare") or "prev"
    with connect() as c:
        end = K.latest_date(c, site)
        if cur is None or prev is None:
            cur, prev = windows(end, days)
        days = (cur[1] - cur[0]).days + 1
        lo, hi = min(prev[0], cur[0]), max(prev[1], cur[1])
        daily = gsc_daily(c, site, lo, hi)
        gsc_first = (ctx or {}).get("earliest")
        if gsc_first is None:
            first = c.execute("SELECT MIN(date) FROM gsc_site_daily WHERE site = ?", (site,)).fetchone()[0]
            gsc_first = date.fromisoformat(first) if first else None
        rank = rank_snapshot(c, site, end)
        from . import okr as O
        try:
            okr = O.overview(c, date.today()) if O.items(c) else None
        except Exception:  # noqa: BLE001  (sheet OKR chưa đồng bộ)
            okr = None
    # Trục biểu đồ: theo ngày tới ~3 tháng, theo tuần / tháng cho kỳ dài; kỳ so sánh cùng số điểm (nét đứt)
    ax = PD.axis(cur, prev)
    bks, labels = ax["cur"], ax["labels"]
    unit = PD.GRAIN_NAME[ax["grain"]]
    ed = A.can_edit(user)
    cl = A.is_client(user)  # khách hàng: chỉ số người đọc cần, không số vận hành / nội bộ
    # Kỳ so sánh bắt đầu trước ngày đầu có số GSC: % thay đổi phóng đại, không hiện (ghi lý do ở dòng phụ)
    gsc_note = PD.thin_note(cur, prev, gsc_first)
    T.page_header(ui, "space_dashboard", "Tổng quan", f"{PD.label(cur)} so với {PD.label(prev)}")
    span = f"{PD.label(cur, short=True)}, so với {PD.label(prev, short=True)}"
    def total(s, e, i):
        return sum(v[i] for d, v in daily.items() if s <= d <= e)

    clicks, clicks_prev = total(*cur, 0), total(*prev, 0)
    click_series = series(fill_days(daily, lo, hi, (0, 0)), ax, 0)
    impr, impr_prev = total(*cur, 1), total(*prev, 1)
    state = {"ga4": None, "loading": True}
    kstate: dict = {"p": None}
    prev_label = PD.cmp_name(cmp, prev)
    from . import dash_widgets as W
    from . import kpi as KP
    with connect() as c:
        kws = [k for k in R.primary_keywords(c, site, end) if not k.get("draft")]
        tops = {k["id"]: k.get("top_target") for k in kws}
        rank_hist = R.history_of(c, tops, limit=12, period="week")
        rank_by = "tuần"
        if len(rank_hist) < 4:  # mới check vài tuần: mỗi lần check một cột cho đủ nhịp
            rank_hist, rank_by = R.history_of(c, tops, limit=12, period="check"), "lần check"
        # Điểm có quá ít từ khóa đã có số (dưới ngưỡng của màn Thứ hạng) thì tỷ lệ không đại diện (vd 1 từ khóa Top 3
        # = 100%): không vẽ, ghi chú số điểm đã ẩn
        from .rank_dashboard import MIN_COVERAGE
        thin = [h for h in rank_hist if (h["checked"] or 0) < MIN_COVERAGE * len(tops)]
        rank_hist = [h for h in rank_hist if h not in thin]
        kv = KP.version_at(KP.versions(c), date.today())

    def delta(now, before):
        d = change(now, before)
        return F.delta_pct(d, before), T.good_of(d)

    from .rank_dashboard import kpis as rank_tiers
    tiers = rank_tiers(kws)["tiers"]  # vào / rời Top N so với lần check trước

    def jump(text: str, icon: str, tone: str, target: str):
        b = ui.element("button").classes(f"sr-db-jump {tone}").props('type="button"')
        b.on("click", lambda: ui.run_javascript(
            f"document.getElementById('{target}')?.scrollIntoView({{behavior: 'smooth', block: 'start'}})"))
        with b:
            ui.icon(icon, size="16px").props('aria-hidden="true"')
            ui.label(text)
            ui.icon("south", size="14px").props('aria-hidden="true"')

    @ui.refreshable
    def summary():
        """Một dòng dưới tiêu đề: việc cần xử lý (team) và KPI tháng dự án (khi có), bấm để cuộn xuống khối đó. Hai
        khối này nằm sau 3 hàng chỉ số SEO nên cần một lối tắt ngay đầu trang."""
        if cl:
            with ui.element("div").classes("sr-db-summary"):
                with ui.element("div").classes("sr-db-jump info"):
                    ui.icon("schedule", size="16px").props('aria-hidden="true"')
                    ui.label(f"Số liệu Google đến {end:%d/%m/%Y}")
            return

    summary()

    def pct_text(x):
        return f"{x * 100:.1f}%".replace(".", ",") if x is not None else "–"

    from . import dash_extra as X
    with connect() as c:
        pos_now, pos_prev = X.avg_position(c, site, *cur), X.avg_position(c, site, *prev)
        loc = X.local(c, cur, prev, code, cmp)

    # Thứ tự khối theo nhóm menu: Report → Website → Keywords SEO

    # ================= Keywords SEO: thứ hạng =================
    @ui.refreshable
    def rank_row():
        """Thứ hạng (lần check mới nhất của mỗi từ khóa, không theo kỳ cuộn). Top N trên mọi từ khóa theo dõi (bỏ bộ
        Nháp), ghi rõ số đã check. KPI theo bộ cam kết ở khối KPI (nhóm Report), không nhắc lại ở đây."""
        sub = ((f"Lần check mới nhất {date.fromisoformat(rank['last']):%d/%m} · {rank['total']} từ khóa" if cl else
                f"Lần check mới nhất {date.fromisoformat(rank['last']):%d/%m} · đã check {rank['checked']}/"
                f"{rank['total']} từ khóa · không theo kỳ ngày đang chọn") if rank["last"] else "Chưa có lần check nào")
        W.group_head(ui, "Thứ hạng từ khóa", "leaderboard", sub, "/rank", "Thứ hạng")
        if not rank["checked"]:
            with W.card(ui, "Thứ hạng", "leaderboard"):
                ui.label("Đội SEO đang chuẩn bị số liệu này." if T.client_view() else
                         "Thêm từ khóa và đặt lịch check ở màn Từ khóa & Thứ hạng.").classes("text-sm muted")
            return
        n = rank["total"]
        with ui.element("div").classes("sr-db-rank3 two"):
            with W.card(ui, "Chỉ số chính", "insights", extra="sr-db-minicard"):
                W.mini_row(ui, "emoji_events", "green", "Top 3", f"{rank['top3']}/{n}",
                           sub=f"vào {tiers[3]['enter']} · rời {tiers[3]['leave']}", ratio=rank["top3"] / n,
                           info=("Số từ khóa ở vị trí 1–3 trên Google, lần check mới nhất của mỗi từ khóa.",))
                W.mini_row(ui, "workspace_premium", "blue", "Top 5", f"{rank['top5']}/{n}",
                           sub=f"vào {tiers[5]['enter']} · rời {tiers[5]['leave']}", ratio=rank["top5"] / n,
                           info=("Số từ khóa ở vị trí 1–5 trên Google.",))
                W.mini_row(ui, "format_list_numbered", "lime", "Top 10", f"{rank['top10']}/{n}",
                           sub=f"vào {tiers[10]['enter']} · rời {tiers[10]['leave']}", ratio=rank["top10"] / n,
                           info=("Số từ khóa ở trang 1 Google (vị trí 1–10).",))
                W.mini_row(ui, "swap_vert", "amber", "Lên / rớt", sub="so với lần check trước",
                           value_html=(f"<span style='color:{T.GREEN}'>▲{rank['up']}</span> "
                                       f"<span style='color:{T.RED if rank['down'] else T.MUTED}'>▼{rank['down']}"
                                       "</span>"), split=(rank["up"], rank["down"]),
                           info=("Số từ khóa lên hạng và rớt hạng so với lần check liền trước của chính từ khóa "
                                 "đó.",))
            with W.card(ui, "", extra="sr-db-chartcard"):
                with ui.row().classes("items-center gap-1 no-wrap"):
                    ui.icon("bar_chart", size="15px").classes("sr-db-card-ico")
                    ui.label(f"Phân bổ thứ hạng theo {rank_by}" if len(rank_hist) >= 2 else "Phân bổ thứ hạng"
                             ).classes("sr-db-card-title")
                if len(rank_hist) >= 2:
                    W.rank_share_chart(ui, rank_hist)
                elif rank_hist:
                    W.rank_segment_bar(ui, rank_hist[-1])
                if thin and len(rank_hist) >= 2 and not cl:
                    ui.label(f"Ẩn {len(thin)} {rank_by} có quá ít từ khóa đã check").classes("sr-db-note")
                if cfg.rank.paused and not cl:
                    T.status_chip(ui, "Đang tạm ngưng check rank", "amber", "pause_circle")
    from . import web_events as EV
    events = {"list": []}
    if not cl:
        with connect() as c:
            events["list"] = EV.site_events(c, site)

    def reload_events():
        with connect() as c:
            events["list"] = EV.site_events(c, site)
        gsc_row.refresh()

    # ================= Website: Search Console · Google Analytics · Local SEO =================
    @ui.refreshable
    def gsc_row():
        W.group_head(ui, "Google Search Console", "travel_explore",
                     span, "/url", "URL Performance")
        with ui.element("div").classes("sr-db-split"):
            with ui.element("div").classes("sr-db-quad"):
                def cmp_sub(before: str) -> dict:
                    """Dòng phụ "Kỳ trước: X"; kỳ so sánh thiếu số GSC thì ghi lý do, số kỳ so sánh để ở chú thích."""
                    line = f"{prev_label}: {before}"
                    return {"sub": gsc_note, "sub_tip": line} if gsc_note else {"sub": line}

                dl, good = delta(clicks, clicks_prev) if not gsc_note else ("", None)
                W.stat(ui, "Click", F.n(clicks), "ads_click", dl, good, **cmp_sub(F.n(clicks_prev)),
                       href="/url", tone="blue")
                dl, good = delta(impr, impr_prev) if not gsc_note else ("", None)
                W.stat(ui, "Lượt hiển thị", F.n(impr), "visibility", dl, good, **cmp_sub(F.n(impr_prev)),
                       href="/url", tone="blue")
                ctr, ctr_p = (clicks / impr if impr else None), (clicks_prev / impr_prev if impr_prev else None)
                dp = (ctr - ctr_p) if ctr is not None and ctr_p is not None and not gsc_note else None
                if not cl:
                    W.stat(ui, "CTR", pct_text(ctr), "percent", F.delta_points(dp), T.good_of(dp), tone="amber",
                           **cmp_sub(pct_text(ctr_p)), info=("Click / lượt hiển thị trong kỳ.",))
                dpos = ((pos_prev - pos_now) if pos_now is not None and pos_prev is not None and not gsc_note
                        else None)
                W.stat(ui, "Vị trí trung bình", "–" if pos_now is None else f"{pos_now:.1f}".replace(".", ","),
                       "leaderboard", (f"{'▲' if dpos > 0 else '▼'} {abs(dpos):.1f}".replace(".", ",")
                                       if dpos else ""), T.good_of(dpos), tone="green",
                       **cmp_sub("–" if pos_prev is None else f"{pos_prev:.1f}".replace(".", ",")),
                       info=("Vị trí trung bình trên Google của cả website (số nhỏ hơn là tốt hơn), tính theo lượt "
                             "hiển thị.",))
            with W.card(ui, f"Click theo {unit}", "show_chart", extra="sr-db-chartcard"):
                ev_marks = EV.mark_line(EV.marks(events["list"], bks, labels)) if not cl else None
                W.daily_line(ui, *click_series, labels, ax["prev_tips"], "Click", marks=ev_marks, tips=ax["tips"],
                             prev_name=prev_label, unit=unit)
                if not cl:
                    n_ev = len(events["list"])
                    with ui.row().classes("w-full justify-end"):
                        ui.button("Mốc sự kiện" + (f" · {n_ev}" if n_ev else ""), icon="flag",
                                  on_click=lambda: EV.events_dialog(ui, connect, site, user, ed, reload_events)).props(
                            "flat dense no-caps size=sm color=deep-purple-7").tooltip(
                            "Ghi mốc (Google update, sửa web, đăng bài…) để thấy trên biểu đồ")

    def ga_state():
        g = state["ga4"] or {}
        loading = state["loading"]
        bad = (not loading) and bool(g.get("error") or "all" not in g)
        msg = ("Đang lấy số GA4…" if loading else "Chưa kết nối GA4" if not cfg.ga4_property
               else "Không lấy được số GA4")
        return g, loading, bad, msg

    @ui.refreshable
    def ga_row():
        g, loading, bad, msg = ga_state()
        W.group_head(ui, "Google Analytics 4", "insights",
                     span
                     + (f" · {msg}" if loading or bad else ""), "/nguon", "Nguồn traffic")
        ok_all = not (loading or bad) and "all" in g and g["all"][0]
        with ui.element("div").classes("sr-db-split"):
            with ui.element("div").classes("sr-db-quad"):
                for key, label, icon, tone, info in (
                        ("all", "Tổng phiên", "groups", "blue", ("Mọi phiên truy cập website trong kỳ (GA4).",)),
                        ("organic", "Phiên Organic", "travel_explore", "green", ("Phiên từ kênh Organic Search (GA4).",))):
                    if loading or bad or key not in g:
                        W.stat(ui, label, "–", icon, sub=msg, info=info, loading=loading, tone=tone)
                    else:
                        now, before = g[key][0], g[key][1]
                        dl, good = delta(now, before)
                        W.stat(ui, label, F.n(now), icon, dl, good, sub=f"{prev_label}: {F.n(before)}", info=info,
                               tone=tone, scramble=True)
                info = ("Phiên Organic / tổng phiên website.",)
                if not ok_all or "organic" not in g:
                    W.stat(ui, "Tỷ lệ Organic", "–", "pie_chart", sub=msg, loading=loading, tone="green", info=info)
                else:
                    sh = g["organic"][0] / g["all"][0]
                    shp = g["organic"][1] / g["all"][1] if g["all"][1] else None
                    dp = (sh - shp) if shp is not None else None
                    W.stat(ui, "Tỷ lệ Organic", pct_text(sh), "pie_chart", F.delta_points(dp), T.good_of(dp),
                           tone="green", ratio=sh, sub=f"{prev_label}: {pct_text(shp)}", info=info, scramble=True)
            with W.card(ui, f"Phiên Organic theo {unit}", "show_chart", extra="sr-db-chartcard"):
                if loading:
                    ui.skeleton("rect").style("height:140px; border-radius:8px")
                elif bad or "organic" not in g:
                    ui.label(msg).classes("text-sm muted q-py-lg")
                else:
                    W.daily_line(ui, g["organic"][2], g["organic"][3], labels, ax["prev_tips"], "Organic",
                                 color=T.GREEN, height=150, tips=ax["tips"], prev_name=prev_label, unit=unit)
                ui.label("Phiên theo kênh").classes("sr-db-subhead")
                if loading:
                    for w in (70, 40, 20):
                        ui.skeleton("rect").style(f"height:12px; width:{w}%; border-radius:6px; margin:6px 0")
                elif not bad:
                    chs = sorted((g.get("channels") or {}).items(), key=lambda kv: -kv[1])
                    W.source_bars(ui, chs[:5], color=T.GREEN, empty="Chưa có phiên nào trong kỳ")

    def local_row():
        """Google Business Profile: chỉ hiện khi dự án đã liên kết điểm kinh doanh."""
        st = loc["reviews"]
        lcur, lprev, lnote = loc.get("cur"), loc.get("prev_range"), loc.get("note") or ""
        sub = (f"{loc['locations']} điểm kinh doanh · {PD.label(lcur, short=True)}, so với "
               f"{PD.label(lprev, short=True)} (Google trả số chậm vài ngày)" if lcur
               else f"{loc['locations']} điểm kinh doanh · chưa có số lượt xem")
        W.group_head(ui, "Local SEO", "storefront", sub, "/local", "Local SEO")
        now_, pv = loc["now"] or {}, loc["prev"] or {}
        lname = PD.cmp_name(cmp, lprev)
        with ui.element("div").classes("sr-db-four"):
            for key, label, icon, tone in (("views", "Lượt xem hồ sơ", "visibility", "blue"),
                                           ("CALL_CLICKS", "Cuộc gọi", "call", "green"),
                                           ("BUSINESS_DIRECTION_REQUESTS", "Chỉ đường", "directions", "amber")):
                if key not in now_:
                    W.stat(ui, label, "–", icon, sub="Chưa có số", tone=tone, href="/local")
                    continue
                dl, good = delta(now_[key], pv.get(key) or 0)
                line = f"{lname}: {F.n(pv.get(key) or 0)}"
                W.stat(ui, label, F.n(now_[key]), icon, dl if pv.get(key) and not lnote else "", good,
                       **({"sub": lnote, "sub_tip": line} if lnote else {"sub": line}), tone=tone, href="/local")
            avg = st.get("avg")
            W.stat(ui, "Đánh giá", "–" if avg is None else f"{avg:.1f}".replace(".", ",") + " ★", "star",
                   tone="amber", href="/local?tab=reviews",
                   sub=(f"{F.n(st['total'])} đánh giá" + ("" if cl else f" · {st['unanswered']} chưa trả lời")))

    # ================= Report: OKR =================
    def okr_group():
        W.group_head(ui, "Công việc & OKR", "task_alt", (f"Đợt {okr['cycle']} · tính đến hôm nay" if okr
                                                         else "Chưa có sheet OKR"), "/okr", "Công việc & OKR")
        with W.card(ui, "Tiến độ", "checklist"):
            if okr and okr["total"]:
                done = okr["counts"].get(O.DONE, 0)
                with ui.element("div").classes("sr-mini-stats"):
                    with ui.column().classes("gap-0"):
                        ui.label("Hoàn thành").classes("text-xs muted")
                        ui.html(f'<div class="sr-mini-num num">{done / okr["total"] * 100:.0f}%'
                                f'<span> · {done}/{okr["total"]}</span></div>')
                    n_late = len(okr["late"])
                    if n_late:  # nhãn nhỏ, không số đỏ to
                        T.status_chip(ui, f"{n_late} việc trễ hạn", "red", "warning")
                with ui.element("div").classes("sr-db-okrs"):
                    for o in okr["objectives"][:6]:
                        pct = o["pct"] or 0
                        with ui.column().classes("w-full gap-0"):
                            with ui.row().classes("w-full justify-between no-wrap items-start"):
                                ui.label(o["title"]).classes("text-xs sr-clamp2").props(
                                    f'title="{o["title"].replace(chr(34), "")}"')
                                ui.label(f"{pct * 100:.0f}%").classes("text-xs muted num")
                            ui.linear_progress(pct, show_value=False, size="6px", color="positive").classes(
                                "rounded-borders")
            else:
                ui.label("Đội SEO đang chuẩn bị kế hoạch công việc." if T.client_view() else
                         "Gắn link sheet OKR ở màn Dự án để theo dõi tiến độ công việc.").classes("text-sm muted")

    kpi_box = None

    def kpi_placeholder():
        nonlocal kpi_box
        # Số KPI cần GA4 nên tải nền; trong lúc chờ giữ chỗ đúng số ô của phiên bản KPI hiện hành để trang không nhảy.
        kpi_box = ui.column().classes("w-full").props('id="kpi-cam-ket"')
        if kv:
            from .web_kpi import kpi_skeleton
            T.busy(kpi_box, True)
            with kpi_box:  # khung chờ đúng hình khối KPI (đúng số ô của phiên bản hiện hành): trang không nhảy
                kpi_skeleton(ui, len((kv.get("data") or {}).get("lines") or []) or 4)
        elif ed:
            with kpi_box, T.section(ui, "KPI cam kết", "flag", "Dự án chưa có KPI cam kết", href="/kpi",
                                    link_text="Tạo KPI cam kết"):
                ui.label("Tạo bộ cam kết để tool tự chấm tiến độ mỗi ngày.").classes("text-sm muted")

    def band(title: str) -> None:
        """Nhãn nhóm (giống nhóm trên menu) trước các khối của nhóm đó."""
        ui.label(title).classes("sr-db-band")

    def anchor(key: str) -> None:
        ui.element("div").classes("sr-db-anchor").props(f'id="g-{key}"')

    toc = [("report", "Report", "summarize"), ("website", "Website", "public"),
           ("keywords", "Keywords", "leaderboard")]
    from .page_rail import PageRail  # cột icon bên phải (màn rộng) / nút mở danh sách khối (màn hẹp)
    PageRail([{"label": name, "icon": icon, "target": f"g-{key}"} for key, name, icon in toc], "scroll",
             "Đi tới nhóm")

    # ---- Report ----
    if cl:
        client_hero(ui, cfg, connect, cur)
    anchor("report")
    band("Report")
    kpi_placeholder()
    groups: dict[str, object] = {}
    if not cl:  # khách hàng: việc đã xong / đang làm đã có ở đầu trang
        with ui.element("div").classes("sr-db w-full q-mt-sm"):
            with ui.element("div").classes("sr-db-group sr-db-12"):
                okr_group()
    # ---- Website ----
    anchor("website")
    # ================= AI Search (GA4) =================
    @ui.refreshable
    def ai_row():
        g, loading, bad, msg = ga_state()
        W.group_head(ui, "AI Search", "auto_awesome", span + (f" · {msg}" if loading or bad else ""), "/ai",
                     "Traffic từ AI")
        ok = not (loading or bad) and "ai" in g
        srcs = sorted((g.get("ai_sources") or {}).items(), key=lambda kv: -kv[1]) if ok else []
        with ui.element("div").classes("sr-db-split"):
            with ui.element("div").classes("sr-db-quad"):
                info = ("Phiên từ ChatGPT, Gemini, Perplexity… (GA4). Không cộng với Organic: click từ AI Overviews "
                        "nằm trong Organic.",)
                if not ok:
                    W.stat(ui, "Truy cập từ AI", "–", "smart_toy", sub=msg, info=info, loading=loading, tone="purple")
                else:
                    dl, good = delta(g["ai"][0], g["ai"][1])
                    W.stat(ui, "Truy cập từ AI", F.n(g["ai"][0]), "smart_toy", dl, good, tone="purple", info=info,
                           sub=f"{prev_label}: {F.n(g['ai'][1])}", href="/ai", scramble=True)
                info = ("Phiên từ AI / tổng phiên website.",)
                if not ok or not g.get("all") or not g["all"][0]:
                    W.stat(ui, "Tỷ lệ AI", "–", "pie_chart", sub=msg, loading=loading, tone="purple", info=info)
                else:
                    sh = g["ai"][0] / g["all"][0]
                    shp = g["ai"][1] / g["all"][1] if g["all"][1] else None
                    dp = (sh - shp) if shp is not None else None
                    W.stat(ui, "Tỷ lệ AI", pct_text(sh), "pie_chart", F.delta_points(dp), T.good_of(dp),
                           tone="purple", ratio=sh, sub=f"{prev_label}: {pct_text(shp)}", info=info, scramble=True)
                if not ok or not srcs:
                    W.stat(ui, "Nguồn AI lớn nhất", "–", "hub", sub=msg if not ok else "Chưa có phiên từ AI",
                           loading=loading, tone="purple")
                else:
                    k, v = srcs[0]
                    tot = sum(x for _, x in srcs) or 1
                    W.stat(ui, "Nguồn AI lớn nhất", F.SOURCE_NAMES.get(k, k.replace("_", " ").title()), "hub",
                           tone="purple", sub=f"{F.n(v)} phiên · {pct_text(v / tot)} phiên AI")
            with W.card(ui, f"Truy cập từ AI theo {unit}", "show_chart", extra="sr-db-chartcard"):
                if loading:
                    ui.skeleton("rect").style("height:140px; border-radius:8px")
                elif not ok:
                    ui.label(msg).classes("text-sm muted q-py-lg")
                else:
                    W.daily_line(ui, g["ai"][2], g["ai"][3], labels, ax["prev_tips"], "AI",
                                 color="#7C3AED", height=150, tips=ax["tips"], prev_name=prev_label, unit=unit)
                ui.label("Truy cập từ AI theo nguồn").classes("sr-db-subhead")
                if loading:
                    for w in (70, 40, 20):
                        ui.skeleton("rect").style(f"height:12px; width:{w}%; border-radius:6px; margin:6px 0")
                elif ok:
                    W.source_bars(ui, [(F.SOURCE_NAMES.get(k, k.replace("_", " ").title()), v) for k, v in srcs[:5]],
                                  empty="Chưa có lượt truy cập từ AI trong kỳ")

    band("Website")
    with ui.element("div").classes("sr-db w-full"):
        for key, fn in (("gsc", gsc_row), ("ga", ga_row)):
            with ui.element("div").classes("sr-db-group sr-db-12") as grp:
                fn()
            groups[key] = grp
        if loc:
            with ui.element("div").classes("sr-db-group sr-db-12"):
                local_row()
    # ---- Keywords SEO ----
    anchor("keywords")
    band("Keywords SEO")
    with ui.element("div").classes("sr-db w-full"):
        with ui.element("div").classes("sr-db-group sr-db-12"):
            rank_row()
    # ---- AI Search ----
    anchor("ai")
    with ui.element("div").classes("sr-db w-full"):
        with ui.element("div").classes("sr-db-group sr-db-12") as grp:
            ai_row()
        groups["ai"] = grp
    for key in ("gsc", "ga", "ai"):  # khối có số GA4 tải nền: đánh dấu đang tải tới khi số về
        T.busy(groups[key], True)

    async def load():
        def work():
            from contextlib import closing

            from . import auth, db, ga4_query
            from .ai_analytics import AIAnalytics
            out = {}
            with closing(db.connect(cfg.db_path)) as c:
                if not cfg.ga4_property:
                    return out
                try:
                    client = ga4_query.GA4Client(auth.build_ga4_data(auth.get_credentials(cfg, need=auth.ALL_SCOPES)),
                                                 cfg.ga4_property, c)
                    rows = client.run(["date", "sessionDefaultChannelGroup"], ["sessions"], lo, hi,
                                      limit=20000).rows
                    by_day: dict[date, list[int]] = {}
                    channels: dict[str, int] = {}
                    for r in rows:
                        d = date(int(r["date"][:4]), int(r["date"][4:6]), int(r["date"][6:]))
                        v = by_day.setdefault(d, [0, 0])
                        v[0] += r["sessions"]
                        if cur[0] <= d <= cur[1]:  # donut: chỉ kỳ này
                            ch = r["sessionDefaultChannelGroup"] or "Unassigned"
                            channels[ch] = channels.get(ch, 0) + r["sessions"]
                        if r["sessionDefaultChannelGroup"] == "Organic Search":
                            v[1] += r["sessions"]
                    ai = AIAnalytics(client).trend(lo, hi, interval="day")
                    ai_day = {date(int(p["date"][:4]), int(p["date"][4:6]), int(p["date"][6:])):
                              p.get("AI Assistants", 0) for p in ai["data"].get("points", [])}
                    from .ai_analytics import ORGANIC as ORG
                    skip = {"AI Assistants", *ORG}
                    src_tot: dict[str, int] = {}
                    for pt in ai["data"].get("points", []):
                        d = date(int(pt["date"][:4]), int(pt["date"][4:6]), int(pt["date"][6:]))
                        if cur[0] <= d <= cur[1]:
                            for k in ai["data"].get("series", []):
                                if k not in skip:
                                    src_tot[k] = src_tot.get(k, 0) + (pt.get(k) or 0)
                    out["ai_sources"] = src_tot

                    out["channels"] = channels

                    # Số tổng của kỳ: hỏi GA4 cả kỳ một lần, khớp số trên giao diện GA4. Cộng các ngày lại thì cao hơn
                    # khoảng 1–2% (phiên vắt qua nửa đêm bị đếm ở cả hai ngày); số theo ngày chỉ dùng cho biểu đồ.
                    from .ai_analytics import Filters
                    aa = AIAnalytics(client)

                    def period_totals(s, e) -> dict[str, int]:
                        rows_ = client.run(["sessionDefaultChannelGroup"], ["sessions"], s, e, limit=500).rows
                        ai_rows = client.run([], ["sessions"], s, e, aa._ai(Filters())).rows
                        return {"all": sum(r["sessions"] for r in rows_),
                                "organic": sum(r["sessions"] for r in rows_
                                               if r["sessionDefaultChannelGroup"] == "Organic Search"),
                                "ai": ai_rows[0]["sessions"] if ai_rows else 0}
                    t_cur, t_prev = period_totals(*cur), period_totals(*prev)
                    rows_cur = client.run(["sessionDefaultChannelGroup"], ["sessions"], *cur, limit=500).rows
                    channels = {(r["sessionDefaultChannelGroup"] or "Unassigned"): r["sessions"] for r in rows_cur}
                    out["channels"] = channels
                    for key, src, i in (("all", by_day, 0), ("organic", by_day, 1), ("ai", ai_day, None)):
                        out[key] = (t_cur[key], t_prev[key],
                                    *series(fill_days(src, lo, hi, [0, 0] if i is not None else 0), ax, i))
                except (Exception, SystemExit) as e:  # noqa: BLE001
                    out["error"] = str(e)
            return out
        try:
            state["ga4"] = await run.io_bound(work)
        except (Exception, SystemExit) as e:  # noqa: BLE001
            state["ga4"] = {"error": str(e)}
        state["loading"] = False
        ga_row.refresh()
        gsc_row.refresh()
        ai_row.refresh()
        for key in ("gsc", "ga", "ai"):
            T.busy(groups[key], False)

    async def load_kpi():
        from .web_kpi import kpi_block, load_progress
        try:
            p = await run.io_bound(load_progress, cfg)
        except (Exception, SystemExit):  # noqa: BLE001
            p = None
        if not kv:
            return  # không có KPI: khung mời tạo (nếu có) giữ nguyên
        kpi_box.clear()
        T.busy(kpi_box, False)
        if p:
            with kpi_box:
                kpi_block(ui, p)
            kstate["p"] = p
        else:
            with kpi_box, T.section(ui, "Tiến độ KPI cam kết", "flag", "Tháng dự án", href="/kpi",
                                    link_text="Cam kết KPI"):
                ui.label("Chưa tính được tiến độ KPI lúc này.").classes("text-sm muted")

    background_tasks.create(load())
    background_tasks.create(load_kpi())


HERO_CSS = """
.sr-ch-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; width: 100%; }
.sr-ch-card { background: #fff; border: 1px solid #E7E5DC; border-radius: 16px; padding: 18px 20px;
  display: flex; flex-direction: column; gap: 6px; }
.sr-ch-eyebrow { font-size: 12px; font-weight: 600; color: #6B6A5E; letter-spacing: .02em; }
.sr-ch-big { font-size: 30px; font-weight: 700; line-height: 1.1; }
.sr-ch-big small { font-size: 14px; font-weight: 500; color: #6B6A5E; margin-left: 6px; }
.sr-ch-item { display: flex; gap: 8px; align-items: flex-start; font-size: 14px; line-height: 1.4; }
.sr-ch-item .q-icon { margin-top: 2px; flex: none; }
.sr-ch-more.q-btn { font-size: 13px; color: #6B6A5E; padding: 0 4px; min-height: 28px; align-self: flex-start; }
.sr-ch-note { font-size: 14px; line-height: 1.5; color: #2B2E28; }
.sr-ch-note li { margin: 0 0 4px 0; }
.sr-ch-note ul { margin: 0; padding-left: 18px; }
"""


def _note_points(text: str, n: int = 2, width: int = 150) -> list[str]:
    """Nhận xét báo cáo → vài ý đầu, bỏ dấu đầu dòng, cắt ở ranh giới từ (không cắt giữa chữ)."""
    import re
    lines = [re.sub(r"^\s*([-•*+]|\d+[.)])\s*", "", x).strip() for x in (text or "").splitlines()]
    out = []
    for x in [x for x in lines if x][:n]:
        if len(x) > width:
            x = x[:width].rsplit(" ", 1)[0].rstrip(",;:") + "…"
        out.append(x)
    return out


def client_hero(ui, cfg, connect, cur) -> None:
    """Đầu Tổng quan của khách hàng: việc đội SEO đã xong trong kỳ, đang làm / sắp bắt đầu, nhận xét báo cáo mới nhất.
    Chỉ đọc dữ liệu đã có (OKR đã đồng bộ, nhận xét báo cáo đã lưu)."""
    from datetime import date as _d
    from datetime import timedelta as _td
    from html import escape

    from . import okr as OK
    from .report import NOTES_SCHEMA
    today = _d.today()
    days = (cur[1] - cur[0]).days + 1
    done, doing, soon = [], [], []
    with connect() as c:
        try:
            ov = OK.overview(c, today, (cur[0], cur[1]))
            done = ov.get("period", {}).get("done", [])
            leaf = ov.get("items", [])
            doing = [i for i in leaf if i["status"] == OK.DOING]
            soon_end = (today + _td(days=14)).isoformat()
            soon = [i for i in leaf if i["status"] == OK.TODO and i["start"]
                    and today.isoformat() <= i["start"] <= soon_end]
        except Exception:  # noqa: BLE001  (chưa có OKR)
            pass
        c.executescript(NOTES_SCHEMA)
        note = c.execute("SELECT week_start, text FROM report_notes WHERE site = ? AND trim(text) != '' "
                         "ORDER BY week_start DESC LIMIT 1", (cfg.site_url,)).fetchone()
    ui.add_css(HERO_CSS)

    def titles(rows: list[dict], icon: str, color: str, more_text: str) -> None:
        for i in rows[:3]:
            with ui.element("div").classes("sr-ch-item"):
                ui.icon(icon, size="16px").style(f"color:{color}").props('aria-hidden="true"')
                ui.label(i.get("title") or i.get("code") or "").style(
                    "display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden")
        if len(rows) > 3:
            ui.button(more_text.format(n=len(rows) - 3), on_click=lambda: ui.navigate.to("/okr")).props(
                "flat no-caps dense").classes("sr-ch-more")

    with ui.element("div").classes("sr-ch-grid q-mt-sm"):
        with ui.element("div").classes("sr-ch-card"):
            ui.label("Đã hoàn thành").classes("sr-ch-eyebrow")
            ui.html(f'<div class="sr-ch-big">{len(done)} việc<small>trong {days} ngày qua</small></div>')
            if done:
                titles(done, "check_circle", T.GREEN, "và {n} việc khác")
            else:
                ui.label("Chưa có việc hoàn thành trong kỳ này.").classes("text-sm muted")
        with ui.element("div").classes("sr-ch-card"):
            ui.label("Đội SEO đang làm").classes("sr-ch-eyebrow")
            ui.html(f'<div class="sr-ch-big">{len(doing)} việc</div>')
            if doing:
                titles(doing, "autorenew", T.BLUE, "và {n} việc khác")
            else:
                ui.label("Chưa có việc đang làm.").classes("text-sm muted")
            if soon:
                with ui.element("div").classes("sr-ch-item q-mt-xs").style("color:#6B6A5E"):
                    ui.icon("event", size="16px").props('aria-hidden="true"')
                    ui.label(f"Sắp bắt đầu {len(soon)} việc trong 2 tuần tới")
        with ui.element("div").classes("sr-ch-card"):
            ui.label("Nhận xét mới nhất của đội SEO").classes("sr-ch-eyebrow")
            if note:
                k = note[0]
                ui.label(f"Báo cáo tuần {k[8:10]}/{k[5:7]}" if len(k) == 10 else f"Báo cáo tháng {k[5:7]}/{k[:4]}"
                         ).classes("text-xs muted")
                pts = _note_points(note[1])
                ui.html('<ul class="sr-ch-note">' + "".join(f"<li>{escape(x)}</li>" for x in pts) + "</ul>")
            else:
                ui.label("Nhận xét sẽ có trong báo cáo tuần / tháng.").classes("text-sm muted")
            ui.space()
            with ui.row().classes("w-full gap-2 q-mt-xs"):
                ui.button("Xem báo cáo", icon="article", on_click=lambda: ui.navigate.to("/report")).props(
                    "unelevated no-caps dense")

