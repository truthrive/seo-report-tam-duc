"""Khung form trong hộp thoại dùng chung (mẫu chốt 2026-12-09, theo kiểu hộp thoại "Kết nối tài khoản ngân hàng").

    dlg, card = FK.dialog(ui, width=640)
    with card:
        FK.head(ui, "Giờ lễ / giờ đặc biệt", "event_busy", "Áp dụng cho các chi nhánh và ngày đã chọn", dlg.close)
        with FK.body(ui):
            with FK.field(ui, "Chi nhánh"):
                ui.select(...).props("outlined dense")
            FK.options(ui, [("closed", "block", "Đóng cửa", "Mô tả một dòng"), ...], value, on_change)
        with FK.foot(ui):
            ui.button("Hủy", ...).props(FK.SECONDARY)
            ui.button("Lưu", ...).props(FK.PRIMARY)

- Đầu form: ô icon xanh nhạt + tiêu đề 19px + một dòng mô tả; nút ✕ bên phải; có `on_back` thì ô icon thành nút quay lại.
- Nhãn đặt phía trên ô nhập (không dùng nhãn nổi trong ô), gợi ý nhỏ phía dưới.
- Chọn một trong vài cách: thẻ lựa chọn (icon, tên, mô tả, nút tròn bên phải); đang chọn viền xanh, nền xanh rất nhạt.
- Chân form: đường kẻ trên, nút phụ viền rồi nút chính (nền mực) ở cuối bên phải.
"""
from __future__ import annotations

PRIMARY = "unelevated no-caps color=primary"
SECONDARY = "outline no-caps color=grey-9"


def dialog(ui, width: int = 640, persistent: bool = False):
    """(dialog, card): card là khung form trắng bo 18px, không đệm (đầu / thân / chân tự đệm)."""
    dlg = ui.dialog()
    if persistent:
        dlg.props("persistent")
    with dlg:
        card = ui.card().classes("sr-fm").style(f"width:{width}px")
    dlg.on("hide", dlg.delete)
    return dlg, card


def head(ui, title: str, icon: str, sub: str = "", on_close=None, on_back=None) -> None:
    with ui.element("div").classes("sr-fm-head"):
        if on_back:
            b = ui.element("button").props('type="button" aria-label="Quay lại"').classes("sr-fm-ico is-btn")
            b.on("click", lambda _: on_back())
            with b:
                ui.icon("arrow_back", size="20px")
        else:
            with ui.element("div").classes("sr-fm-ico"):
                ui.icon(icon, size="20px").props('aria-hidden="true"')
        with ui.element("div").classes("sr-fm-titles"):
            ui.label(title).classes("sr-fm-title")
            if sub:
                ui.label(sub).classes("sr-fm-sub")
        if on_close:
            ui.button(icon="close", on_click=on_close).props('flat round dense aria-label="Đóng"').classes(
                "sr-fm-x")


def steps(ui, labels: list[str], current: int) -> None:
    """Thanh bước (0-based): bước xong có dấu ✓ xanh, bước đang làm là viên xanh nhạt, bước sau chữ xám."""
    with ui.element("div").classes("sr-fm-steps"):
        for i, lab in enumerate(labels):
            if i:
                ui.element("span").classes("sr-fm-step-line" + (" done" if i <= current else ""))
            st = "done" if i < current else "on" if i == current else ""
            with ui.element("div").classes(f"sr-fm-step {st}"):
                with ui.element("span").classes("sr-fm-step-n"):
                    if i < current:
                        ui.icon("check", size="14px")
                    else:
                        ui.label(str(i + 1))
                ui.label(lab)


def body(ui, classes: str = ""):
    return ui.element("div").classes(f"sr-fm-body {classes}".strip())


def foot(ui):
    return ui.element("div").classes("sr-fm-foot")


def field(ui, label: str, hint: str = "", classes: str = ""):
    """Nhãn phía trên + ô nhập (vẽ trong khối with) + gợi ý nhỏ phía dưới."""
    box = ui.element("div").classes(f"sr-fm-field {classes}".strip())
    with box:
        ui.label(label).classes("sr-fm-label")
    if hint:
        # gợi ý vẽ sau ô nhập: đặt order để luôn nằm cuối khối
        with box:
            ui.label(hint).classes("sr-fm-hint")
    return box


def section(ui, title: str):
    """Tiêu đề nhỏ chia các phần trong thân form (chữ thường đậm, không in hoa)."""
    return ui.label(title).classes("sr-fm-sec")


def options(ui, opts: list[tuple], value, on_change, multi: bool = False, cols: int = 1, label: str = ""):
    """Thẻ lựa chọn. opts: [(value, icon, tên, mô tả)]. multi: chọn nhiều (value là list), dấu ô vuông thay nút tròn.
    cols: số cột trên màn rộng (điện thoại luôn một cột). Trả về hàm get() đọc giá trị hiện tại."""
    state = {"v": list(value or []) if multi else value}
    cards: dict = {}

    def paint():
        for v, (el, mark) in cards.items():
            on = v in state["v"] if multi else v == state["v"]
            el.classes(add="on") if on else el.classes(remove="on")
            el.props(f'aria-checked="{str(on).lower()}"')
            mark.props(f'name={"check_box" if on else "check_box_outline_blank"}' if multi else
                       f'name={"radio_button_checked" if on else "radio_button_unchecked"}')

    def pick(v):
        if multi:
            state["v"] = [x for x in state["v"] if x != v] if v in state["v"] else state["v"] + [v]
        else:
            if state["v"] == v:
                return
            state["v"] = v
        paint()
        on_change(state["v"])

    grid = ui.element("div").classes(f"sr-fm-opts cols-{cols}").props(
        f'role="{"group" if multi else "radiogroup"}"' + (f' aria-label="{label}"' if label else ""))
    with grid:
        for o in opts:
            v, icon, title, desc = (list(o) + ["", ""])[:4]
            el = ui.element("button").props(f'type="button" role="{"checkbox" if multi else "radio"}"').classes(
                "sr-fm-opt")
            el.on("click", lambda _, v=v: pick(v))
            with el:
                if icon:
                    with ui.element("span").classes("sr-fm-opt-ico"):
                        ui.icon(icon, size="20px").props('aria-hidden="true"')
                with ui.element("span").classes("sr-fm-opt-txt"):
                    ui.label(title).classes("sr-fm-opt-title")
                    if desc:
                        ui.label(desc).classes("sr-fm-opt-desc")
                mark = ui.icon("radio_button_unchecked", size="22px").classes("sr-fm-opt-mark").props(
                    'aria-hidden="true"')
            cards[v] = (el, mark)
    paint()
    return lambda: state["v"]


def confirm(ui, title: str, text: str, ok_label: str, on_ok, icon: str = "help_outline", ok_icon: str = "",
            danger: bool = False, note: str = "", width: int = 460):
    """Hộp xác nhận nhỏ cùng kiểu khung form. on_ok(dlg, ok_button) có thể là async; tự đóng hay không do on_ok."""
    dlg, card = dialog(ui, width=width)
    with card:
        head(ui, title, icon, "", dlg.close)
        if danger:
            card.classes("is-danger")
        with body(ui):
            ui.label(text).classes("text-sm").style("color:#3A3D36")
            if note:
                ui.label(note).classes("sr-fm-hint")
        with foot(ui):
            ui.button("Hủy", on_click=dlg.close).props(SECONDARY)
            ok = ui.button(ok_label, icon=ok_icon or None).props(
                "unelevated no-caps color=negative" if danger else PRIMARY)
    ok.on_click(lambda: on_ok(dlg, ok))
    dlg.open()
    return dlg
