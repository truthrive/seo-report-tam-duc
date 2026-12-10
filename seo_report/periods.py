"""Kỳ dữ liệu tự chọn kiểu Search Console, dùng chung cho Tổng quan và Báo cáo (không phụ thuộc giao diện).

Kỳ lưu dạng mã ngắn (trong app.storage của từng người) để kỳ "N tháng gần nhất" tự trôi theo dữ liệu mới:
- "d7" / "d28" / "d90": N ngày gần nhất tới ngày cuối có dữ liệu GSC.
- "m3" / "m6" / "m12" / "m16": N tháng dương lịch đã trọn gần nhất.
- "q:YYYY-MM-DD": một quý (ngày đầu quý).
- "r:YYYY-MM-DD:YYYY-MM-DD": từ ngày – đến ngày.
Kỳ so sánh: "prev" (liền trước, cùng số ngày), "yoy" (cùng ngày năm trước), "r:...:..." (tự chọn).
"""
import calendar
from datetime import date, timedelta

DAY_PRESETS = (7, 28, 90)
MONTH_PRESETS = (3, 6, 12, 16)


def _months(end: date, count: int) -> list[tuple[date, date]]:
    from .report import months
    return months(end, count)


def n_months(end: date, n: int) -> tuple[date, date]:
    """N tháng dương lịch đã trọn gần nhất (tháng cuối là tháng trọn mới nhất)."""
    ms = _months(end, n)
    return ms[-1][0], ms[0][1]


def quarters(end: date, count: int = 4) -> list[tuple[date, date]]:
    """Các quý đã trọn dữ liệu tới `end`, quý mới nhất trước."""
    last_full = _months(end, 1)[0][1]
    q_end_month = last_full.month - (last_full.month % 3)  # tháng cuối quý trọn gần nhất (0 = quý 4 năm trước)
    year = last_full.year
    if q_end_month == 0:
        q_end_month, year = 12, year - 1
    out = []
    for _ in range(count):
        s = date(year, q_end_month - 2, 1)
        e = date(year, q_end_month, calendar.monthrange(year, q_end_month)[1])
        out.append((s, e))
        q_end_month -= 3
        if q_end_month <= 0:
            q_end_month, year = q_end_month + 12, year - 1
    return out


def parse_range(text: str) -> tuple[date, date] | None:
    """"r:YYYY-MM-DD:YYYY-MM-DD" (hoặc không có "r:") → (từ, đến); sai định dạng / ngược ngày → None."""
    try:
        a, b = (text or "").removeprefix("r:").split(":")
        s, e = date.fromisoformat(a), date.fromisoformat(b)
    except (ValueError, AttributeError):
        return None
    return (s, e) if s <= e else None


def range_code(p: tuple[date, date]) -> str:
    return f"r:{p[0].isoformat()}:{p[1].isoformat()}"


def resolve(code: str, end: date, earliest: date | None = None) -> tuple[date, date] | None:
    """Mã kỳ → (từ, đến), cắt theo dữ liệu có (không quá `end`, không trước `earliest`). Mã lạ → None."""
    p = None
    if code and code[0] == "d" and code[1:].isdigit():
        n = int(code[1:])
        p = (end - timedelta(days=n - 1), end)
    elif code and code[0] == "m" and code[1:].isdigit():
        p = n_months(end, int(code[1:]))
    elif code and code.startswith("q:"):
        try:
            s = date.fromisoformat(code[2:])
        except ValueError:
            return None
        if s.day != 1 or s.month % 3 != 1:
            return None
        em = s.month + 2
        p = (s, date(s.year, em, calendar.monthrange(s.year, em)[1]))
    elif code and code.startswith("r:"):
        p = parse_range(code)
    if not p:
        return None
    s, e = p
    e = min(e, end)
    if earliest:
        s = max(s, earliest)
    return (s, e) if s <= e else None


def _shift_year(d: date, years: int = -1) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29/02 → 28/02
        return d.replace(year=d.year + years, day=28)


def _months_back(d: date, n: int) -> date:
    """Ngày 1 của tháng cách tháng của `d` n tháng về trước."""
    k = d.year * 12 + d.month - 1 - n
    return date(k // 12, k % 12 + 1, 1)


def compare(cur: tuple[date, date], code: str, period_code: str = "") -> tuple[date, date]:
    """Kỳ so sánh của một kỳ tự chọn: liền trước (mặc định), cùng ngày năm trước, hoặc tự chọn. Kỳ theo tháng (quý,
    N tháng) lùi đúng số tháng (quý 3 → quý 2), kỳ khác lùi cùng số ngày."""
    s, e = cur
    if code == "yoy":
        return _shift_year(s), _shift_year(e)
    if code and code.startswith("r:"):
        p = parse_range(code)
        if p:
            return p
    months = 3 if period_code.startswith("q:") else (
        int(period_code[1:]) if period_code[:1] == "m" and period_code[1:].isdigit() else 0)
    if months and s.day == 1:
        ps = _months_back(s, months)
        if e < _months_back(s, -months) - timedelta(days=1):  # kỳ chưa trọn (quý đang chạy): cùng số ngày từ đầu kỳ
            return ps, ps + (e - s)
        return ps, s - timedelta(days=1)
    n = (e - s).days + 1
    return s - timedelta(days=n), s - timedelta(days=1)


def label(p: tuple[date, date], short: bool = False) -> str:
    """"13/10 – 28/11/2026"; khác năm thì ghi năm cả hai đầu. short: bỏ năm khi cùng năm hiện tại."""
    s, e = p
    if s.year != e.year:
        return f"{s:%d/%m/%Y} – {e:%d/%m/%Y}"
    if short and e.year == date.today().year:
        return f"{s:%d/%m} – {e:%d/%m}"
    return f"{s:%d/%m} – {e:%d/%m/%Y}"


def code_label(code: str, p: tuple[date, date] | None) -> str:
    """Tên kỳ cho nút đang chọn: "28 ngày", "3 tháng", "Quý 3/2026", hoặc khoảng ngày."""
    if code and code[0] == "d" and code[1:].isdigit():
        return f"{code[1:]} ngày"
    if code and code[0] == "m" and code[1:].isdigit():
        return f"{code[1:]} tháng"
    if code and code.startswith("q:") and p:
        return f"Quý {(p[0].month - 1) // 3 + 1}/{p[0].year}"
    return label(p, short=True) if p else "Tùy chọn"


# ---------------------------------------------------------------- kỳ so sánh thiếu dữ liệu, tên kỳ so sánh

def days_in(p: tuple[date, date]) -> int:
    return (p[1] - p[0]).days + 1


def days_from(p: tuple[date, date], earliest: date | None) -> int:
    """Số ngày của kỳ nằm từ `earliest` trở đi (ngày đầu có dữ liệu)."""
    if not earliest:
        return days_in(p)
    return max((p[1] - max(p[0], earliest)).days + 1, 0)


def thin_note(cur: tuple[date, date], prev: tuple[date, date], earliest: date | None = None,
              cur_days: int | None = None, prev_days: int | None = None) -> str:
    """Chuỗi rỗng khi so sánh được; ngược lại một dòng lý do ngắn ("Kỳ so sánh chỉ có số 187/365 ngày") để trang ẩn
    % thay đổi. Hai cách đếm ngày có số: theo ngày đầu có dữ liệu (`earliest`) hoặc đếm sẵn (`cur_days` / `prev_days`,
    nguồn có khoảng trống giữa chừng như Bing). Kỳ so sánh phủ ít hơn kỳ này quá 5% số ngày thì coi là thiếu."""
    n_cur, n_prev = days_in(cur), days_in(prev)
    if prev_days is None:
        if not earliest:
            return ""
        prev_days = days_from(prev, earliest)
    if cur_days is None:
        cur_days = days_from(cur, earliest)
    pc, cc = prev_days / max(n_prev, 1), cur_days / max(n_cur, 1)
    if cc + 0.05 < pc:  # khoảng trống nằm trong kỳ này (nguồn mất số giữa chừng): % giảm giả
        return f"Kỳ này chỉ có số {cur_days}/{n_cur} ngày"
    if prev_days >= n_prev or pc + 0.05 >= cc:
        return ""
    return "Kỳ so sánh chưa có số" if prev_days == 0 else f"Kỳ so sánh chỉ có số {prev_days}/{n_prev} ngày"


def cmp_name(cmp: str | None, prev: tuple[date, date] | None = None) -> str:
    """Tên kỳ so sánh cho ô số / đường nét đứt: "Kỳ trước", "Cùng kỳ năm trước" hoặc khoảng ngày tự chọn."""
    if cmp == "yoy":
        return "Cùng kỳ năm trước"
    if cmp and cmp.startswith("r:") and prev:
        return label(prev, short=True)
    return "Kỳ trước"


# ---------------------------------------------------------------- điểm của biểu đồ theo kỳ

DAY_MAX, WEEK_MAX = 92, 210  # tới ~3 tháng: mỗi ngày một điểm; tới ~7 tháng: theo tuần; dài hơn: theo tháng


def grain(p: tuple[date, date]) -> str:
    n = days_in(p)
    return "day" if n <= DAY_MAX else ("week" if n <= WEEK_MAX else "month")


def ranges(p: tuple[date, date], g: str) -> list[tuple[date, date]]:
    """Các khúc của kỳ theo đơn vị `g` (day / week từ thứ Hai / month theo lịch), cắt theo hai đầu kỳ."""
    s, e = p
    out = []
    d = s
    while d <= e:
        if g == "day":
            nxt = d
        elif g == "week":
            nxt = d + timedelta(days=6 - d.weekday())
        else:
            nxt = date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])
        nxt = min(nxt, e)
        out.append((d, nxt))
        d = nxt + timedelta(days=1)
    return out


def full_len(r: tuple[date, date], g: str) -> int:
    if g == "day":
        return 1
    if g == "week":
        return 7
    return calendar.monthrange(r[0].year, r[0].month)[1]


def _axis(r: tuple[date, date], g: str, year: bool) -> str:
    if g == "month":
        return f"{r[0]:%m/%Y}" if year else f"T{r[0].month}"
    return f"{r[0]:%d/%m/%y}" if year else f"{r[0]:%d/%m}"


def _tip(r: tuple[date, date], g: str) -> str:
    if g == "day":
        return f"{r[0]:%d/%m/%Y}"
    if g == "month" and days_in(r) == full_len(r, g):
        return f"Tháng {r[0]:%m/%Y}"
    return f"{r[0]:%d/%m} – {r[1]:%d/%m/%Y}" if r[0].year == r[1].year else f"{r[0]:%d/%m/%Y} – {r[1]:%d/%m/%Y}"


def axis(cur: tuple[date, date], prev: tuple[date, date] | None = None, g: str | None = None) -> dict:
    """Trục cho biểu đồ kỳ này + kỳ so sánh. Trả {grain, cur, prev: khúc ngày (kỳ so sánh cắt / thêm None cho cùng số
    điểm), labels: nhãn trục (có năm khi kỳ vắt qua hai năm), tips / prev_tips: nhãn đầy đủ có năm cho tooltip,
    partial: khúc đầu / cuối không trọn tuần / tháng (vẽ nhạt hoặc ghi chú)}."""
    g = g or grain(cur)
    cr = ranges(cur, g)
    pr = ranges(prev, g) if prev else []
    year = cur[0].year != cur[1].year or g == "month"
    pr = (pr + [None] * len(cr))[:len(cr)]
    return {"grain": g, "cur": cr, "prev": pr,
            "labels": [_axis(r, g, year) for r in cr],
            "tips": [_tip(r, g) for r in cr],
            "prev_tips": [_tip(r, g) if r else "" for r in pr],
            "partial": [days_in(r) < full_len(r, g) for r in cr]}


def group(daily: dict, rs: list, fn=sum) -> list:
    """Gộp số theo ngày {date: số | None} vào từng khúc: fn(các số có trong khúc); khúc không có ngày nào có số → None
    (vẽ thành khoảng trống, không phải 0). rs có thể chứa None (kỳ so sánh ngắn hơn)."""
    out = []
    for r in rs:
        if not r:
            out.append(None)
            continue
        vals = [v for d, v in daily.items() if r[0] <= d <= r[1] and v is not None]
        out.append(fn(vals) if vals else None)
    return out


GRAIN_NAME = {"day": "ngày", "week": "tuần", "month": "tháng"}
