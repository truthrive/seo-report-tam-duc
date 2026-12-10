"""Khối Bản đồ (3 cửa hàng Google hiện trên trang kết quả) đọc từ các lần check rank: không gọi thêm API, không tốn
thêm tiền (rank.parse_serp lưu sẵn vào rank_serp.local_pack).

- Nhận ra cửa hàng của mình: cid trong link Maps của hồ sơ (metadata.mapsUri), không khớp thì số điện thoại, rồi
  domain website dự án (khớp domain mà không rõ chi nhánh: tính là của mình, chi nhánh để trống).
- Mỗi từ khóa lấy lần check gần nhất. Lần check có khối Bản đồ nhưng chưa đọc phần này (check trước khi có tính năng)
  đếm riêng ở "unparsed", không tính vào tỉ lệ.
- Check rank đặt theo thành phố của bộ từ khóa, nên đây là khối Bản đồ ở cấp thành phố, không phải từng quận.
"""
import json
import re
import statistics
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

from . import aio as AO
from . import gbp_reviews as GR
from . import local_branches as LB
from .local_signals import fold
from .projects import domain


def phone_key(s: str | None) -> str:
    """Số điện thoại chỉ còn chữ số, +84 / 84 đầu đổi về 0: "+84 28 3822 1234" → "02838221234"."""
    d = re.sub(r"\D", "", str(s or ""))
    if d.startswith("84") and len(d) >= 10:
        d = "0" + d[2:]
    return d


def cid_of(loc: dict) -> str:
    uri = ((loc.get("data") or {}).get("metadata") or {}).get("mapsUri") or ""
    return (parse_qs(urlsplit(uri).query).get("cid") or [""])[0]


def owners(locs: list[dict]) -> tuple[dict[str, str], dict[str, str]]:
    """({cid: location}, {số điện thoại: location}) của các hồ sơ đã gắn."""
    cids, phones = {}, {}
    for x in locs:
        c = cid_of(x)
        if c:
            cids[c] = x["name"]
        ph = (((x.get("data") or {}).get("phoneNumbers") or {}).get("primaryPhone"))
        if phone_key(ph):
            phones[phone_key(ph)] = x["name"]
    return cids, phones


def match(row: dict, cids: dict, phones: dict, host: str, single: str | None) -> tuple[bool, str | None]:
    """(của mình?, chi nhánh hoặc None)."""
    if row.get("cid") and row["cid"] in cids:
        return True, cids[row["cid"]]
    p = phone_key(row.get("phone"))
    if p and p in phones:
        return True, phones[p]
    d = row.get("domain") or ""
    if host and d and (d == host or d.endswith("." + host)):
        return True, single
    return False, None


def summary(con, site: str, locs: list[dict], today: date | None = None, set_id: int | None = None) -> dict:
    """{"with_pack": số từ khóa có khối Bản đồ (đã đọc), "in_top3": số từ khóa có cửa hàng của mình, "unparsed",
    "keywords": [{"keyword", "date", "pack", "own_pos", "own_location"}], "branches": {location: số từ khóa},
    "rivals": [{"title", "cid", "n", "best", "rating", "votes"}], "last_date"}"""
    today = today or date.today()
    out = {"with_pack": 0, "in_top3": 0, "unparsed": 0, "keywords": [], "branches": {}, "rivals": [],
           "last_date": None}
    try:
        kws = AO.scope_keywords(con, site, today, set_id)
    except Exception:  # noqa: BLE001 (dự án chưa có bảng thứ hạng)
        return out
    ids = {k["id"]: k["keyword"] for k in kws}
    if not ids:
        return out
    cols = {c[1] for c in con.execute("PRAGMA table_info(rank_serp)")}
    if "local_pack" not in cols:
        return out
    marks = ",".join("?" * len(ids))
    last: dict[int, tuple] = {}
    for kid, d, feats, pack in con.execute(
            f"SELECT keyword_id, check_date, features, local_pack FROM rank_serp WHERE keyword_id IN ({marks}) "
            f"AND check_date <= ? ORDER BY check_date", [*ids, today.isoformat()]):
        last[kid] = (d, feats, pack)
    cids, phones = owners(locs)
    host = domain(site) if site else ""
    single = locs[0]["name"] if len(locs) == 1 else None
    rivals: dict[str, dict] = {}
    for kid, (d, feats, pack) in last.items():
        if "local_pack" not in json.loads(feats or "[]"):
            continue
        if not pack:
            out["unparsed"] += 1
            continue
        rows = json.loads(pack)
        own_pos, own_loc = None, None
        for r in rows:
            mine, loc = match(r, cids, phones, host, single)
            if mine:
                if own_pos is None or r["pos"] < own_pos:
                    own_pos, own_loc = r["pos"], loc
                if loc:
                    out["branches"][loc] = out["branches"].get(loc, 0) + 1
                continue
            if r.get("paid"):
                continue
            k = r.get("cid") or r.get("title")
            g = rivals.setdefault(k, {"title": r["title"], "cid": r.get("cid", ""), "domain": r.get("domain", ""),
                                      "n": 0, "best": r["pos"], "rating": r.get("rating"), "votes": r.get("votes"),
                                      "keywords": []})
            g["n"] += 1
            g["best"] = min(g["best"], r["pos"])
            g["keywords"].append(ids[kid])
            if r.get("votes") is not None and (g["votes"] is None or r["votes"] > g["votes"]):
                g["rating"], g["votes"] = r.get("rating"), r["votes"]
        out["with_pack"] += 1
        out["in_top3"] += own_pos is not None
        out["last_date"] = max(out["last_date"] or d, d)
        out["keywords"].append({"keyword": ids[kid], "date": d, "pack": rows, "own_pos": own_pos,
                                "own_location": own_loc})
    out["keywords"].sort(key=lambda k: (k["own_pos"] is None, k["own_pos"] or 0, k["keyword"]))
    out["rivals"] = sorted(rivals.values(), key=lambda g: (-g["n"], g["best"], g["title"]))
    return out


def branch_label(locs: list[dict], name: str | None) -> str:
    if not name:
        return ""
    x = next((x for x in locs if x["name"] == name), None)
    return LB.short(x["title"]) if x else ""


HISTORY_DAYS = 120  # lấy số đánh giá của đối thủ qua các lần check trong ngần này ngày
MIN_SPAN = 14       # hai lần check cách nhau ít nhất ngần này ngày mới ước tính tốc độ có đánh giá mới
TOP_RIVALS = 5      # số đối thủ có mặt nhiều nhất dùng làm mốc so số đánh giá


def velocity(points: list[tuple[str, int]]) -> tuple[float | None, int]:
    """Đánh giá mới / 30 ngày (ước tính) từ [(ngày, tổng số đánh giá)]: hiệu số lần đầu và lần cuối. (None, số ngày)
    khi hai lần cách nhau dưới MIN_SPAN ngày."""
    pts = sorted(points)
    if len(pts) < 2:
        return None, 0
    span = (date.fromisoformat(pts[-1][0]) - date.fromisoformat(pts[0][0])).days
    if span < MIN_SPAN:
        return None, span
    return max(0.0, (pts[-1][1] - pts[0][1]) / span * 30), span


def stuffed(title: str, keywords: list[str]) -> str:
    """Từ khóa đang theo dõi (từ 2 chữ) nằm nguyên trong tên cửa hàng: dấu hiệu nhồi từ khóa vào tên. Trả về từ khóa
    dài nhất khớp, "" nếu không."""
    t = fold(title)
    hits = [k for k in keywords if len(k.split()) >= 2 and fold(k) and fold(k) in t]
    return max(hits, key=len) if hits else ""


def own_stats(con, locs: list[dict], today: date) -> dict[str, dict]:
    """{location: {"rating", "votes", "new_30"}}: tổng số đánh giá Google báo, số đánh giá mới 30 ngày (đếm thật)."""
    GR.ensure_tables(con)
    names = [x["name"] for x in locs]
    if not names:
        return {}
    marks = ",".join("?" * len(names))
    st = {n: (a, t) for n, a, t in con.execute(
        f"SELECT location, average, total FROM gbp_review_stats WHERE location IN ({marks})", names)}
    since = (today - timedelta(days=30)).isoformat()
    new = dict(con.execute(f"SELECT location, COUNT(*) FROM gbp_reviews WHERE location IN ({marks}) AND created >= ? "
                           f"GROUP BY location", [*names, since]).fetchall())
    return {n: {"rating": st.get(n, (None, None))[0], "votes": st.get(n, (None, None))[1], "new_30": new.get(n, 0)}
            for n in names}


def rival_mark(rivals: list[dict]) -> int | None:
    """Mốc so số đánh giá: trung vị số đánh giá của TOP_RIVALS đối thủ có mặt nhiều nhất (bỏ cửa hàng không hiện số)."""
    v = [g["votes"] for g in rivals[:TOP_RIVALS] if g.get("votes") is not None]
    return int(statistics.median(v)) if v else None


def rivals_report(con, site: str, locs: list[dict], today: date | None = None, set_id: int | None = None) -> dict:
    """Đối thủ trên Bản đồ: summary() + mỗi đối thủ thêm "velocity" (đánh giá mới / 30 ngày, ước tính từ các lần
    check), "span" (số ngày giữa lần check đầu và cuối), "stuffed" (từ khóa nằm trong tên); "own": chi nhánh của mình
    [{"name", "short", "rating", "votes", "new_30", "n"}]; "missing": từ khóa có khối Bản đồ mà mình không có mặt;
    "mark": mốc số đánh giá."""
    today = today or date.today()
    s = summary(con, site, locs, today, set_id)
    kws = [k["keyword"] for k in s["keywords"]]
    hist: dict[str, dict[str, int]] = {}
    if s["rivals"]:
        try:
            ids = [k["id"] for k in AO.scope_keywords(con, site, today, set_id)]
        except Exception:  # noqa: BLE001
            ids = []
        if ids:
            marks = ",".join("?" * len(ids))
            for d, pack in con.execute(
                    f"SELECT check_date, local_pack FROM rank_serp WHERE keyword_id IN ({marks}) AND check_date >= ? "
                    f"AND check_date <= ? AND local_pack IS NOT NULL AND local_pack != ''",
                    [*ids, (today - timedelta(days=HISTORY_DAYS)).isoformat(), today.isoformat()]):
                for r in json.loads(pack):
                    k = r.get("cid") or r.get("title")
                    if r.get("votes") is not None:
                        day = hist.setdefault(k, {})
                        day[d] = max(day.get(d, 0), r["votes"])
    for g in s["rivals"]:
        g["velocity"], g["span"] = velocity(list(hist.get(g["cid"] or g["title"], {}).items()))
        g["stuffed"] = stuffed(g["title"], kws)
    own = own_stats(con, locs, today)
    s["own"] = sorted(({"name": x["name"], "short": LB.short(x["title"]), **own.get(x["name"], {}),
                        "n": s["branches"].get(x["name"], 0)} for x in locs), key=lambda o: (-o["n"], o["short"]))
    s["missing"] = [k for k in s["keywords"] if k["own_pos"] is None]
    s["mark"] = rival_mark(s["rivals"])
    return s


def drops(con, site: str, locs: list[dict], today: date | None = None) -> list[dict]:
    """Từ khóa vừa rớt khỏi top 3 Bản đồ: lần check trước có cửa hàng của mình, lần gần nhất (có khối Bản đồ đã đọc)
    thì không. [{"keyword_id", "keyword", "date", "prev_date", "prev_pos", "location"}], mới nhất trước."""
    today = today or date.today()
    try:
        kws = AO.scope_keywords(con, site, today)
    except Exception:  # noqa: BLE001
        return []
    ids = {k["id"]: k["keyword"] for k in kws}
    if not ids or "local_pack" not in {c[1] for c in con.execute("PRAGMA table_info(rank_serp)")}:
        return []
    cids, phones = owners(locs)
    host = domain(site) if site else ""
    single = locs[0]["name"] if len(locs) == 1 else None
    hist: dict[int, list[tuple]] = {}
    marks = ",".join("?" * len(ids))
    for kid, d, pack in con.execute(
            f"SELECT keyword_id, check_date, local_pack FROM rank_serp WHERE keyword_id IN ({marks}) AND check_date <= ? "
            f"AND local_pack IS NOT NULL AND local_pack != '' ORDER BY check_date", [*ids, today.isoformat()]):
        own = [(r["pos"], loc) for r in json.loads(pack) for mine, loc in [match(r, cids, phones, host, single)] if mine]
        hist.setdefault(kid, []).append((d, min(own, key=lambda t: t[0]) if own else None))
    out = []
    for kid, h in hist.items():
        if len(h) >= 2 and h[-1][1] is None and h[-2][1] is not None:
            out.append({"keyword_id": kid, "keyword": ids[kid], "date": h[-1][0], "prev_date": h[-2][0],
                        "prev_pos": h[-2][1][0], "location": h[-2][1][1]})
    out.sort(key=lambda x: (x["date"], x["keyword"]), reverse=True)
    return out
