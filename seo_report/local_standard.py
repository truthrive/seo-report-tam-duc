"""Tiêu chuẩn Local SEO: bộ mục kiểm tra dùng chung (assets/local_standard.json) và chấm từng chi nhánh.

- Mục `tool`: tool tự chấm từ số đã lưu (hồ sơ Google Maps, đánh giá, bài đăng, thứ hạng Bản đồ…). Mục có `phase`
  chưa nằm trong MEASURED là việc tool chưa đo được: hiện "Chưa đo", không tính đạt / chưa đạt.
- Mục `manual`: Member trở lên đánh dấu Đạt / Chưa đạt kèm ghi chú, link bằng chứng; quá `freq_days` ngày thì về
  "Cần kiểm tra lại". Mỗi lần đánh dấu ghi thêm một dòng (giữ lịch sử ai đánh dấu, ngày nào).
- Bảng chấm chỉ đếm đạt / chưa đạt theo nhóm, mỗi mục có mức Nghiêm trọng / Nên sửa; không quy ra điểm trọng số.
"""
import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import gbp as G
from . import gbp_reviews as GR
from . import local_branches as LB
from . import local_site as LSite

MEASURED = {0, 1, 2, 3, 4}  # giai đoạn tool đã đo được
LEVELS = {"critical": "Cần sửa", "should": "Nên sửa"}  # mức khi chưa đạt (cùng chữ với các trang kiểm tra khác)
STATUS = {"pass": "Đạt", "fail": "Chưa đạt", "check": "Kiểm tra tay", "later": "Chưa đo", "na": "Không áp dụng"}
ORDER = {"fail": 0, "check": 1, "later": 2, "pass": 3, "na": 4}
REPLY_DAYS = 3
BRAND = ""  # location của mục cấp thương hiệu

SCHEMA = """CREATE TABLE IF NOT EXISTS local_std_marks (
    id INTEGER PRIMARY KEY,
    site TEXT NOT NULL,
    item TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',   -- locations/123…; '' = cả thương hiệu
    status TEXT NOT NULL,                -- pass | fail | clear (bỏ đánh dấu)
    note TEXT NOT NULL DEFAULT '',
    evidence TEXT NOT NULL DEFAULT '',
    by_user TEXT NOT NULL,
    at TEXT NOT NULL                     -- YYYY-MM-DD
)"""

_STD: dict | None = None


def standard() -> dict:
    global _STD
    if _STD is None:
        _STD = json.loads((Path(__file__).parent / "assets" / "local_standard.json").read_text(encoding="utf-8"))
    return _STD


def items(scope: str | None = None) -> list[dict]:
    return [i for i in standard()["items"] if scope is None or i["scope"] == scope]


def item(key: str) -> dict | None:
    return next((i for i in standard()["items"] if i["key"] == key), None)


# ---------------------------------------------------------------- đánh dấu tay
def ensure(con: sqlite3.Connection) -> None:
    con.execute(SCHEMA)


def set_mark(con, site: str, key: str, location: str, status: str | None, user: str, note: str = "",
             evidence: str = "", today: date | None = None) -> None:
    """status None: bỏ đánh dấu. Chỉ mục `manual`; người gọi kiểm tra quyền (Member trở lên)."""
    it = item(key)
    if not it or it["source"] != "manual":
        raise ValueError(f"không phải mục đánh dấu tay: {key}")
    if status not in ("pass", "fail", None):
        raise ValueError(status)
    if it["scope"] == "brand":
        location = BRAND
    ensure(con)
    con.execute("INSERT INTO local_std_marks (site, item, location, status, note, evidence, by_user, at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (site, key, location or "", status or "clear", (note or "").strip()[:500],
                 (evidence or "").strip()[:500], str(user), (today or date.today()).isoformat()))
    con.commit()


def marks(con, site: str) -> dict[tuple[str, str], dict]:
    """Đánh dấu hiện tại: {(item, location): {"status", "note", "evidence", "by", "at"}} (dòng mới nhất)."""
    ensure(con)
    out: dict[tuple[str, str], dict] = {}
    for key, loc, st, note, ev, by, at in con.execute(
            "SELECT item, location, status, note, evidence, by_user, at FROM local_std_marks WHERE site = ? "
            "ORDER BY id", (site,)):
        if st == "clear":
            out.pop((key, loc), None)
        else:
            out[(key, loc)] = {"status": st, "note": note, "evidence": ev, "by": by, "at": date.fromisoformat(at)}
    return out


def history(con, site: str, key: str, location: str = BRAND, limit: int = 20) -> list[dict]:
    ensure(con)
    return [{"status": st, "note": n, "evidence": e, "by": b, "at": a} for st, n, e, b, a in con.execute(
        "SELECT status, note, evidence, by_user, at FROM local_std_marks WHERE site = ? AND item = ? AND location = ? "
        "ORDER BY id DESC LIMIT ?", (site, key, location, limit))]


def _manual(it: dict, m: dict | None, today: date) -> tuple[str, str]:
    if not m:
        return "check", "Chưa kiểm tra"
    due = m["at"] + timedelta(days=it.get("freq_days") or 90)
    who = f"{m['by']} · {m['at'].strftime('%d/%m/%Y')}"
    if today > due:
        return "check", f"Quá hạn kiểm tra lại (lần trước {who})"
    return m["status"], who


# ---------------------------------------------------------------- tool tự chấm
def _iso_day(s: str | None) -> date | None:
    try:
        return date.fromisoformat(LB.vn_day(s)) if s else None
    except ValueError:
        return None


def _review_checks(rs: list[dict], today: date) -> dict[str, tuple[str, str]]:
    since = today - timedelta(days=90)
    recent = [r for r in rs if (_iso_day(r["created"]) or date.min) >= since]
    old_enough = [r for r in recent if (_iso_day(r["created"]) or today) <= today - timedelta(days=REPLY_DAYS)]
    low_open = sum(1 for r in rs if not r["reply"] and (r["rating"] or 0) in LB.LOW)
    open_ = sum(1 for r in old_enough if not r["reply"])
    rated = [r["rating"] for r in rs if r["rating"]]
    avg = sum(rated) / len(rated) if rated else None
    med = (GR.reply_speed(rs, today=today).get("_all") or {}).get("median_days")
    out = {
        "reviews.unanswered_low": ("pass", "Không còn") if not low_open else ("fail", f"{low_open} đánh giá chưa trả lời"),
        "reviews.reply_all": ("pass", f"{len(old_enough)} đánh giá đã trả lời") if not open_ else
        ("fail", f"{open_} / {len(old_enough)} chưa trả lời"),
        "reviews.recency": ("pass" if len(recent) >= 3 else "fail", f"{len(recent)} đánh giá trong 90 ngày"),
        "reviews.rating": ("later", "Chưa có đánh giá") if avg is None else
        ("pass" if avg >= 4.5 else "fail", f"{avg:.2f} sao".replace(".", ",")),
        "reviews.reply_speed": ("later", "Chưa có câu trả lời trong 90 ngày") if med is None else
        ("pass" if med <= REPLY_DAYS else "fail", f"Trung vị {med:g} ngày".replace(".", ",")),
    }
    return out


def _utm(url: str) -> tuple[str, str]:
    if not url:
        return "fail", "Chưa gắn website"
    q = parse_qs(urlsplit(url).query)
    return ("pass", url) if any(k.startswith("utm_") for k in q) else ("fail", "Link chưa có UTM")


def _profile_extra(con, loc: dict, today: date) -> dict[str, tuple[str, str]]:
    """Dịch vụ (trong dữ liệu hồ sơ), thuộc tính và ảnh (gbp_extra)."""
    if not loc.get("data"):
        return {}
    ex = G.extra(con, loc["name"])
    items_ = loc["data"].get("serviceItems")
    out = {}
    if items_ is None:  # hồ sơ lấy trước khi tool đọc phần dịch vụ (refresh luôn ghi serviceItems, kể cả rỗng)
        out["gbp.services"] = ("later", "Bấm Lấy số mới để đọc dịch vụ")
    else:
        out["gbp.services"] = ("pass", f"{len(items_)} dịch vụ") if items_ else ("fail", "Chưa khai dịch vụ nào")
    at = ex["attributes"]
    if at is None:
        out["gbp.attributes"] = ("later", "Bấm Lấy số mới để đọc thuộc tính")
    else:
        n = sum(1 for a in at if a.get("values") or a.get("repeatedEnumValue") or a.get("uriValues"))
        out["gbp.attributes"] = ("pass" if n >= 3 else "fail", f"{n} thuộc tính đã chọn")
    if ex["media_total"] is None:
        out["gbp.photos"] = ("later", "Bấm Lấy số mới để đọc ảnh")
    else:
        d = _iso_day(ex["media_latest"])
        ok = bool(d) and d >= today - timedelta(days=30)
        out["gbp.photos"] = ("pass" if ok else "fail",
                             f"{ex['media_total']} ảnh · mới nhất {d:%d/%m/%Y}" if d else "Chưa có ảnh chủ hồ sơ đăng")
    return out


def branch_results(con, site: str, loc: dict, posts: dict[str, list[str]], marks_: dict, today: date,
                   page: dict | None = None, rival: tuple[int | None, dict] = (None, {}),
                   speed: dict | None = None) -> list[dict]:
    """page: trang chi nhánh đã đọc (local_site.pages), None: chưa đọc lần nào. rival: (mốc số đánh giá của đối thủ
    trên Bản đồ, số đánh giá của chi nhánh {"votes"…})."""
    rs = GR.rows(con, [loc["name"]])
    audit = {c["key"]: c for c in (G.audit(loc, site) if loc.get("data") else [])}
    revs = _review_checks(rs, today)
    pd = sorted(posts.get(loc["name"], []))
    website = ((loc.get("data") or {}).get("websiteUri") or "").strip()
    ent = {**LSite.checks(loc, page), **LSite.page_checks(loc, page, speed)}
    prof = _profile_extra(con, loc, today)
    out = []
    for it in items("branch"):
        key, sub = it["key"], it["key"].split(".", 1)[1]
        if it["source"] == "manual":
            st, detail = _manual(it, marks_.get((key, loc["name"])), today)
        elif it.get("phase", 0) not in MEASURED:
            st, detail = "later", ""
        elif it["group"] == "gbp" and sub in audit:
            c = audit[sub]
            st, detail = ("pass" if c["level"] == "ok" else "fail"), c["detail"]
        elif key == "gbp.posts":
            ok = bool(pd) and pd[-1] >= (today - timedelta(days=14)).isoformat()
            st, detail = ("pass" if ok else "fail"), (f"Bài gần nhất {date.fromisoformat(pd[-1]).strftime('%d/%m/%Y')}" if pd else "Chưa có bài đăng")
        elif key in revs:
            st, detail = revs[key]
        elif key in ent:
            st, detail = ent[key]
        elif key in prof:
            st, detail = prof[key]
        elif key == "measure.utm":
            st, detail = _utm(website)
        elif key == "rank.rival_reviews":
            st, detail = _rival_reviews(*rival)
        else:
            st, detail = ("later", "Chưa lấy hồ sơ") if not loc.get("data") else ("later", "")
        out.append({**it, "status": st, "detail": detail, "location": loc["name"]})
    return out


def _rival_reviews(mark: int | None, own: dict) -> tuple[str, str]:
    if mark is None:
        return "later", "Chưa có đối thủ nào hiện số đánh giá ở khối Bản đồ"
    if own.get("votes") is None:
        return "later", "Chưa lấy đánh giá của chi nhánh"
    st = "pass" if own["votes"] >= mark else "fail"
    return st, f"{own['votes']:,} đánh giá · đối thủ {mark:,}".replace(",", ".")


def _category_chain(locs: list[dict]) -> tuple[str, str]:
    """Danh mục chính giống nhau ở mọi chi nhánh (so mã danh mục, không so tên vì tên theo ngôn ngữ hồ sơ)."""
    by: dict[str, list[str]] = {}
    names: dict[str, str] = {}
    for x in locs:
        c = ((x.get("data") or {}).get("categories") or {}).get("primaryCategory") or {}
        if c.get("name"):
            by.setdefault(c["name"], []).append(LB.short(x["title"]))
            names.setdefault(c["name"], c.get("displayName") or c["name"].rsplit(":", 1)[-1])
    if len(locs) < 2 or not by:
        return "na" if len(locs) < 2 else "later", ""
    if len(by) == 1:
        return "pass", f"Cả {len(locs)} chi nhánh: {next(iter(names.values()))}"
    main = max(by, key=lambda k: len(by[k]))
    odd = [f"{', '.join(v)}: {names[k]}" for k, v in by.items() if k != main]
    return "fail", f"{len(by[main])} chi nhánh dùng {names[main]}; khác: " + "; ".join(odd)


def brand_results(con, site: str, marks_: dict, today: date, local_pack: dict | None = None,
                  locs: list[dict] | None = None) -> list[dict]:
    out = []
    for it in items("brand"):
        key = it["key"]
        if it["source"] == "manual":
            st, detail = _manual(it, marks_.get((key, BRAND)), today)
        elif it.get("phase", 0) not in MEASURED:
            st, detail = "later", ""
        elif key == "gbp.category_chain":
            st, detail = _category_chain(locs or [])
        elif key == "rank.local_pack":
            lp = local_pack or {}
            if not lp.get("with_pack"):
                st, detail = "later", "Chưa có lần check rank nào thấy khối Bản đồ"
            else:
                share = lp["in_top3"] / lp["with_pack"]
                st = "pass" if share >= it.get("threshold", 0.5) else "fail"
                detail = f"{lp['in_top3']} / {lp['with_pack']} từ khóa"
        else:
            st, detail = "later", ""
        out.append({**it, "status": st, "detail": detail, "location": BRAND})
    return out


def counts(results: list[dict]) -> dict:
    """{"pass", "fail", "fail_critical", "check", "later"}"""
    c = {k: 0 for k in STATUS}
    c["fail_critical"] = 0
    for r in results:
        c[r["status"]] += 1
        if r["status"] == "fail" and r["level"] == "critical":
            c["fail_critical"] += 1
    return c


def scorecard(con, site: str, locs: list[dict], today: date | None = None, local_pack: dict | None = None) -> dict:
    """{"groups": [...], "brand": [kết quả], "branches": [{"name", "short", "results", "counts"}], "counts_brand"}.
    Chi nhánh sắp theo số mục Nghiêm trọng chưa đạt rồi số chưa đạt."""
    today = today or date.today()
    if local_pack is None:
        from . import local_pack as LP
        local_pack = LP.summary(con, site, locs)
    m = marks(con, site)
    posts = LB._posts_by_location(con)
    pages_ = LSite.pages(con)
    from . import local_pack as LP
    mark, own = LP.rival_mark(local_pack.get("rivals") or []), LP.own_stats(con, locs, today)
    speed = {}
    branches = []
    for x in locs:
        res = branch_results(con, site, x, posts, m, today, pages_.get(x["name"]), (mark, own.get(x["name"], {})),
                             speed)
        branches.append({"name": x["name"], "short": LB.short(x["title"]), "title": x["title"], "results": res,
                         "counts": counts(res)})
    branches.sort(key=lambda b: (-b["counts"]["fail_critical"], -b["counts"]["fail"], b["short"]))
    brand = brand_results(con, site, m, today, local_pack, locs)
    return {"groups": standard()["groups"], "brand": brand, "counts_brand": counts(brand), "branches": branches,
            "local_pack": local_pack}



def rows_for(sc: dict, names: list[str] | None = None) -> list[dict]:
    """Một dòng mỗi mục cho màn Tiêu chuẩn, gộp các chi nhánh đang xem (names None: tất cả).
    {"item", "status" (xấu nhất: chưa đạt > kiểm tra tay > chưa đo > đạt), "detail", "n_pass", "n_total",
    "fails": [(tên ngắn, chi tiết)], "checks": [tên ngắn cần kiểm tra tay]}. Sắp theo nhóm rồi mức nặng."""
    branches = [b for b in sc["branches"] if names is None or b["name"] in names]
    out = []
    for it in items():
        if it["scope"] == "brand":
            r = next(x for x in sc["brand"] if x["key"] == it["key"])
            out.append({"item": it, "status": r["status"], "detail": r["detail"], "n_pass": int(r["status"] == "pass"),
                        "n_total": 1, "n_apply": 1, "reach": "Cả thương hiệu", "later_note": "", "fails": [],
                        "checks": []})
            continue
        res = [(b, next(x for x in b["results"] if x["key"] == it["key"])) for b in branches]
        if not res:
            continue
        sts = [r["status"] for _, r in res]
        status = min(sts, key=lambda s: ORDER[s])
        fails = [(b["short"], r["detail"]) for b, r in res if r["status"] == "fail"]
        checks = [b["short"] for b, r in res if r["status"] == "check"]
        later: dict[str, list[str]] = {}  # lý do chưa đo → chi nhánh
        for b, r in res:
            if r["status"] == "later":
                later.setdefault(r["detail"] or "Chưa đo", []).append(b["short"])
        n_pass = sts.count("pass")
        n_apply = len(sts) - sts.count("na")
        n_later = sum(len(v) for v in later.values())
        measured = n_apply - n_later - len(checks)  # chi nhánh đã có kết quả đạt / chưa đạt
        # "8/8 · 1 chưa đo": chi nhánh chưa đo / chưa kiểm tra tay không tính là chưa đạt
        reach = " · ".join(x for x in (
            f"{n_pass}/{measured}" if measured else "", f"{len(checks)} chưa kiểm tra" if checks else "",
            f"{n_later} chưa đo" if n_later and n_later < n_apply else "") if x) or ("Chưa đo" if n_later else "–")
        later_note = " · ".join(
            reason if len(later) == 1 and len(v) == n_apply else f"{len(v)} chưa đo · {reason}: {', '.join(v[:4])}"
            + (f" và {len(v) - 4} chi nhánh khác" if len(v) > 4 else "") for reason, v in later.items())
        if len(res) == 1:
            detail = res[0][1]["detail"]
        elif status == "na":
            detail = ""
        else:
            detail = " · ".join(x for x in (
                f"{n_pass}/{measured} chi nhánh {'đã đo ' if n_later else ''}đạt" if measured else "",
                f"{len(checks)} chi nhánh chưa kiểm tra" if checks else "", later_note) if x)
        out.append({"item": it, "status": status, "detail": detail, "n_pass": n_pass, "n_total": len(res),
                    "n_apply": n_apply, "reach": reach, "later_note": later_note, "fails": fails, "checks": checks})
    gi = {g["key"]: i for i, g in enumerate(standard()["groups"])}
    out.sort(key=lambda r: (gi[r["item"]["group"]], ORDER[r["status"]], r["item"]["level"] != "critical"))
    return out


def group_counts(rows: list[dict]) -> dict[str, dict]:
    """{nhóm: {"pass", "total" (không tính Chưa đo), "critical", "should", "check"}} cho ô tổng quan."""
    out: dict[str, dict] = {g["key"]: {"pass": 0, "total": 0, "critical": 0, "should": 0, "check": 0}
                            for g in standard()["groups"]}
    for r in rows:
        g = out[r["item"]["group"]]
        if r["status"] in ("later", "na"):
            continue
        g["total"] += 1
        if r["status"] == "pass":
            g["pass"] += 1
        elif r["status"] == "check":
            g["check"] += 1
        else:
            g["critical" if r["item"]["level"] == "critical" else "should"] += 1
    return out


TODO_LEVEL = {"critical": "high", "should": "medium"}
# khóa việc đã dùng trước khi có bảng chấm: giữ nguyên để đánh dấu Đã làm / Đang làm không mất
# (khóa, tên việc): tên mục tiêu chuẩn ghi trạng thái cần đạt, nên việc đánh giá ghi theo việc phải làm như trước
TODO_KEYS = {"reviews.unanswered_low": ("danh-gia-thap", "Đánh giá 1–3 sao chưa trả lời"),
             "reviews.reply_all": ("danh-gia-chua-tra-loi", "Đánh giá chưa trả lời quá 3 ngày")}


def todo_items(sc: dict, names: list[str] | None = None) -> list[dict]:
    """Việc cần làm từ bảng chấm: mỗi mục tool chấm Chưa đạt một việc (gộp các chi nhánh), mức Cần sửa → high, Nên
    sửa → medium. Mục kiểm tra tay không đưa vào (đã có ở tab Tiêu chuẩn). Mục hồ sơ GBP giữ khóa cũ "ho-so:<mục>"
    để đánh dấu Đã làm từ trước vẫn còn (TODO_KEYS cũng vậy). {key, item, group, level, title, detail, n, branches}"""
    out = []
    multi = len([b for b in sc["branches"] if names is None or b["name"] in names]) > 1
    for r in rows_for(sc, names):
        it = r["item"]
        if r["status"] != "fail" or it["source"] != "tool":
            continue
        key, sub = it["key"], it["key"].split(".", 1)[1]
        fails = r["fails"]
        if it["scope"] == "brand" or not multi:
            detail = r["detail"] if it["scope"] == "brand" else (fails[0][1] if fails else r["detail"])
        elif len(fails) == 1:
            detail = f"{fails[0][0]}: {fails[0][1]}"
        else:
            detail = ", ".join(f for f, _ in fails[:4]) + (f" và {len(fails) - 4} chi nhánh khác" if len(fails) > 4 else "")
        old_key, old_title = TODO_KEYS.get(key, (None, None))
        out.append({"key": old_key or (("ho-so:" + sub) if it["group"] == "gbp" else "tc:" + key),
                    "item": key, "group": it["group"],
                    "level": TODO_LEVEL[it["level"]], "title": old_title or it["title"], "detail": detail,
                    "n": f"{len(fails)} chi nhánh" if multi and it["scope"] == "branch" else "",
                    "branches": [f for f, _ in fails], "fails": fails})
    out.sort(key=lambda x: x["level"] != "high")
    return out


def export_rows(sc: dict, marks_: dict, names: list[str] | None = None) -> tuple[list[list], list[list]]:
    """Hai bảng cho file xuất: (tổng hợp mỗi mục một dòng như tab Tiêu chuẩn, chi tiết mỗi chi nhánh × mục).
    Mức (Cần sửa / Nên sửa) một cột, kết quả một cột; mục kiểm tra tay kèm ghi chú, link bằng chứng lần đánh dấu."""
    groups = {g["key"]: g["title"] for g in standard()["groups"]}
    src = {"tool": "Tool", "manual": "Kiểm tra tay"}
    summary = []
    for r in rows_for(sc, names):
        it = r["item"]
        multi = it["scope"] == "branch" and r["n_total"] > 1  # số chi nhánh đạt đã có ở cột "Chi nhánh đạt"
        summary.append([groups[it["group"]], it["title"], LEVELS[it["level"]], STATUS[r["status"]], r["reach"],
                        ", ".join(f for f, _ in r["fails"]), r["later_note"] if multi else r["detail"],
                        src[it["source"]],
                        it.get("how", "")])
    detail = []
    order = [it["key"] for it in items()]
    for x in sorted(sc["brand"], key=lambda x: order.index(x["key"])):
        m = marks_.get((x["key"], BRAND)) or {}
        detail.append(["Cả thương hiệu", groups[x["group"]], x["title"], LEVELS[x["level"]],
                       STATUS[x["status"]], x["detail"], m.get("note") or "", m.get("evidence") or ""])
    for b in sorted((b for b in sc["branches"] if names is None or b["name"] in names), key=lambda b: b["short"]):
        for x in b["results"]:
            m = marks_.get((x["key"], b["name"])) or {}
            detail.append([b["short"], groups[x["group"]], x["title"], LEVELS[x["level"]],
                           STATUS[x["status"]], x["detail"], m.get("note") or "", m.get("evidence") or ""])
    return summary, detail
