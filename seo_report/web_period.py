"""Thanh chọn kỳ kiểu Search Console (Tổng quan, Báo cáo): nút gạt kỳ nhanh (kiểu .sr-seg chung của tool) + nút "Thêm"
mở hộp "Khoảng thời gian" có hai tab Chọn kỳ / So sánh. Trên điện thoại một nút tóm tắt mở thẳng hộp này.

Mã kỳ: xem periods.py. Báo cáo dùng thêm "w:<ngày đầu tuần>" và "mo:<ngày đầu tháng>" (kỳ có nhận xét / PDF).
"""
from datetime import date, datetime

from . import periods as PD

COMPARE = (("prev", "Kỳ trước liền kề"), ("yoy", "Cùng kỳ năm trước"), ("custom", "Tùy chọn"))
SEG = "unelevated no-caps dense"


def report_options(ctx: dict) -> dict:
    """Lựa chọn của màn Báo cáo: nút nhanh, các dòng trong tab Chọn kỳ, mã đang chọn."""
    weeks, months, end = ctx["weeks"], ctx["months"], ctx["end"]
    quick = [(f"w:{weeks[0][0].isoformat()}", "Tuần trước"), (f"mo:{months[0][0].isoformat()}", "Tháng trước"),
             ("m3", "3 tháng")]
    rows = [
        ("select", "w", "Tuần", {f"w:{s.isoformat()}": f"{s:%d/%m} – {e:%d/%m/%Y}" for s, e in weeks}),
        ("select", "mo", "Tháng", {f"mo:{s.isoformat()}": f"Tháng {s:%m/%Y}" for s, _ in months}),
        ("select", "q", "Quý", {f"q:{s.isoformat()}": f"Quý {(s.month - 1) // 3 + 1}/{s.year}"
                                for s, _ in PD.quarters(end)}),
        ("seg", "recent", "Gần nhất", {"m3": "3 tháng", "m6": "6 tháng", "m12": "12 tháng"}),
        ("custom", "r", "Tùy chọn"),
    ]
    return {"quick": quick, "rows": rows, "current": ctx["report_code"], "compare": ctx["compare"]}


def dash_options(ctx: dict) -> dict:
    quick = [(f"d{n}", f"{n} ngày") for n in PD.DAY_PRESETS]
    rows = [("seg", "days", "Gần nhất", {f"d{n}": f"{n} ngày" for n in PD.DAY_PRESETS}),
            ("seg", "months", "Dài hơn", {f"m{n}": f"{n} tháng" for n in PD.MONTH_PRESETS[1:]}),
            ("custom", "r", "Tùy chọn")]
    return {"quick": quick, "rows": rows, "current": ctx["dash_code"], "compare": ctx["dash_compare"]}


def url_options(ctx: dict) -> dict:
    """URL Performance: tuần (như trước) hoặc N ngày / N tháng / một tháng / tự chọn."""
    weeks = ctx["weeks"]
    opts = day_options(ctx, ctx["url_code"], ctx["url_compare"],
                       quick=((f"w:{weeks[0][0].isoformat()}", "Tuần trước"), 28, 90))
    opts["rows"].insert(0, ("select", "w", "Tuần", {f"w:{s.isoformat()}": f"{s:%d/%m} – {e:%d/%m/%Y}"
                                                    for s, e in weeks}))
    return opts


def source_ctx(end: date, earliest: date | None = None) -> dict:
    """Ngữ cảnh kỳ cho một nguồn số có ngày cuối riêng (GA4 tới hôm qua, Google Business chậm vài ngày, Bing…)."""
    from . import keywords as K
    from .report import months
    return {"end": end, "earliest": earliest, "weeks": K.weeks(end, 12), "months": months(end, 12)}


def day_options(ctx: dict, code: str, cmp: str, quick=(7, 28, 90), longer=(3, 6, 12, 16), month_pick=True) -> dict:
    """Lựa chọn chung cho các trang số theo ngày: nút nhanh N ngày, hộp có N ngày / N tháng / một tháng / tự chọn."""
    q = [(f"d{n}", f"{n} ngày") if isinstance(n, int) else n for n in quick]
    rows = [("seg", "days", "Gần nhất", {f"d{n}": f"{n} ngày" for n in PD.DAY_PRESETS}),
            ("seg", "months", "Dài hơn", {f"m{n}": f"{n} tháng" for n in longer})]
    if month_pick:
        rows.append(("select", "mo", "Tháng", {f"mo:{s.isoformat()}": f"Tháng {s:%m/%Y}" for s, _ in ctx["months"]}))
    rows.append(("custom", "r", "Tùy chọn"))
    return {"quick": q, "rows": rows, "current": code, "compare": cmp}


def window(ctx: dict, code: str | None, cmp: str | None, default: str = "d28"):
    """(mã, kỳ, kỳ so sánh) của lựa chọn trong trang; mã hỏng / hết hạn thì về `default`."""
    code = code or default
    cur = resolve_any(code, ctx)
    if not cur:
        code, cur = default, resolve_any(default, ctx)
    return code, cur, compare_of(code, cur, cmp or "prev")


def inline(ui, ctx: dict, state: dict, on_change, *, quick=(7, 28, 90), longer=(3, 6, 12, 16), month_pick=True,
           default: str = "d28", show_dates: bool = True):
    """Thanh chọn kỳ nằm trong trang (không tải lại trang): state["period"] / state["cmp"] giữ lựa chọn, đổi xong gọi
    on_change(). Trả (kỳ, kỳ so sánh) đang chọn."""
    code, cur, prev = window(ctx, state.get("period"), state.get("cmp"), default)
    state["period"] = code

    def apply(c, k):
        if not c:
            return
        state["period"], state["cmp"] = c, k or "prev"
        on_change()
    opts = day_options(ctx, code, state.get("cmp") or "prev", quick, longer, month_pick)
    bar(ui, opts, ctx, apply)
    if show_dates:
        ui.label(f"{PD.label(cur, short=True)} · so với {PD.label(prev, short=True)}"
                 + (f" · dữ liệu từ {ctx['earliest']:%d/%m/%Y}" if clipped(code, ctx) else "")).classes("text-xs muted")
    return cur, prev


def resolve_any(code: str, ctx: dict) -> tuple[date, date] | None:
    """Mã kỳ (cả mã tuần / tháng của Báo cáo) → (từ, đến)."""
    if code.startswith("w:"):
        return next(((s, e) for s, e in ctx["weeks"] if s.isoformat() == code[2:]), None)
    if code.startswith("mo:"):
        return next(((s, e) for s, e in ctx["months"] if s.isoformat() == code[3:]), None)
    return PD.resolve(code, ctx["end"], ctx.get("earliest"))


def compare_of(code: str, cur: tuple[date, date], cmp: str) -> tuple[date, date]:
    """Kỳ so sánh giống cách báo cáo tính: tuần / tháng lùi theo lịch (tháng trước, cùng tháng năm trước)."""
    from datetime import timedelta

    from .report import compare_period
    if code.startswith("w:"):
        return compare_period("week", cur, (cur[0] - timedelta(days=7), cur[0] - timedelta(days=1)), cmp)
    if code.startswith("mo:"):
        last = cur[0] - timedelta(days=1)
        return compare_period("month", cur, (last.replace(day=1), last), cmp)
    return PD.compare(cur, cmp, code)


def clipped(code: str, ctx: dict) -> bool:
    """Kỳ bị cắt vì dữ liệu bắt đầu muộn (dự án mới): "12 tháng" thực ra chỉ có vài tuần."""
    if not ctx.get("earliest") or code.startswith(("w:", "mo:")):
        return False
    full, p = PD.resolve(code, ctx["end"]), resolve_any(code, ctx)
    return bool(full and p and p[0] > full[0])


def label_of(code: str, ctx: dict) -> str:
    p = resolve_any(code, ctx)
    if p and clipped(code, ctx):  # tên kỳ ("12 tháng") sẽ sai: ghi khoảng ngày thật
        return PD.label(p, short=True)
    if code.startswith("w:") and p:
        return f"Tuần {p[0]:%d/%m} – {p[1]:%d/%m}"
    if code.startswith("mo:") and p:
        return f"Tháng {p[0]:%m/%Y}"
    return PD.code_label(code, p)


def _seg_btn(ui, text: str, on: bool, on_click, tip: str = ""):
    """Một nút trong khung .sr-seg: nút đang chọn nền trắng, chữ đậm (như ui.toggle của tool)."""
    b = ui.button(text, on_click=on_click).props(SEG + (" color=white text-color=dark" if on else
                                                        " color=transparent text-color=grey-8"))
    b.props["aria-pressed"] = "true" if on else "false"
    if on:
        b.classes("bg-white")
    if tip:
        b.tooltip(tip)
    return b


def bar(ui, opts: dict, ctx: dict, apply, *, compact: bool = False) -> None:
    """Nút gạt kỳ nhanh + nút Thêm (màn rộng). compact=True: một nút tóm tắt mở thẳng hộp chọn kỳ (điện thoại).
    apply(code, compare) lưu lựa chọn rồi tải lại trang."""
    cur = opts["current"]
    quick_codes = [c for c, _ in opts["quick"]]
    dlg = dialog(ui, opts, ctx, apply)
    if compact:
        text = label_of(cur, ctx)
        chip = ui.button(text, icon="event", on_click=dlg.open).props(
            "outline no-caps dense color=grey-9 icon-right=expand_more").classes("sr-top-chip")
        chip.props["aria-label"] = f"Đổi kỳ dữ liệu, đang xem: {text}"
        chip.props["aria-haspopup"] = "dialog"
        return
    keep = opts["compare"] if opts["compare"] in ("prev", "yoy") else "prev"
    with ui.element("div").classes("q-btn-group row no-wrap inline sr-seg sr-seg-main sr-pq").props(
            'role="group" aria-label="Kỳ dữ liệu"'):
        for code, text in opts["quick"]:
            p = resolve_any(code, ctx)
            _seg_btn(ui, text, code == cur, lambda _, c=code: apply(c, keep), PD.label(p) if p else "")
        other = cur not in quick_codes
        more = _seg_btn(ui, label_of(cur, ctx) if other else "Thêm", other, dlg.open)
        more.props("icon-right=arrow_drop_down")
        more.props["aria-haspopup"] = "dialog"


def _vn(iso: str) -> str:
    try:
        return date.fromisoformat(iso).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return ""


def _iso(vn: str) -> str:
    try:
        return datetime.strptime((vn or "").strip(), "%d/%m/%Y").date().isoformat()
    except ValueError:
        return ""


def date_field(ui, label: str, iso: str, on_iso, lo: date | None, hi: date):
    """Ô ngày dd/mm/yyyy (gõ tay hoặc bấm biểu tượng lịch); chỉ cho chọn ngày có dữ liệu."""
    inp = ui.input(label, value=_vn(iso)).props('outlined dense stack-label mask="##/##/####" '
                                                'placeholder="dd/mm/yyyy"').classes("col sr-pd-date")
    lo_s = lo.strftime("%Y/%m/%d") if lo else "1900/01/01"
    with inp:
        with ui.menu().props("no-parent-event") as menu:
            pick = ui.date(value=_vn(iso), mask="DD/MM/YYYY").props(
                f''':options="d => d >= '{lo_s}' && d <= '{hi:%Y/%m/%d}'" first-day-of-week=1 minimal''')
            pick.on_value_change(lambda e: (inp.set_value(e.value), menu.close()))
    with inp.add_slot("append"):
        ui.icon("event", size="18px").classes("cursor-pointer muted sr-pd-cal").on("click", menu.open)
    inp.on("click", menu.open)  # bấm vào ô cũng mở lịch (điện thoại không có biểu tượng lịch cho đủ chỗ)
    inp.on_value_change(lambda e: on_iso(_iso(e.value)))
    return inp


def dialog(ui, opts: dict, ctx: dict, apply):
    """Hộp "Khoảng thời gian": tab Chọn kỳ (mỗi dòng một cách chọn: ô tuần / tháng / quý, nút gạt N tháng, tự chọn từ –
    đến) và tab So sánh (kỳ trước / cùng kỳ năm trước / tự chọn). Dòng cuối tóm tắt kỳ sẽ áp dụng."""
    end, earliest = ctx["end"], ctx.get("earliest")
    cmp0 = opts["compare"] or "prev"
    state = {"cmp": cmp0 if cmp0 in ("prev", "yoy") else ("custom" if cmp0.startswith("r:") else "prev")}
    cur_p = resolve_any(opts["current"], ctx) or (end, end)
    cmp_p = PD.parse_range(cmp0) if cmp0.startswith("r:") else compare_of(opts["current"], cur_p, "prev")
    custom = {"s": cur_p[0].isoformat(), "e": cur_p[1].isoformat()}
    ccustom = {"s": cmp_p[0].isoformat(), "e": cmp_p[1].isoformat()}

    def row_of(code: str) -> str:
        for r in opts["rows"]:
            if r[0] in ("select", "seg") and code in r[3]:
                return r[1]
        return "r"

    picked = {"row": row_of(opts["current"])}
    vals = {r[1]: (opts["current"] if opts["current"] in r[3] else next(iter(r[3])))
            for r in opts["rows"] if r[0] in ("select", "seg")}

    def chosen_code() -> str | None:
        if picked["row"] == "r":
            p = PD.parse_range(f"{custom['s']}:{custom['e']}")
            return PD.range_code(p) if p else None
        return vals.get(picked["row"])

    def chosen_cmp() -> str | None:
        if state["cmp"] != "custom":
            return state["cmp"]
        p = PD.parse_range(f"{ccustom['s']}:{ccustom['e']}")
        return PD.range_code(p) if p else None

    radios: dict = {}
    segs: dict = {}
    cmp_inputs: dict = {}
    syncing = {"on": False}  # đang tự điền ô so sánh: không coi là người dùng gõ

    def cmp_typed(f: str, v: str) -> None:
        ccustom[f] = v
        if not syncing["on"]:
            pick_cmp("custom")
    with ui.dialog() as dlg, ui.card().classes("sr-pd"):
        ui.label("Khoảng thời gian").classes("sr-pd-title")
        with ui.tabs().props("dense no-caps align=left active-color=primary indicator-color=primary").classes(
                "sr-pd-tabs") as tabs:
            t1 = ui.tab("Chọn kỳ")
            t2 = ui.tab("So sánh")
        with ui.tab_panels(tabs, value=t1, animated=False).props("keep-alive").classes("w-full sr-pd-panels"):
            with ui.tab_panel(t1).classes("q-pa-none"):
                for r in opts["rows"]:
                    kind, key = r[0], r[1]
                    with ui.row().classes("sr-pd-row items-center no-wrap w-full"):
                        radios[key] = ui.radio({key: r[2]}, value=key if picked["row"] == key else None,
                                               on_change=lambda e, k=key: pick_row(k) if e.value else None).props(
                            "dense").classes("sr-pd-radio")
                        if kind == "select":
                            ui.select(r[3], value=vals[key],
                                      on_change=lambda e, k=key: (vals.__setitem__(k, e.value), pick_row(k))).props(
                                "outlined dense options-dense").classes("col sr-pd-sel")
                        elif kind == "seg":
                            box = ui.element("div").classes("q-btn-group row no-wrap inline sr-seg")
                            segs[key] = (box, r[3])
                        elif kind == "custom":  # từ ngày – đến ngày nằm ngay trên dòng Tùy chọn
                            with ui.row().classes("sr-pd-dates no-wrap col items-center"):
                                date_field(ui, "Từ ngày", custom["s"],
                                           lambda v: (custom.__setitem__("s", v), pick_row("r")), earliest, end)
                                ui.label("–").classes("muted")
                                date_field(ui, "Đến ngày", custom["e"],
                                           lambda v: (custom.__setitem__("e", v), pick_row("r")), earliest, end)
            with ui.tab_panel(t2).classes("q-pa-none"):
                for k, text in COMPARE:
                    with ui.row().classes("sr-pd-row items-center no-wrap w-full"):
                        radios["cmp:" + k] = ui.radio({k: text}, value=k if state["cmp"] == k else None,
                                                      on_change=lambda e, k_=k: pick_cmp(k_) if e.value else None
                                                      ).props("dense").classes("sr-pd-radio" + (" wide" if k != "custom" else ""))
                        if k != "custom":
                            radios["hint:" + k] = ui.label().classes("sr-pd-hint")
                            continue
                        with ui.row().classes("sr-pd-dates no-wrap col items-center"):
                            cmp_inputs["s"] = date_field(ui, "Từ ngày", ccustom["s"],
                                                         lambda v: cmp_typed("s", v), earliest, end)
                            ui.label("–").classes("muted")
                            cmp_inputs["e"] = date_field(ui, "Đến ngày", ccustom["e"],
                                                         lambda v: cmp_typed("e", v), earliest, end)
        with ui.element("div").classes("sr-pd-foot"):
            summary = ui.label().classes("sr-pd-sum col")
            ui.button("Hủy", on_click=dlg.close).props("flat no-caps")
            ok = ui.button("Áp dụng", on_click=lambda: (dlg.close(), apply(chosen_code(), chosen_cmp()))).props(
                "unelevated no-caps color=primary")

    def draw_seg(key: str) -> None:
        box, choices = segs[key]
        box.clear()
        with box:
            for code, text in choices.items():
                on = picked["row"] == key and vals[key] == code
                _seg_btn(ui, text, on, lambda _, c=code, k=key: (vals.__setitem__(k, c), pick_row(k)))

    def pick_row(key: str) -> None:
        picked["row"] = key
        for k in [r[1] for r in opts["rows"]]:
            radios[k].value = key if k == key else None
        for k in segs:
            draw_seg(k)
        paint()

    def pick_cmp(k: str) -> None:
        state["cmp"] = k
        for k_, _ in COMPARE:
            radios["cmp:" + k_].value = k if k_ == k else None
        paint()

    def paint() -> None:
        code, cmp = chosen_code(), chosen_cmp()
        p = resolve_any(code, ctx) if code else None
        if p:  # ngày cụ thể cạnh từng cách so sánh
            prev_p = compare_of(code, p, "prev")
            radios["hint:prev"].text = PD.label(prev_p, short=True)
            radios["hint:yoy"].text = PD.label(compare_of(code, p, "yoy"), short=True)
            if state["cmp"] != "custom" and cmp_inputs:  # ô tự chọn gợi ý sẵn kỳ trước của kỳ đang chọn
                syncing["on"] = True
                for f, d in (("s", prev_p[0]), ("e", prev_p[1])):
                    ccustom[f] = d.isoformat()
                    cmp_inputs[f].set_value(f"{d:%d/%m/%Y}")
                syncing["on"] = False
        if not p or not cmp:
            summary.text = "Ngày chưa hợp lệ: ngày bắt đầu phải trước ngày kết thúc"
            summary.classes(add="bad")
            ok.disable()
            return
        summary.classes(remove="bad")
        summary.text = f"{PD.label(p, short=True)} · so với {PD.label(compare_of(code, p, cmp), short=True)}"
        ok.enable()

    for k in segs:
        draw_seg(k)
    paint()
    return dlg
