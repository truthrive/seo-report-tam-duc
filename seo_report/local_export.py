"""File xuất Local SEO (Excel / Google Sheets) dùng làm file audit bàn giao:

1. Tổng quan: kết quả theo nhóm, theo chi nhánh, 5 việc ưu tiên, hiệu suất 30 ngày, khối Bản đồ, từ khóa Maps
   thương hiệu / đối thủ / không thương hiệu.
2. Kế hoạch hành động: mỗi việc một dòng, cột Người phụ trách / Hạn xử lý / Trạng thái để theo dõi triển khai.
3. Tiêu chuẩn Local SEO (mỗi mục một dòng) và Tiêu chuẩn theo chi nhánh (chi nhánh × mục).
4. Dữ liệu thô: hiệu suất theo ngày, từ khóa 12 tháng (có cột Loại).
"""
import io
import re
from datetime import date

from . import gbp as G
from . import local_branches as LB
from . import local_site as LSite
from . import local_standard as LS
from . import work_marks as WM
from .local_signals import fold

PERF_DAYS = 30
TOP_ACTIONS = 5
TOP_NONBRAND = 15
KW_TYPES = {"brand": "Thương hiệu", "rival": "Đối thủ", "other": "Không thương hiệu"}
WORK_STATUS = {"doing": "Đang làm", "done": "Đã làm"}


# ---------------------------------------------------------------- dữ liệu
def _stem(name: str) -> str:
    """Tên thương hiệu dạng tên miền ("hatoeyewear.com") → "hatoeyewear"."""
    return name.split(".")[0] if re.fullmatch(r"[\w-]+(\.[\w-]+)+", name.strip()) else name


def brand_terms(cfg, brands: list[dict], locs: list[dict]) -> tuple[list[str], list[str]]:
    """(từ của mình, từ của đối thủ) đã bỏ dấu, để chia từ khóa Maps. Của mình: từ khóa thương hiệu của dự án, tên và
    tên khác ở danh sách thương hiệu, tên miền, số nhà + tên đường của từng chi nhánh (khách tìm địa chỉ cửa hàng)."""
    own = list(getattr(getattr(cfg, "keywords", None), "brand_terms", ()) or ())
    rival = []
    for b in brands:
        names = [b["name"], *b.get("aliases", [])] + [d.split(".")[0] for d in b.get("domains", [])]
        (own if b["own"] else rival).extend(_stem(n) for n in names)
    own += [LSite.street(x) for x in locs]
    clean = lambda ts: sorted({fold(t) for t in ts if len(fold(t)) >= 3}, key=len, reverse=True)
    return clean(own), clean(rival)


def kw_type(keyword: str, own: list[str], rival: list[str]) -> str:
    k = re.sub(r"(\d)(duong|pho)", r"\1", fold(keyword))  # "459 đường Trường Chinh" khớp "459 Trường Chinh"
    if any(t in k for t in own):
        return "brand"
    if any(t in k for t in rival):
        return "rival"
    return "other"


def keyword_mix(rows: list[dict], own: list[str], rival: list[str]) -> dict:
    """{"types": {loại: {"n", "value"}}, "nonbrand": [dòng]} từ G.keyword_rows. Từ khóa Google chỉ cho ngưỡng
    ("dưới 15") tính vào số từ khóa, không tính vào lượt."""
    types = {k: {"n": 0, "value": 0} for k in KW_TYPES}
    for r in rows:
        r["type"] = kw_type(r["keyword"], own, rival)
        types[r["type"]]["n"] += 1
        types[r["type"]]["value"] += r["value"] or 0
    return {"types": types, "nonbrand": [r for r in rows if r["type"] == "other" and r["value"]][:TOP_NONBRAND]}


def branch_counts(sc: dict, names: list[str] | None = None) -> list[dict]:
    """Mỗi chi nhánh: số mục Đạt / Cần sửa / Nên sửa / Kiểm tra tay / Chưa đo, chi nhánh nhiều lỗi nặng trước."""
    out = []
    for b in sc["branches"]:
        if names is not None and b["name"] not in names:
            continue
        c = b["counts"]
        out.append({"short": b["short"], "pass": c["pass"], "critical": c["fail_critical"],
                    "should": c["fail"] - c["fail_critical"], "check": c["check"], "later": c["later"],
                    "total": c["pass"] + c["fail"]})
    out.sort(key=lambda r: (-r["critical"], -r["should"], r["short"]))
    return out


def _where(branches: list[str], n_all: int) -> str:
    if not branches:
        return "Cả thương hiệu"
    return f"Cả {n_all} chi nhánh" if n_all > 1 and len(branches) == n_all else ", ".join(branches)


def _detail(t: dict) -> str:
    """Một chi nhánh / cả thương hiệu: chi tiết của mục; nhiều chi nhánh cùng một chi tiết: chi tiết đó; khác nhau: ghi
    từng chi nhánh."""
    fails = t.get("fails") or []
    if len(fails) <= 1:
        return fails[0][1] if fails else t["detail"]
    ds = {d for _, d in fails}
    return ds.pop() if len(ds) == 1 else "\n".join(f"{b}: {d}" for b, d in fails)


def actions(sc: dict, work: dict, names: list[str] | None = None) -> list[dict]:
    """Kế hoạch hành động: mục tool chấm Chưa đạt (Cần sửa trước, nhiều chi nhánh trước) rồi mục kiểm tra tay chưa
    kiểm tra / quá hạn. Trạng thái lấy từ đánh dấu Đang làm / Đã làm ở tab Việc cần làm."""
    groups = {g["key"]: g["title"] for g in LS.standard()["groups"]}
    n_all = len([b for b in sc["branches"] if names is None or b["name"] in names])
    out = []
    for t in LS.todo_items(sc, names):
        it = LS.item(t["item"])
        out.append({"title": t["title"], "group": groups[t["group"]], "level": LS.LEVELS[it["level"]],
                    "where": _where(t["branches"], n_all), "detail": _detail(t),
                    "how": it.get("how", ""),
                    "status": WORK_STATUS.get((work.get(t["key"]) or {}).get("status"), "Chưa làm"),
                    "high": t["level"] == "high", "n": len(t["branches"])})
    out.sort(key=lambda a: (not a["high"], -a["n"]))
    for r in LS.rows_for(sc, names):
        it = r["item"]
        if it["source"] == "manual" and r["status"] == "check":
            out.append({"title": it["title"], "group": groups[it["group"]], "level": LS.LEVELS[it["level"]],
                        "where": "Cả thương hiệu" if it["scope"] == "brand" else _where(r["checks"], n_all),
                        "detail": "Kiểm tra tay: " + (r["detail"] or "Chưa kiểm tra"), "how": it.get("how", ""),
                        "status": "Chưa làm", "high": False, "n": 0, "manual": True})
    return out


def collect(con, cfg, locs: list[dict], names: list[str], today: date | None = None) -> dict:
    from . import aio as AO
    today = today or date.today()
    site = cfg.site_url
    sc = LS.scorecard(con, site, locs, today)
    marks_ = LS.marks(con, site)
    shown = [x for x in locs if x["name"] in names]
    months = G.keyword_months(con, names)
    kw = G.keyword_rows(con, names, months[-12:]) if months else []
    own, rival = brand_terms(cfg, AO.brands(con, cfg), locs)
    rows = LS.rows_for(sc, names)
    return {"site": site, "today": today, "sc": sc, "names": names, "rows": rows,
            "group_counts": LS.group_counts(rows), "branches": branch_counts(sc, names),
            "actions": actions(sc, WM.marks(con, site, "local"), names),
            "export": LS.export_rows(sc, marks_, names),
            "perf": LB.compare(con, shown, site, days=PERF_DAYS, today=today),
            "pack": sc["local_pack"], "kw": kw, "kw_months": months[-12:], "mix": keyword_mix(kw, own, rival),
            "daily": con.execute(f"SELECT location, day, metric, value FROM gbp_daily WHERE location IN "
                                 f"({','.join('?' * len(names))}) ORDER BY day", names).fetchall() if names else [],
            "titles": {x["name"]: x["title"] for x in locs}}


# ---------------------------------------------------------------- file
def _pct(a, b) -> str:
    return f"{a / b * 100:.0f}%" if b else "–"


def build(d: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    from .export import HEADER_FILL, INT, _sheet
    wb = Workbook()
    ws = wb.active
    ws.title = "Tổng quan"
    bold = Font(bold=True)

    def line(*vals, b=False, head=False):
        ws.append(list(vals))
        for cell in ws[ws.max_row]:
            if b or head:
                cell.font = bold
            if head:
                cell.fill = HEADER_FILL
                cell.alignment = Alignment(wrap_text=True, vertical="center")

    def gap(title):
        ws.append([])
        line(title, b=True)

    n_br = len(d["names"])
    ws.append([f"Audit Local SEO · {d['site'].replace('https://', '').rstrip('/')}"])
    ws["A1"].font = Font(bold=True, size=14)
    line(f"Ngày xuất {d['today']:%d/%m/%Y} · {n_br} chi nhánh")
    gc = d["group_counts"]
    tot = {k: sum(g[k] for g in gc.values()) for k in ("pass", "total", "critical", "should", "check")}
    n_later = sum(1 for r in d["rows"] if r["status"] == "later")
    gap("Kết quả chung")
    line("Tổng mục", "Đạt", "Cần sửa", "Nên sửa", "Kiểm tra tay", "Chưa đo", head=True)
    line(tot["total"] + n_later, tot["pass"], tot["critical"], tot["should"], tot["check"], n_later)

    groups = {g["key"]: g["title"] for g in LS.standard()["groups"]}
    gap("Theo nhóm")
    line("Nhóm", "Đạt", "Cần sửa", "Nên sửa", "Kiểm tra tay", head=True)
    for k, g in gc.items():
        line(groups[k], f"{g['pass']}/{g['total']}" if g["total"] else "Chưa đo", g["critical"] or None,
             g["should"] or None, g["check"] or None)

    if n_br > 1:
        gap("Theo chi nhánh (chi nhánh nhiều mục Cần sửa trước)")
        line("Chi nhánh", "Đạt", "Cần sửa", "Nên sửa", "Kiểm tra tay", "Chưa đo", head=True)
        for b in d["branches"]:
            line(b["short"], f"{b['pass']}/{b['total']}", b["critical"] or None, b["should"] or None,
                 b["check"] or None, b["later"] or None)

    top = [a for a in d["actions"] if not a.get("manual")][:TOP_ACTIONS]
    if top:
        gap(f"{len(top)} việc ưu tiên làm ngay")
        line("#", "Việc", "Mức", "Ở đâu", "Chi tiết", head=True)
        for i, a in enumerate(top, 1):
            line(i, a["title"], a["level"], a["where"],
                 a["detail"] if "\n" not in a["detail"] else "Khác nhau theo chi nhánh: xem sheet Kế hoạch hành động")

    perf = d["perf"]
    (ps, pe) = perf["perf_period"]
    gap(f"Hiệu suất hồ sơ {PERF_DAYS} ngày ({ps:%d/%m} – {pe:%d/%m/%Y})")
    line("Chi nhánh", "Lượt xem", "So kỳ trước", "Cuộc gọi", "Chỉ đường", "Click website", "Hành động / xem",
         "Đánh giá mới", "Điểm TB", head=True)
    for r in sorted(perf["rows"], key=lambda r: -r["views"]):
        line(r["short"], r["views"], _chg(r["views"], r["views_prev"]), r["calls"], r["directions"], r["web"],
             f"{r['conv'] * 100:.1f}%".replace(".", ",") if r["conv"] is not None else "–",
             r["reviews"]["total"], r["reviews"]["avg"])
    if len(perf["rows"]) > 1:
        rs = perf["rows"]
        views = sum(r["views"] for r in rs)
        acts = sum(r["calls"] + r["directions"] + r["web"] for r in rs)
        line("Tổng", views, _chg(views, sum(r["views_prev"] for r in rs)), sum(r["calls"] for r in rs),
             sum(r["directions"] for r in rs), sum(r["web"] for r in rs),
             f"{acts / views * 100:.1f}%".replace(".", ",") if views else "–",
             sum(r["reviews"]["total"] for r in rs), None, b=True)

    pk = d["pack"]
    gap("Khối Bản đồ trên Google (lần check thứ hạng gần nhất)")
    if pk.get("with_pack"):
        line(f"{pk['in_top3']}/{pk['with_pack']} từ khóa có cửa hàng của mình trong top 3 Bản đồ "
             f"({_pct(pk['in_top3'], pk['with_pack'])})")
        if pk.get("rivals"):
            line("Đối thủ hay có mặt", "Số từ khóa", "Sao", "Số đánh giá", head=True)
            for g in pk["rivals"][:5]:
                line(g["title"], g["n"], g["rating"], g["votes"])
    else:
        line("Chưa có lần check thứ hạng nào thấy khối Bản đồ: số có từ lần check tới (miễn phí, đọc từ kết quả check).")

    mix = d["mix"]
    if d["kw"]:
        m = d["kw_months"]
        gap(f"Từ khóa khách tìm trên Maps ({m[0][5:]}/{m[0][:4]} – {m[-1][5:]}/{m[-1][:4]})")
        all_v = sum(t["value"] for t in mix["types"].values())
        line("Loại", "Số từ khóa", "Lượt", "Tỉ lệ lượt", head=True)
        for k, label in KW_TYPES.items():
            t = mix["types"][k]
            line(label, t["n"], t["value"], _pct(t["value"], all_v))
        if mix["nonbrand"]:
            ws.append([])
            line("Từ khóa không thương hiệu nhiều lượt nhất", "Lượt", head=True)
            for r in mix["nonbrand"]:
                line(r["keyword"], r["value"])
    for col, w in zip("ABCDEFGHI", (46, 14, 14, 14, 14, 14, 16, 14, 12)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, int) and cell.column > 1:
                cell.number_format = INT

    plan = _sheet(wb, "Kế hoạch hành động", [("#", 5, None), ("Việc", 44, None), ("Nhóm", 18, None), ("Mức", 10, None),
                                      ("Ở đâu", 36, None), ("Chi tiết", 50, None), ("Cách làm / cách đo", 60, None),
                                      ("Người phụ trách", 18, None), ("Hạn xử lý", 12, None),
                                      ("Trạng thái", 12, None), ("Ghi chú", 30, None)],
           [[i, a["title"], a["group"], a["level"], a["where"], a["detail"], a["how"], "", "", a["status"], ""]
            for i, a in enumerate(d["actions"], 1)])
    for row in plan.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")  # chi tiết nhiều chi nhánh: mỗi chi nhánh một dòng
    summary, detail = d["export"]
    _sheet(wb, "Tiêu chuẩn Local SEO", [("Nhóm", 20, None), ("Mục", 46, None), ("Mức", 10, None),
                                        ("Kết quả", 14, None), ("Chi nhánh đạt", 22, None),
                                        ("Chi nhánh chưa đạt", 36, None), ("Chi tiết", 50, None),
                                        ("Cách chấm", 13, None), ("Cách đo", 70, None)], summary)
    _sheet(wb, "Tiêu chuẩn theo chi nhánh", [("Chi nhánh", 24, None), ("Nhóm", 20, None), ("Mục", 46, None),
                                             ("Mức", 10, None), ("Kết quả", 14, None), ("Chi tiết", 60, None),
                                             ("Ghi chú", 36, None), ("Link bằng chứng", 40, None)], detail)
    by_day: dict[tuple, dict] = {}
    for loc, day, metric, v in d["daily"]:
        by_day.setdefault((loc, day), {})[metric] = v
    _sheet(wb, "Hiệu suất theo ngày", [("Ngày", 12, None), ("Chi nhánh", 30, None)]
           + [(G.METRICS[m], 16, INT) for m in G.METRICS],
           [[day, d["titles"].get(loc, loc)] + [vals.get(m, 0) for m in G.METRICS]
            for (loc, day), vals in sorted(by_day.items(), key=lambda kv: (kv[0][1], kv[0][0]))])
    _sheet(wb, "Từ khóa 12 tháng", [("Từ khóa", 40, None), ("Loại", 18, None), ("Lượt xem", 12, INT),
                                    ("Ghi chú", 16, None)],
           [[r["keyword"], KW_TYPES[r.get("type", "other")], r["value"] or None,
             f"dưới {r['below']}" if not r["value"] else ""] for r in d["kw"]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _chg(now, prev) -> str:
    if not prev:
        return "–"
    c = (now - prev) / prev * 100
    return f"{'+' if c >= 0 else ''}{c:.0f}%"


def xlsx(con, cfg, locs: list[dict], names: list[str], today: date | None = None) -> bytes:
    return build(collect(con, cfg, locs, names, today))
