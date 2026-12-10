"""Nhãn + nút ⋮ Đang làm / Đã làm dùng chung cho các tab "Việc nên làm" dạng kiểm tra (xem work_marks.py)."""
from datetime import date, datetime

from . import access as A
from . import ui_theme as T
from . import work_marks as WM

OPTS = {None: [("doing", "Đang làm"), ("done", "Đã làm")],
        "doing": [("done", "Đã làm"), (None, "Bỏ đánh dấu")],
        "done": [("doing", "Chuyển lại Đang làm"), (None, "Bỏ đánh dấu")]}
NOTE = {"doing": "Đã chuyển sang Đang làm", "done": "Đã làm: lần quét / cập nhật số tới sẽ kiểm tra lại",
        None: "Đã bỏ đánh dấu"}


def as_date(v) -> date | None:
    """Ngày của lần quét / cập nhật số (chuỗi ISO, datetime hoặc date) theo giờ máy."""
    if not v:
        return None
    if isinstance(v, datetime):
        return v.astimezone().date() if v.tzinfo else v.date()
    if isinstance(v, date):
        return v
    try:
        d = datetime.fromisoformat(str(v))
    except ValueError:
        return None
    return d.astimezone().date() if d.tzinfo else d.date()


def load(connect, site: str, kind: str) -> dict[str, dict]:
    with connect() as c:
        return WM.marks(c, site, kind)


def count(marks: dict, keys, status: str = "doing") -> int:
    return sum(1 for k in keys if (marks.get(k) or {}).get("status") == status)


def chip(ui, m: dict | None, data_at: date | None = None) -> None:
    """Nhãn trạng thái (không có gì khi chưa đánh dấu)."""
    if not m:
        return
    if m["status"] == "doing":
        T.pill(ui, "Đang làm", "blue").props(f'title="{m["by"] or ""} · {m["at"]:%d/%m}"')
    elif WM.still_there(m, data_at):
        T.pill(ui, "Đã làm · vẫn còn", "amber").props(
            f'title="Đánh dấu Đã làm ngày {m["at"]:%d/%m}, lần cập nhật {data_at:%d/%m} vẫn thấy vấn đề này"')
    else:
        T.pill(ui, "Đã làm", "green").props(f'title="{m["by"] or ""} · {m["at"]:%d/%m} · chờ lần quét tới kiểm tra"')


def menu(ui, connect, site: str, user, kind: str, okey: str, title: str, m: dict | None, on_change) -> None:
    """Nút ⋮ đổi trạng thái (chỉ người có quyền sửa). Bấm không mở / đóng khối chứa nó."""
    if not A.can_edit(user):
        return
    st = (m or {}).get("status")

    def pick(v):
        with connect() as c:
            WM.set_mark(c, site, kind, okey, title, v, str(user), date.today())
        ui.notify(NOTE[v], type="positive", position="bottom-right")
        on_change()
    with ui.button(icon="more_vert").props('flat round dense size=sm color=grey-8 aria-label="Đổi trạng thái việc"'
                                           ).on("click.stop", lambda: None):
        with ui.menu().props("auto-close"):
            for v, label in OPTS[st]:
                ui.menu_item(label, on_click=lambda _, v=v: pick(v))


def mark(ui, connect, site: str, user, kind: str, okey: str, title: str, marks: dict, on_change,
         data_at: date | None = None) -> None:
    """Nhãn + nút ⋮ đặt cạnh nhau (cuối hàng tiêu đề của một việc)."""
    m = marks.get(okey)
    chip(ui, m, data_at)
    menu(ui, connect, site, user, kind, okey, title, m, on_change)


SEV = {"high": ("Cần sửa", "red", "error"), "medium": ("Nên sửa", "amber", "warning"),
       "info": ("Tham khảo", "blue", "info")}


def todo_tab(ui, connect, site: str, user, kind: str, items: list[dict], data_at: date | None = None,
             empty: str = "Không có việc nào cần làm.", st: dict | None = None, before=None,
             card: bool = True, limit: int = 0) -> None:
    """Tab "Việc nên làm" dùng chung: thanh lọc (mức · Đang làm · Đã làm) + danh sách việc, mỗi việc có nhãn và
    nút ⋮ Đang làm / Đã làm. items: [{key, level (high / medium / info), title, detail?, n? (vd. "12 trang"),
    open? (bấm dòng: sang chỗ xem chi tiết)}], nặng trước. before(): vẽ thêm trên danh sách (vd. ghi chú số liệu).
    limit: chỉ hiện N việc đầu, cuối có nút "Xem N việc còn lại"."""
    st = st if st is not None else {}
    order = {"high": 0, "medium": 1, "info": 2}
    items = sorted(items, key=lambda x: order.get(x["level"], 3))

    @ui.refreshable
    def draw() -> None:
        mk = load(connect, site, kind)
        n = {lv: sum(1 for x in items if x["level"] == lv) for lv in SEV}
        opts = {"all": f"Tất cả · {len(items)}"}
        opts.update({lv: f"{SEV[lv][0]} · {n[lv]}" for lv in SEV if n[lv]})
        filter_opts(opts, mk, [x["key"] for x in items])
        flt = st.get("f", "all")
        if flt not in opts:
            flt = "all"
        if before:
            before()
        if not items:
            with ui.row().classes("items-center gap-2 q-pa-md"):
                ui.icon("check_circle", size="22px").style(f"color:{T.GREEN}")
                ui.label(empty).classes("text-sm")
            return
        if len(opts) > 2:
            t_ = ui.toggle(opts, value=flt, on_change=lambda e: (st.update(f=e.value), draw.refresh())).props(
                "unelevated no-caps dense toggle-color=white toggle-text-color=dark text-color=grey-8").classes(
                "sr-seg q-mb-sm")
            t_.props["aria-label"] = "Lọc việc nên làm"
        shown = [x for x in items if flt == "all" or x["level"] == flt or (mk.get(x["key"]) or {}).get("status") == flt]
        rest = 0
        if limit and not st.get("more") and len(shown) > limit + 1:
            shown, rest = shown[:limit], len(shown) - limit
        with ui.element("div").classes("sr-card q-pa-sm w-full" if card else "w-full"):
            with ui.element("div").classes("sr-au-todo"):
                for x in shown:
                    label, tone, icon = SEV.get(x["level"], SEV["info"])
                    with ui.element("div").classes("sr-au-mrow"):
                        can = bool(x.get("open"))
                        row = ui.element("button" if can else "div").classes("sr-au-filter" + ("" if can else " off"))
                        if can:
                            row.props('type="button"')
                            row.on("click", lambda _, f=x["open"]: f())
                        with row:
                            T.status_chip(ui, label, tone, icon)
                            with ui.column().classes("gap-0 sr-au-main").style("min-width:0; flex:1 1 0; text-align:left"):
                                ui.label(x["title"]).classes("text-sm font-semibold")
                                if x.get("detail"):
                                    ui.label(x["detail"]).classes("text-xs muted")
                            if x.get("n"):
                                ui.label(x["n"]).classes("sr-au-num num sr-au-n")
                            if can:
                                ui.icon("chevron_right", size="18px").classes("sr-au-ico")
                        mark(ui, connect, site, user, kind, x["key"], x["title"], mk, draw.refresh, data_at)
            if rest:
                ui.button(f"Xem {rest} việc còn lại", icon="expand_more",
                          on_click=lambda: (st.update(more=True), draw.refresh())).props(
                    "flat no-caps dense color=primary").classes("q-mt-xs")
    draw()


def filter_opts(opts: dict, marks: dict, keys) -> dict:
    """Thêm "Đang làm · n" và "Đã làm · n" vào thanh lọc khi có việc đã đánh dấu."""
    keys = list(keys)
    for st, name in WM.STATUSES.items():
        n = count(marks, keys, st)
        if n:
            opts[st] = f"{name} · {n}"
    return opts
