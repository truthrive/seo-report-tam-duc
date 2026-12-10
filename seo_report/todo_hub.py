"""Việc nên làm của từng mục (Thứ hạng, Local SEO, Index). Mỗi mục một hàm trả danh sách việc
[{key, level (high / medium / info), title, detail?, n?}], dùng chung với tab Việc nên làm của mục đó khi tiện. Mục lỗi /
chưa có số thì bỏ qua. Không gọi API ngoài."""
LV = {"high": "high", "medium": "medium", "low": "info", "info": "info"}


# ---------------------------------------------------------------- từng mục
def index_items(con, cfg) -> list[dict]:
    """URL nhóm SEO chủ lực rớt / chưa index, URL chưa index theo lý do, sitemap (như khối ở trang Index)."""
    from . import gsc_types as GT
    from . import indexing as IX
    from . import urls as U
    site = cfg.site_url
    gid = U.ensure_group(con, site)
    group_name = dict(U.list_groups(con, site))[gid]
    members = U.group_members(con, gid)
    latest = IX.latest(con, [m["id"] for m in members])
    missing = [x for x in IX.not_indexed(con, site) if not x["intentional"]]
    ok = sum(1 for m in members if m["id"] in latest and latest[m["id"]]["indexed"])
    dropped = sum(1 for m in members if m["id"] in latest and latest[m["id"]]["dropped"])
    out = []
    if dropped:
        out.append({"key": "roi-index", "level": "high", "title": f"URL nhóm {group_name} vừa rớt khỏi Google",
                    "n": f"{dropped} URL"})
    not_ix = len(latest) - ok - dropped
    if not_ix > 0:
        out.append({"key": "nhom-chua-index", "level": "high", "title": f"URL nhóm {group_name} chưa được index",
                    "n": f"{not_ix} URL"})
    reasons: dict[str, int] = {}
    for x in missing:
        reasons[x["coverage"]] = reasons.get(x["coverage"], 0) + 1
    for cov, n in sorted(reasons.items(), key=lambda kv: -kv[1]):
        bad = any(w in cov.lower() for w in ("404", "5xx", "server", "soft", "lỗi", "error"))
        out.append({"key": f"ly-do:{cov}", "level": "high" if bad else "medium", "title": cov,
                    "n": f"{n:,} URL".replace(",", ".")})
    maps = GT.sitemaps(con, site)
    if maps or GT.last_date(con, site):
        for ch in GT.sitemap_checks(maps):
            path = ch["path"].replace(site.rstrip("/"), "")
            out.append({"key": f"sitemap:{path}:{ch['text'][:40]}", "level": ch["level"],
                        "title": "Sitemap" + (f" {path}" if path else ""), "detail": ch["text"]})
    if len(latest) < len(members):
        out.append({"key": "nhom-chua-kiem", "level": "info", "title": f"URL nhóm {group_name} chưa kiểm tra",
                    "n": f"{len(members) - len(latest)} URL"})
    return out


def local_items(con, cfg) -> list[dict]:
    """Mục tool chấm Chưa đạt trong bộ tiêu chuẩn Local SEO (đánh giá, hồ sơ, trang chi nhánh, Bản đồ…)."""
    from . import gbp as G
    from . import local_standard as LS
    locs = G.linked(con)
    if not locs:
        return []
    return [{k: v for k, v in x.items() if k in ("key", "level", "title", "detail", "n")}
            for x in LS.todo_items(LS.scorecard(con, cfg.site_url, locs))]


def rank_items(con, cfg) -> list[dict]:
    """Mỗi bộ (không nháp): rớt hạng lần vừa rồi, chưa đạt Top mục tiêu, sai URL mục tiêu, chưa có URL mục tiêu."""
    from . import keywords as K
    from . import rank as R
    from .web_rank import CHIP_LABEL, FILTERS
    site = cfg.site_url
    end = K.latest_date(con, site)
    out = []
    for x in [s for s in R.sets(con, site) if not s["draft"]]:
        kws = [k for k in R.keywords(con, site, end, x["id"]) if not k["paused"]]
        commit = x["kind"] == "kpi"
        for f, level in (("down", "high"), ("miss", "high" if commit else "medium"), ("wrong", "medium"),
                         ("notarget", "info")):
            n = sum(1 for k in kws if FILTERS[f][1](k))
            if n:
                out.append({"key": f"{x['id']}:{f}", "level": level, "title": f"{x['name']}: {CHIP_LABEL[f]}",
                            "n": f"{n} từ khóa", "set": x["id"], "filter": f})
    return out
