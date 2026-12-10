"""Số liệu cho các khối của trang Tổng quan: Local SEO, vị trí trung bình GSC. Chỉ đọc SQLite đã lưu (không gọi API trả tiền); mỗi hàm lỗi thì trả None để
trang vẫn hiện các khối khác."""
from datetime import date


def avg_position(con, site: str, s: date, e: date) -> float | None:
    """Vị trí trung bình (trọng số theo lượt hiển thị) của cả site trong kỳ."""
    r = con.execute("SELECT SUM(position * impressions) / NULLIF(SUM(impressions), 0) FROM gsc_site_daily "
                    "WHERE site = ? AND date BETWEEN ? AND ?", (site, s.isoformat(), e.isoformat())).fetchone()
    return round(r[0], 1) if r and r[0] else None


def fit_period(cur: tuple[date, date], prev: tuple[date, date], code: str | None, cmp: str | None,
               last: date) -> tuple[tuple[date, date], tuple[date, date]] | None:
    """Kỳ đang chọn cho một nguồn có ngày cuối riêng (`last`, trễ hơn GSC): kỳ "N ngày gần nhất" (mã dN, hoặc không
    có mã) lùi cả kỳ cho tới `last` (giữ đủ N ngày); kỳ khác cắt phần cuối ở `last`. Kỳ so sánh giữ cách so đang chọn
    (liền trước / cùng kỳ năm trước tính lại theo kỳ mới; tự chọn giữ nguyên). Kỳ nằm hết sau `last` → None."""
    from . import periods as PD
    if cur[1] <= last:
        return cur, prev
    if not code or (code[0] == "d" and code[1:].isdigit()):
        gap = cur[1] - last
        c2 = (cur[0] - gap, last)
    elif cur[0] > last:
        return None
    else:
        c2 = (cur[0], last)
    p2 = prev if cmp and cmp.startswith("r:") else PD.compare(c2, cmp or "prev", code or "")
    return c2, p2


def local(con, cur: tuple[date, date], prev: tuple[date, date], code: str | None = None,
          cmp: str | None = None) -> dict | None:
    """Google Business Profile (các điểm đã liên kết): lượt xem, cuộc gọi, chỉ đường trong kỳ đang chọn (cắt / lùi
    tới ngày có số đầy đủ gần nhất của GBP, xem fit_period), so với kỳ so sánh; `note` khác rỗng khi kỳ so sánh có
    ít ngày có số hơn (PD.thin_note). Kèm điểm đánh giá trung bình và số đánh giá chưa trả lời."""
    from . import gbp as G
    from . import gbp_reviews as GR
    from . import periods as PD
    try:
        locs = G.linked(con)
        if not locs:
            return None
        names = [x["name"] for x in locs]
        last = G.complete_day(con)
        first = con.execute(f"SELECT MIN(day) FROM gbp_daily WHERE location IN ({','.join('?' * len(names))})",
                            names).fetchone()[0]
        st = GR.stats(GR.rows(con, names))
    except Exception:  # noqa: BLE001
        return None
    out = {"locations": len(names), "until": None, "now": None, "prev": None, "reviews": st, "cur": None,
           "prev_range": None, "note": ""}
    fit = fit_period(cur, prev, code, cmp, date.fromisoformat(last)) if last else None
    if fit:
        c2, p2 = fit
        out.update(until=c2[1], cur=c2, prev_range=p2, now=G.totals(con, names, *c2), prev=G.totals(con, names, *p2),
                   note=PD.thin_note(c2, p2, date.fromisoformat(first) if first else None))
    return out
