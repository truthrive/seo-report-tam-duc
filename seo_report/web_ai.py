"""Màn AI Search & GEO (R2): tab Tổng quan và Nguồn AI, dùng chung bộ lọc kỳ / so sánh / nguồn / quốc gia.

Dữ liệu lấy qua `AIAnalytics` (truy vấn GA4 trong luồng nền, có cache). Màn chỉ hiển thị, không tự tính lại rate.
"""
import csv
import io
from datetime import date, timedelta

from . import ai_classifier as C
from . import ai_format as F
from . import periods as PD
from . import ui_theme as T
from .ai_analytics import AIAnalytics, Filters

GREEN, LIME, RED, MUTED, BLUE = "#1E7C31", "#9BB823", "#C2410C", "#6B6A5E", "#2563EB"
# Cột rate trong bảng giữ số (để sắp xếp đúng) và chỉ định dạng khi hiển thị.
PCT_JS = "val => val.toLocaleString('vi-VN', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + '%'"
PRESETS = {"week": "Tuần đang chọn", "7": "7 ngày", "28": "28 ngày", "90": "90 ngày", "last_month": "Tháng trước",
           "custom": "Tùy chọn"}
KPI_ICONS = {"Phiên AI": ("smart_toy", "green"), "Tỷ lệ AI": ("pie_chart", "blue"),
             "Tỷ lệ AI (nhóm organic)": ("donut_small", "blue"), "Phiên có tương tác": ("how_to_reg", "lime"),
             "Tỷ lệ tương tác": ("touch_app", "lime"), "Thời gian tương tác TB/phiên": ("timer", "purple"),
             "Sự kiện chính": ("flag", "amber"), "Tỷ lệ phiên có sự kiện chính": ("percent", "amber")}


def preset_range(key: str, today: date) -> tuple[date, date]:
    end = today - timedelta(days=1)
    if key in ("7", "28", "90"):
        return end - timedelta(days=int(key) - 1), end
    if key == "last_week":
        monday = today - timedelta(days=today.weekday() + 7)
        return monday, monday + timedelta(days=6)
    if key == "last_month":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    return end - timedelta(days=27), end


def _key_event_names(cfg) -> list[str]:
    from . import auth, ga4
    try:
        return ga4.key_events(auth.build_ga4_admin(auth.get_credentials(cfg, need=auth.ALL_SCOPES)), cfg.ga4_property)
    except Exception:  # noqa: BLE001  (Admin API lỗi thì bỏ bảng key event, không chặn cả màn)
        return []


def landing_types(con, site: str, paths: list[str]) -> dict[str, str]:
    """Loại trang (taxonomy của màn Quản lý URL) cho từng landingPage GA4. GA4 trả đường dẫn không có tên miền và
    thường thiếu / cuối, nên thử khớp cả hai dạng; không khớp thì ghi rõ, không đoán."""
    from . import urls as U
    origin = site.rstrip("/")
    out = {}
    for p in paths:
        if p in ("(not set)", ""):
            out[p] = "Không xác định"
            continue
        url_id = U._match_existing(con, site, U.normalize(origin + p))
        row = con.execute("SELECT type FROM urls WHERE id = ?", (url_id,)).fetchone() if url_id else None
        out[p] = (row[0] or "Chờ đọc schema") if row else "Chưa có trong dữ liệu GSC"
    return out


def _make_analytics(cfg, connect_db):
    from . import auth, ga4_query
    creds = auth.get_credentials(cfg, need=auth.ALL_SCOPES)
    client = ga4_query.GA4Client(auth.build_ga4_data(creds), cfg.ga4_property, connect_db())
    return AIAnalytics(client)


TAB_SLUGS = {"tong-quan": "Tổng quan", "nguon": "Nguồn AI", "trang-dich": "Trang đích", "dia-ly": "Nguồn AI"}
LAZY = {"Trang đích": "land", "Địa lý": "geo"}


def ai_range(p: tuple[date, date], bounds: tuple[date, date] | None) -> tuple[date, date] | None:
    """Phần kỳ GA4 `p` mà file AI của Search Console có số (bounds = ngày đầu / cuối của file); không có → None."""
    if not bounds:
        return None
    s, e = max(p[0], bounds[0]), min(p[1], bounds[1])
    return (s, e) if s <= e else None


def trend_daily(tr: dict) -> tuple[dict[str, dict[date, int]], list[str]]:
    """Điểm xu hướng GA4 (theo ngày "YYYYMMDD" hoặc theo tuần) → {tên đường: {ngày: số}}, danh sách tên đường."""
    pts = tr.get("data", {}).get("points", []) or []
    names = list(tr.get("data", {}).get("series", []) or [])
    out: dict[str, dict[date, int]] = {n: {} for n in names}
    for p in pts:
        raw = p.get("date") or p.get("week") or ""
        try:
            d = date(int(raw[:4]), int(raw[4:6]), int(raw[6:8])) if "-" not in raw else date.fromisoformat(raw)
        except ValueError:
            continue
        for n in names:
            out[n][d] = p.get(n, 0)
    return out, names


def _cat_chart(ax: dict, series: list[dict], **opts) -> dict:
    """Cấu hình ECharts có trục theo periods.axis: nhãn trục ngắn, tooltip ghi ngày đầy đủ có năm; khúc đầu / cuối
    chưa trọn tuần / tháng ghi rõ trong tooltip, cột của khúc đó vẽ nhạt."""
    import json
    unit = {"week": "tuần", "month": "tháng"}.get(ax["grain"])
    tips = [t + (f" (chưa trọn {unit})" if unit and part else "") for t, part in zip(ax["tips"], ax["partial"])]
    for s in series:
        if s.get("type") == "bar" and any(ax["partial"]):
            color = (s.get("itemStyle") or {}).get("color")
            s["data"] = [{"value": v, "itemStyle": {**(s.get("itemStyle") or {}), "color": color,
                                                     "opacity": 0.45 if part else 1}}
                         for v, part in zip(s["data"], ax["partial"])]
    fmt = (
        "ps => { const X = " + json.dumps(tips, ensure_ascii=False) + "; "
        "const esc = s => String(s).replace(/[&<>\"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', "
        "'\"': '&quot;', \"'\": '&#39;'}[c])); "
        "return esc(X[ps[0].dataIndex] || '') + ps.map(p => '<br/>' + p.marker + esc(p.seriesName) + ': <b>' + "
        "(p.value == null ? '–' : Number(p.value).toLocaleString('vi-VN')) + '</b>').join(''); }")
    out = {"tooltip": {"trigger": "axis", ":formatter": fmt},
           "xAxis": {"type": "category", "data": ax["labels"], "axisTick": {"show": False}},
           "yAxis": {"type": "value"}, "series": series}
    out.update(opts)
    return out


def period_ctx(today: date) -> dict:
    """Ngữ cảnh kỳ của màn AI: số GA4 có tới hôm qua."""
    from . import web_period as WP
    return WP.source_ctx(today - timedelta(days=1))


def _legacy_code(params: dict, today: date, week) -> str | None:
    """Link cũ (?preset=7|28|90|last_month|week|custom&from&to) → mã kỳ mới."""
    from . import periods as PD
    key = params.get("preset")
    if key in ("7", "28", "90"):
        return f"d{key}"
    if key == "last_month":
        return "mo:" + preset_range("last_month", today)[0].isoformat()
    if key == "week" and week:
        return PD.range_code(week)
    if key == "custom":
        return "r:{}:{}".format(params.get("from"), params.get("to"))
    return None


def state_from_params(params: dict, today: date, week: tuple[date, date] | None = None) -> dict:
    """Bộ lọc lấy từ địa chỉ trang (?p=…&cmp=…&source=…), để tải lại hoặc gửi link vẫn giữ nguyên. Kỳ dùng mã chung
    của thanh chọn kỳ (periods.py); link cũ ?preset=… vẫn mở đúng. Giá trị sai thì về 28 ngày, so với kỳ liền trước."""
    from . import web_period as WP
    cmp = params.get("cmp") or "prev"
    code, (start, end), prev = WP.window(period_ctx(today), params.get("p") or _legacy_code(params, today, week),
                                         cmp)
    return {"period": code, "cmp": cmp if cmp in ("prev", "yoy") or cmp.startswith("r:") else "prev",
            "start": start, "end": end, "compare": prev,
            "source": params.get("source") or None, "country": params.get("country") or None,
            "landing": params.get("landing") or None,
            "tab": TAB_SLUGS.get(params.get("tab"), "Tổng quan")}


def params_from_state(state: dict, tab: str) -> dict:
    out = {"p": state["period"]}
    if state["cmp"] != "prev":
        out["cmp"] = state["cmp"]
    for k in ("source", "country", "landing"):
        if state[k]:
            out[k] = state[k]
    slug = next((k for k, v in TAB_SLUGS.items() if v == tab), None)
    if slug and slug != "tong-quan":
        out["tab"] = slug
    return out


def _parse_vn(text: str) -> date:
    """dd/mm/yyyy → date (ô ngày hiện kiểu Việt Nam, không theo ngôn ngữ trình duyệt)."""
    from datetime import datetime
    return datetime.strptime((text or "").strip(), "%d/%m/%Y").date()


def _date_field(ui, label: str, value: date):
    """Ô ngày dd/mm/yyyy kèm lịch chọn ngày. field.picker là lịch (để bắt sự kiện chọn ngày)."""
    field = ui.input(label, value=f"{value:%d/%m/%Y}").props('dense outlined mask="##/##/####"').classes("w-40")
    with field.add_slot("append"):
        icon = ui.icon("event").classes("cursor-pointer")
        with ui.menu() as menu:
            field.picker = ui.date(mask="DD/MM/YYYY").bind_value(field).props("minimal")
            field.picker.on("update:model-value", menu.close)
    icon.on("click", menu.open)
    return field


def _local_time(iso_utc: str) -> str:
    from datetime import datetime, timezone
    try:
        t = datetime.fromisoformat(iso_utc.replace("Z", "+00:00"))
    except ValueError:
        return iso_utc
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return f"{t.astimezone():%H:%M %d/%m/%Y}"


def build_ai_page(ui, cfg, connect, user: str, params: dict | None = None,
                  week: tuple[date, date] | None = None) -> None:
    from nicegui import background_tasks, run

    from . import db
    from .access import can_edit
    from .access import is_client
    ed = can_edit(user)  # người chỉ xem: không nhập/ẩn file GSC, không đổi ngưỡng quy tắc
    cl = is_client(user)  # khách hàng: chỉ xem kết quả, gộp Trang đích / AI trên Google vào Tổng quan

    if not cfg.ga4_property:
        ui.label("Traffic từ AI").classes("text-2xl font-semibold")
        if not ed:  # khách: không cần biết cách cài
            T.empty_state(ui, "insights", "Chưa có số liệu", "Đội SEO đang chuẩn bị số liệu này.")
            return
        ui.label("Chưa kết nối GA4: gắn GA4 property cho dự án ở màn Dự án (Quản trị → Dự án → Sửa).").classes("text-negative")
        return

    from urllib.parse import urlencode
    init = state_from_params(params or {}, date.today(), week)
    pctx = period_ctx(date.today())
    state = {**{k: init[k] for k in ("period", "cmp", "start", "end", "compare", "source", "country", "landing")},
             "data": None, "loading": False, "error": None,
             "land": None, "geo": None, "top": None, "lazy_loading": set(), "events": None}
    client = ui.context.client

    def cmp_label() -> str:
        """Tên kỳ so sánh cho cột "So với …": kỳ trước / cùng kỳ năm trước / khoảng ngày tự chọn."""
        n = PD.cmp_name(state["cmp"], state["compare"])
        return n[:1].lower() + n[1:]

    # ---- Bộ lọc chung ----
    T.page_header(ui, "auto_awesome", "Traffic từ AI",
                  "ChatGPT, Gemini, Perplexity… đưa bao nhiêu khách về website?", tone="purple")
    with ui.element("div").classes("sr-card q-px-md q-py-sm w-full"), \
            ui.row().classes("w-full items-center gap-3"):
        ui.icon("tune", size="18px").classes("muted")
        period_box = ui.row().classes("items-center gap-2")
        ui.space()
        refresh_btn = ui.button(icon="refresh", on_click=lambda: load(force=True)).props("flat round").tooltip(
            "Làm mới dữ liệu (bỏ cache GA4)")
        if cl:  # khách: không cần nút kỹ thuật
            refresh_btn.set_visibility(False)
    with ui.row().classes("items-center gap-2"):
        filter_chips = ui.row().classes("gap-2")

    with ui.tabs().props("align=left no-caps dense").classes("w-full sr-tabs q-mt-sm") as tabs:
        t_over = ui.tab("Tổng quan")
        t_src = ui.tab("Nguồn AI")
        t_land = ui.tab("Trang đích")
        t_geo = ui.tab("Địa lý")
    tab_by_name = {t._props["name"]: t for t in (t_over, t_src, t_land, t_geo)}
    t_geo.set_visibility(False)  # quốc gia hiện ngay trong tab Nguồn AI
    if cl:  # khách hàng: Trang đích gộp gọn vào Tổng quan
        t_land.set_visibility(False)
        if init["tab"] == t_land._props["name"]:
            init["tab"] = t_over._props["name"]
    tabs.set_value(tab_by_name[init["tab"]])
    panels = ui.tab_panels(tabs, value=tab_by_name[init["tab"]]).classes("w-full")

    def sync_url():
        """Ghi bộ lọc + tab đang mở lên địa chỉ trang (không tải lại trang)."""
        name = getattr(tabs.value, "_props", {}).get("name", tabs.value)
        q = urlencode(params_from_state(state, name))
        client.run_javascript(f"history.replaceState(null, '', '/ai{'?' + q if q else ''}')")

    # ---- Tải dữ liệu (luồng nền) ----
    async def load(force: bool = False):
        force = force and not cl  # nút làm mới chỉ ẩn ở giao diện: khách gửi tay sự kiện cũng không xóa được cache
        state["loading"], state["error"] = True, None
        render.refresh()
        refresh_btn.props("loading")
        start, end = state["start"], state["end"]
        f = Filters(source=state["source"], country=state["country"], landing_page=state["landing"])
        interval = "day"  # gộp tuần / tháng ở trang theo periods.axis (nhãn có năm, khúc chưa trọn)

        def work():
            ai = _make_analytics(cfg, lambda: db.connect(cfg.db_path))
            if force:
                ai.client.clear_cache()
            if state["events"] is None:
                state["events"] = _key_event_names(cfg)
            return {"summary": ai.summary(start, end, f, compare=state["compare"]),
                    "sources": ai.sources(start, end, Filters(country=state["country"]), compare=state["compare"]),
                    "trend": ai.trend(start, end, f, interval=interval),
                    "key_events": ai.key_events(start, end, state["events"], f) if state["events"] else None}

        state["land"] = state["geo"] = state["top"] = None
        sync_url()  # bộ lọc đổi: tab tải sau phải tải lại
        try:
            state["data"] = await run.io_bound(work)
        except (Exception, SystemExit) as e:  # token thiếu quyền, mất mạng…
            state["error"], state["data"] = str(e), None
        finally:
            state["loading"] = False
            refresh_btn.props(remove="loading")
        render.refresh()
        lazy_load(tabs.value)

    def lazy_load(tab):
        name = getattr(tab, "_props", {}).get("name", tab)
        extra = (["geo"] if name == "Nguồn AI" else []) + (["top"] if cl and name == "Tổng quan" else [])
        for kind in ([LAZY[name]] if name in LAZY else []) + extra:
            if state[kind] is None:
                background_tasks.create(load_extra(kind))

    async def load_extra(kind: str):
        """Tab Trang đích / Địa lý chỉ tải khi mở tới, để tab Tổng quan không phải chờ thêm truy vấn."""
        if kind in state["lazy_loading"] or state["error"]:
            return
        state["lazy_loading"].add(kind)
        render.refresh()
        start, end = state["start"], state["end"]
        f = Filters(source=state["source"], country=state["country"], landing_page=state["landing"])
        interval = "day"  # gộp tuần / tháng ở trang theo periods.axis (nhãn có năm, khúc chưa trọn)

        def work():
            ai = _make_analytics(cfg, lambda: db.connect(cfg.db_path))
            if kind == "land":
                land = ai.landing_pages(start, end, f, compare=state["compare"], limit=1000)
                organic = ai.organic_by_landing(start, end, Filters(country=state["country"]))
                with connect() as c:
                    types = landing_types(c, cfg.site_url, [r["landingPage"] for r in land["data"].get("rows", [])])
                groups: dict[str, list[str]] = {}
                for path, t in types.items():
                    if path not in ("(not set)", ""):
                        groups.setdefault(t, []).append(path)
                seg = ai.segments(start, end, groups, f, compare=state["compare"])
                return {"pages": land, "organic": organic, "types": types, "segments": seg}
            if kind == "top":  # khách: 5 trang đích nhiều phiên AI nhất, hiện ở Tổng quan
                return ai.landing_pages(start, end, f, compare=False, limit=10)
            return {"countries": ai.countries(start, end, Filters(source=state["source"]), compare=state["compare"],
                                              limit=250),
                    "matrix": ai.country_sources(start, end, Filters(country=state["country"])),
                    "trend": ai.country_trend(start, end, Filters(source=state["source"]), interval=interval)}

        try:
            state[kind] = await run.io_bound(work)
        except (Exception, SystemExit) as e:
            state[kind] = {"error": str(e)}
        finally:
            state["lazy_loading"].discard(kind)
        render.refresh()

    def set_filter(key, value):
        state[key] = value
        draw_chips()
        background_tasks.create(load())

    def draw_chips():
        filter_chips.clear()
        with filter_chips:
            for key, label in [("source", "Nguồn"), ("country", "Quốc gia"), ("landing", "Trang đích")]:
                if state[key]:
                    T.filter_chip(ui, f"{label}: {F.SOURCE_NAMES.get(state[key], state[key])}",
                                  lambda k=key: set_filter(k, None))

    def draw_period() -> None:
        """Thanh chọn kỳ chung (như Tổng quan): đổi kỳ / kỳ so sánh thì tải lại số, không tải lại trang."""
        from . import web_period as WP
        period_box.clear()
        with period_box:
            _, (s, t), prev = WP.window(pctx, state["period"], state["cmp"])
            state["start"], state["end"], state["compare"] = s, t, prev
            WP.inline(ui, pctx, state, on_period)

    def on_period() -> None:
        draw_period()
        sync_url()
        background_tasks.create(load())

    draw_period()

    # ---- Hiển thị ----
    def warnings_box(envs):
        seen, items = set(), []
        for env in envs:
            for w in env.get("warnings", []):
                if (w["code"], w["message"]) not in seen:
                    seen.add((w["code"], w["message"]))
                    items.append(w)
        if not items:
            return
        titles = ", ".join(dict.fromkeys(F.WARNING_TITLES.get(w["code"], w["code"]) for w in items))
        with ui.expansion(f"Lưu ý dữ liệu ({len(items)}): {titles}", icon="info").classes("w-full").props(
                "dense header-class=text-orange-10").style(
                "background: #FFF8E6; border: 1px solid #F2D9A6; border-radius: 10px"):
            for w in items:
                with ui.row().classes("items-start gap-2 no-wrap q-px-sm"):
                    ui.icon("info", color="orange-8", size="16px")
                    ui.label(f"{F.WARNING_TITLES.get(w['code'], w['code'])}: {w['message']}").classes("text-sm")

    def provenance(env):
        meta = env.get("sourceMeta", {})
        cls = env.get("classification", {})
        when = (meta.get("queriedAt") or "")[:16].replace("T", " ")
        ui.label(f"Số từ Google Analytics · cập nhật lúc {when}").classes("text-xs muted")

    def kpi_card(title, value, delta="", good=None, hint=""):
        icon, tone = KPI_ICONS.get(title, ("insights", "green"))
        T.kpi(ui, icon, title, value, delta, good, hint, tone=tone)

    def sign(v):
        return None if v is None or v == 0 else v > 0

    def safe(fn, d):
        """Lỗi khi vẽ hiện ngay trên màn (kèm chi tiết) thay vì để trống."""
        import traceback
        try:
            fn(d)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            ui.label(f"Lỗi hiển thị: {type(e).__name__}: {e}").classes("text-negative text-sm")

    @ui.refreshable
    def render():
        panels.clear()
        with panels:
            with ui.tab_panel(t_over).classes("sr-panel-card"):
                if state["loading"] and not state["data"]:
                    for _ in range(3):
                        T.skeleton(ui).classes("w-full").style("height: 90px")
                elif state["error"]:
                    error_state()
                elif state["data"]:
                    safe(overview, state["data"])
            with ui.tab_panel(t_src).classes("sr-panel-card"):
                if state["loading"] and not state["data"]:
                    T.skeleton(ui).classes("w-full").style("height: 300px")
                elif state["error"]:
                    error_state()
                elif state["data"]:
                    safe(sources_tab, state["data"])
                    ui.separator().classes("q-my-md")
                    ui.label("Theo quốc gia").classes("text-lg font-semibold")
                    if state["geo"] is None or "geo" in state["lazy_loading"]:
                        T.skeleton(ui).classes("w-full").style("height: 200px")
                    elif state["geo"].get("error"):
                        ui.label(f"Không tải được: {state['geo']['error']}").classes("text-negative")
                    else:
                        safe(geo_tab, state["geo"])
            for tab, kind, fn in [(t_land, "land", land_tab)]:
                with ui.tab_panel(tab).classes("sr-panel-card"):
                    if state["error"]:
                        error_state()
                    elif state[kind] is None or kind in state["lazy_loading"]:
                        ui.label("Đang tải dữ liệu từ GA4…").classes("text-sm muted")
                        T.skeleton(ui).classes("w-full").style("height: 300px")
                    elif state[kind].get("error"):
                        ui.label(f"Không tải được: {state[kind]['error']}").classes("text-negative")
                    else:
                        safe(fn, state[kind])

    def error_state():
        with ui.card().props("flat bordered").classes("w-full q-pa-lg items-center"):
            ui.icon("cloud_off", size="40px", color="grey-6")
            ui.label("Không tải được dữ liệu GA4").classes("text-base font-semibold")
            ui.label(state["error"]).classes("text-sm muted")
            ui.button("Thử lại", on_click=lambda: load()).props("outline no-caps")

    def overview(d):
        s, tr = d["summary"], d["trend"]
        if s["status"] == "ERROR":
            state["error"] = s["warnings"][0]["message"] if s["warnings"] else "Lỗi GA4"
            error_state()
            return
        if state["loading"]:
            ui.linear_progress(show_value=False).props("indeterminate color=primary")
        warnings_box([s, tr])
        a, dl = s["data"]["ai"], s["data"]["aiDeltas"] or {}

        def prev_of(key):
            return (s["data"]["aiPrev"] or {}).get(key) if s["data"]["aiPrev"] else None
        sh = s["data"]["share"]
        with T.kpi_row(ui):
            kpi_card("Phiên AI", F.n(a["sessions"]), F.delta_pct(dl.get("sessions"), prev_of("sessions")),
                     sign(dl.get("sessions")))
            kpi_card("Tỷ lệ AI", F.pct(sh["ofAllSessions"]), hint=f"trên tổng {F.n(sh['allSessions'])} phiên của site")
            kpi_card("Tỷ lệ AI (nhóm organic)", F.pct(sh["ofOrganicBase"]),
                     hint=f"trên {F.n(sh['organicBase'])} phiên AI + Organic Search + Social")
            kpi_card("Phiên có tương tác", F.n(a["engagedSessions"]), F.delta_pct(dl.get("engagedSessions"), prev_of("engagedSessions")),
                     sign(dl.get("engagedSessions")))
        with T.kpi_row(ui):
            kpi_card("Tỷ lệ tương tác", F.pct(a["engagementRate"]), F.delta_points(dl.get("engagementRate")),
                     sign(dl.get("engagementRate")))
            kpi_card("Thời gian tương tác TB/phiên", F.mmss(a["avgEngagementTimePerSession"]),
                     F.delta_pct(dl.get("avgEngagementTimePerSession")), sign(dl.get("avgEngagementTimePerSession")))
            kpi_card("Sự kiện chính", F.n(a["keyEvents"]), F.delta_pct(dl.get("keyEvents"), prev_of("keyEvents")), sign(dl.get("keyEvents")),
                     hint=f"{F.per100(a['keyEventsPer100Sessions'])} sự kiện chính / 100 phiên")
            kpi_card("Tỷ lệ phiên có sự kiện chính", F.pct(a["sessionKeyEventRate"]),
                     F.delta_points(dl.get("sessionKeyEventRate")), sign(dl.get("sessionKeyEventRate")),
                     hint="% phiên có ít nhất 1 sự kiện chính")
        paid = s["data"]["paidAi"]
        if paid["sessions"]:
            ui.label(f"Không tính {F.n(paid['sessions'])} phiên quảng cáo từ AI.").classes(
                "text-xs muted")

        ax = PD.axis((state["start"], state["end"]))
        daily, _ = trend_daily(tr)

        def line(name):
            return PD.group(daily.get(name, {}), ax["cur"])
        ui.label("Phiên theo " + PD.GRAIN_NAME[ax["grain"]]).classes("text-lg font-semibold q-mt-md")
        ui.echart(_cat_chart(ax, [
            {"name": "Organic Search", "type": "line", "smooth": True, "symbol": "none",
             "data": line("Organic Search"), "itemStyle": {"color": "#B8B6A8"}, "lineStyle": {"width": 1.5}},
            {"name": "Organic Social", "type": "line", "smooth": True, "symbol": "none",
             "data": line("Organic Social"), "itemStyle": {"color": "#93B4F5"}, "lineStyle": {"width": 1.5}},
            {"name": "AI Assistants (trục phải)", "type": "bar", "yAxisIndex": 1, "barWidth": "50%",
             "data": line("AI Assistants"), "itemStyle": {"color": GREEN, "borderRadius": [4, 4, 0, 0]}},
        ], legend={"bottom": 0, "icon": "roundRect"}, grid={"left": 56, "right": 56, "top": 32, "bottom": 48},
            yAxis=[{"type": "value", "name": "Organic", "splitLine": {"lineStyle": {"color": "#EEECE4"}}},
                   {"type": "value", "name": "AI", "splitLine": {"show": False}}])).classes(
            "w-full sr-card q-pa-sm").style("height: 320px")
        note = "AI dùng trục phải vì nhỏ hơn Organic khoảng 100 lần: so xu hướng, không so độ cao hai đường."
        if any(ax["partial"]):
            note += f" Cột nhạt: {PD.GRAIN_NAME[ax['grain']]} không trọn vẹn trong kỳ."
        ui.label(note).classes("text-xs muted")

        ui.label("So sánh kênh").classes("text-lg font-semibold q-mt-md")
        rows = [("AI Assistants", a)] + [(k, v) for k, v in s["data"]["channels"].items()]
        ui.table(columns=[
            {"name": "ch", "label": "Kênh", "field": "ch", "align": "left"},
            {"name": "s", "label": "Phiên", "field": "s", "align": "right"},
            {"name": "e", "label": "Có tương tác", "field": "e", "align": "right"},
            {"name": "er", "label": "Tỷ lệ tương tác", "field": "er", "align": "right"},
            {"name": "t", "label": "TG tương tác TB/phiên", "field": "t", "align": "right"},
            {"name": "k", "label": "Sự kiện chính", "field": "k", "align": "right"},
            {"name": "kr", "label": "Tỷ lệ phiên có sự kiện chính", "field": "kr", "align": "right"},
        ], rows=[{"ch": name, "s": F.n(v["sessions"]), "e": F.n(v["engagedSessions"]), "er": F.pct(v["engagementRate"]),
                  "t": F.mmss(v["avgEngagementTimePerSession"]), "k": F.n(v["keyEvents"]),
                  "kr": F.pct(v["sessionKeyEventRate"])} for name, v in rows],
            row_key="ch").classes("w-full").props("flat bordered dense")
        ke = d.get("key_events")
        if ke and ke.get("data", {}).get("events"):
            ui.label("Sự kiện chính từ phiên AI, theo từng sự kiện").classes("text-lg font-semibold q-mt-md")
            ui.table(columns=[
                {"name": "ev", "label": "Event", "field": "ev", "align": "left"},
                {"name": "k", "label": "Số lần", "field": "k", "align": "right"},
                {"name": "r", "label": "% phiên AI có event này", "field": "r", "align": "right"},
            ], rows=[{"ev": e["event"], "k": F.n(e["keyEvents"]), "r": F.pct(e["sessionKeyEventRate"])}
                     for e in sorted(ke["data"]["events"], key=lambda e: -e["keyEvents"])],
                row_key="ev").classes("w-full").props("flat bordered dense")
            if any(e["sessionKeyEventRate"] is None for e in ke["data"]["events"]):
                ui.label("N/A: Google Analytics không tính tỷ lệ cho sự kiện này; số lần vẫn đúng.").classes("text-xs muted")
        if cl:
            guest_extras()
        with ui.row().classes("gap-2"):
            ui.button("Xem nguồn AI", on_click=lambda: tabs.set_value(t_src)).props("outline no-caps")
            if not cl:
                ui.button("Xem trang đích", on_click=lambda: tabs.set_value(t_land)).props("outline no-caps")
        provenance(s)

    def guest_extras():
        """Khách: tóm tắt gọn thay cho tab Trang đích và AI trên Google."""
        ui.label("Trang được khách từ AI ghé nhiều nhất").classes("text-lg font-semibold q-mt-md")
        top = state["top"]
        if top is None or "top" in state["lazy_loading"]:
            T.skeleton(ui).classes("w-full").style("height: 160px")
        elif top.get("error") or top.get("status") == "ERROR":
            ui.label("Chưa tải được danh sách trang.").classes("text-sm muted")
        else:
            rows = sorted((r for r in top["data"].get("rows", []) if r["landingPage"] not in ("(not set)", "")),
                          key=lambda r: -(r["sessions"] or 0))[:5]
            if rows:
                ui.table(columns=[
                    {"name": "page", "label": "Trang", "field": "page", "align": "left"},
                    {"name": "s", "label": "Phiên AI", "field": "s", "align": "right"},
                ], rows=[{"page": r["landingPage"], "s": F.n(r["sessions"])} for r in rows],
                    row_key="page").classes("w-full").props("flat bordered dense")
            else:
                ui.label("Chưa có trang nào có khách từ AI trong kỳ này.").classes("text-sm muted")

    def land_tab(d):
        pages, organic, types, seg = d["pages"], d["organic"], d["types"], d["segments"]
        if pages["status"] == "ERROR":
            ui.label(pages["warnings"][0]["message"]).classes("text-negative")
            return
        warnings_box([pages, seg])
        ui.label("Theo loại trang").classes("text-lg font-semibold")
        seg_rows = seg["data"].get("segments", [])
        seg_table = ui.table(columns=[
            {"name": "seg", "label": "Loại trang", "field": "seg", "align": "left"},
            {"name": "p", "label": "Số trang", "field": "p", "align": "right"},
            {"name": "s", "label": "Phiên AI", "field": "s", "align": "right"},
            {"name": "chg", "label": "So với " + cmp_label(), "field": "chg", "align": "right"},
            {"name": "er", "label": "Tỷ lệ tương tác", "field": "er", "align": "right"},
            {"name": "k", "label": "Sự kiện chính", "field": "k", "align": "right"},
            {"name": "kr", "label": "Tỷ lệ phiên có sự kiện chính", "field": "kr", "align": "right"},
        ], rows=[{"seg": x["segment"], "p": x["pages"], "s": x["sessions"],
                  "chg": F.delta_pct(x["sessionsChange"], x["sessionsPrev"]), "er": F.pct(x["engagementRate"]),
                  "k": F.n(x["keyEvents"]), "kr": F.pct(x["sessionKeyEventRate"])} for x in seg_rows],
            row_key="seg").classes("w-full").props("flat bordered dense")
        T.bar_slot(seg_table, "s", max((x["sessions"] for x in seg_rows), default=1))
        ui.label("Lượt khách từ AI theo loại trang.").classes("text-xs muted")

        rows = pages["data"]["rows"]
        type_filter = ui.select(["Tất cả"] + sorted(set(types.values())), value="Tất cả", label="Loại trang").props(
            "dense outlined").classes("w-64 q-mt-md")
        search = ui.input(placeholder="Tìm trang đích").props("dense outlined clearable").classes("w-80")
        table = ui.table(columns=[
            {"name": "page", "label": "Trang đích", "field": "page", "align": "left", "sortable": True},
            {"name": "type", "label": "Loại", "field": "type", "align": "left", "sortable": True},
            {"name": "s", "label": "Phiên AI", "field": "s", "align": "right", "sortable": True},
            {"name": "chg", "label": "So với " + cmp_label(), "field": "chg", "align": "right"},
            {"name": "er", "label": "Tỷ lệ tương tác", "field": "er", "align": "right", "sortable": True,
             ":format": PCT_JS},
            {"name": "k", "label": "Sự kiện chính", "field": "k", "align": "right", "sortable": True},
            {"name": "kr", "label": "Tỷ lệ phiên có sự kiện chính", "field": "kr", "align": "right", "sortable": True,
             ":format": PCT_JS},
            {"name": "org", "label": "Phiên Organic Search (tham khảo)", "field": "org", "align": "right",
             "sortable": True, ":format": "val => val.toLocaleString('vi-VN')"},
        ], rows=[], row_key="page", pagination=25).classes("w-full cursor-pointer").props("flat bordered dense")
        table.add_slot("body-cell-page", """
            <q-td :props="props">
              <span :title="props.row.full">{{ props.value }}</span>
              <q-badge v-if="props.row.notset" color="orange-2" text-color="orange-10" label="không xác định"
                       class="q-ml-xs" />
            </q-td>""")

        def fill():
            t = type_filter.value
            table.rows = [{
                "page": r["landingPage"], "full": cfg.site_url.rstrip("/") + r["landingPage"]
                if r["landingPage"].startswith("/") else r["landingPage"],
                "type": types.get(r["landingPage"], ""), "s": r["sessions"], "chg": F.delta_pct(r["sessionsChange"], r["sessionsPrev"]),
                "er": round((r["engagementRate"] or 0) * 100, 2), "k": r["keyEvents"],
                "kr": round((r["sessionKeyEventRate"] or 0) * 100, 2), "org": organic.get(r["landingPage"], 0),
                "notset": r["notSet"]} for r in rows if t == "Tất cả" or types.get(r["landingPage"]) == t]

        fill()
        type_filter.on_value_change(lambda _: fill())
        search.bind_value(table, "filter")
        ui.label(f"{len(rows)} trang có khách từ AI. Bấm một dòng để xem chi tiết.").classes("text-xs muted")
        table.on("rowClick", lambda e: page_detail(e.args[1]["page"]))
        T.team_button(ui, "Tải CSV trang đích", icon="download", on_click=lambda: download_rows(
            "trang-dich", ["landing_page", "type", "ai_sessions", "ai_sessions_prev", "engagement_rate", "key_events",
                           "session_key_event_rate", "organic_search_sessions"],
            [[r["landingPage"], types.get(r["landingPage"], ""), r["sessions"], r["sessionsPrev"], r["engagementRate"],
              r["keyEvents"], r["sessionKeyEventRate"], organic.get(r["landingPage"], 0)] for r in rows])).props(
            "outline no-caps")
        provenance(pages)

    async def page_detail(path: str):
        if path in ("(not set)", ""):
            ui.notify("Trang đích không xác định: GA4 không ghi nhận trang đầu tiên của phiên.", type="warning")
            return
        start, end = state["start"], state["end"]
        f = Filters(source=state["source"], country=state["country"], landing_page=path)
        interval = "day"  # gộp tuần / tháng ở trang theo periods.axis (nhãn có năm, khúc chưa trọn)
        with ui.dialog() as dialog, ui.card().style("min-width: 720px"):
            ui.label(path).classes("text-base font-semibold")
            body = ui.column().classes("w-full")
            with body:
                T.skeleton(ui).classes("w-full").style("height: 240px")
        dialog.open()

        def work():
            ai = _make_analytics(cfg, lambda: db.connect(cfg.db_path))
            return ai.trend(start, end, f, interval=interval), ai.sources(start, end, f, compare=False)

        try:
            tr, src = await run.io_bound(work)
        except (Exception, SystemExit) as e:
            body.clear()
            with body:
                ui.label(f"Không tải được: {e}").classes("text-negative")
            return
        body.clear()
        with body:
            ax = PD.axis((start, end))
            daily, _ = trend_daily(tr)
            ui.echart(_cat_chart(ax, [{"name": "Phiên AI", "type": "bar",
                                       "data": PD.group(daily.get("AI Assistants", {}), ax["cur"]),
                                       "itemStyle": {"color": GREEN}}],
                                 grid={"left": 40, "right": 16, "top": 16, "bottom": 32},
                                 yAxis={"type": "value", "name": "Phiên AI"})).classes("w-full").style("height: 220px")
            ui.label("Theo nguồn: " + " · ".join(f"{F.SOURCE_NAMES.get(r['source'], r['source'])} {r['sessions']}"
                                                  for r in src["data"].get("sources", []))).classes("text-sm")
            ui.button("Lọc cả màn theo trang này", on_click=lambda: (dialog.close(),
                                                                     set_filter("landing", path))).props("flat no-caps")

    def geo_tab(d):
        cs, matrix, tr = d["countries"], d["matrix"], d["trend"]
        if cs["status"] == "ERROR":
            ui.label(cs["warnings"][0]["message"]).classes("text-negative")
            return
        warnings_box([cs])
        ui.label("Khách từ AI theo quốc gia. Bấm để lọc cả trang.").classes("text-xs muted")
        rows = cs["data"]["rows"]
        total = sum(r["sessions"] for r in rows) or 0
        table = ui.table(columns=[
            {"name": "c", "label": "Quốc gia", "field": "c", "align": "left"},
            {"name": "s", "label": "Phiên AI", "field": "s", "align": "right"},
            {"name": "share", "label": "% phiên AI", "field": "share", "align": "right"},
            {"name": "chg", "label": "So với " + cmp_label(), "field": "chg", "align": "right"},
            {"name": "er", "label": "Tỷ lệ tương tác", "field": "er", "align": "right"},
            {"name": "k", "label": "Sự kiện chính", "field": "k", "align": "right"},
            {"name": "kr", "label": "Tỷ lệ phiên có sự kiện chính", "field": "kr", "align": "right"},
        ], rows=[{"c": r["country"], "s": F.n(r["sessions"]), "share": F.pct(r["sessions"] / total if total else None, 1),
                  "chg": F.delta_pct(r["sessionsChange"], r["sessionsPrev"]), "er": F.pct(r["engagementRate"]), "k": F.n(r["keyEvents"]),
                  "kr": F.pct(r["sessionKeyEventRate"])} for r in rows],
            row_key="c", pagination=15).classes("w-full cursor-pointer").props("flat bordered dense")
        table.on("rowClick", lambda e: set_filter("country", e.args[1]["c"]))

        m = matrix["data"].get("matrix", {})
        subs = sorted({s for row in m.values() for s in row}, key=lambda s: -sum(row.get(s, 0) for row in m.values()))
        top = sorted(m, key=lambda c: -sum(m[c].values()))[:10]
        ui.label("Quốc gia × nguồn AI (top 10 quốc gia)").classes("text-lg font-semibold q-mt-md")
        ui.table(columns=[{"name": "c", "label": "Quốc gia", "field": "c", "align": "left"}] +
                 [{"name": s, "label": F.SOURCE_NAMES.get(s, s), "field": s, "align": "right"} for s in subs],
                 rows=[{"c": c, **{s: F.n(m[c].get(s, 0)) for s in subs}} for c in top],
                 row_key="c").classes("w-full").props("flat bordered dense")

        ax = PD.axis((state["start"], state["end"]))
        daily, names = trend_daily(tr)
        ui.label("Xu hướng top 5 quốc gia").classes("text-lg font-semibold q-mt-md")
        palette = [GREEN, BLUE, LIME, "#9333EA", "#DB2777", "#8C8A7E"]
        ui.echart(_cat_chart(ax, [{"name": s, "type": "line", "data": PD.group(daily[s], ax["cur"]),
                                   "itemStyle": {"color": palette[i % len(palette)]}} for i, s in enumerate(names)],
                             legend={"bottom": 0}, grid={"left": 48, "right": 16, "top": 24, "bottom": 48},
                             yAxis={"type": "value", "name": "Phiên AI"})).classes("w-full").style("height: 260px")
        T.team_button(ui, "Tải CSV quốc gia", icon="download", on_click=lambda: download_rows(
            "quoc-gia", ["country", "ai_sessions", "ai_sessions_prev", "engagement_rate", "key_events",
                         "session_key_event_rate"],
            [[r["country"], r["sessions"], r["sessionsPrev"], r["engagementRate"], r["keyEvents"],
              r["sessionKeyEventRate"]] for r in rows])).props("outline no-caps")
        provenance(cs)

    def download_rows(name: str, header: list[str], rows: list[list]):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([f"# AI Search & GEO - {name}", f"{state['start']}..{state['end']}",
                    f"mode={C.HYBRID} {C.VERSION}", f"property={cfg.ga4_property}",
                    f"source={state['source'] or 'all'}", f"country={state['country'] or 'all'}",
                    "rate = phân số 0–1"])
        w.writerow(header)
        w.writerows(rows)
        ui.download.content(("﻿" + buf.getvalue()).encode("utf-8"),
                            f"ai-{name}_{state['start']}_{state['end']}.csv")

    def sources_tab(d):
        src, tr = d["sources"], d["trend"]
        if src["status"] == "ERROR":
            state["error"] = src["warnings"][0]["message"] if src["warnings"] else "Lỗi GA4"
            error_state()
            return
        warnings_box([src])
        rows = src["data"]["sources"]
        total = src["data"]["totalSessions"] or 0
        top = sorted(rows, key=lambda r: -r["sessions"])
        parts = [(F.SOURCE_NAMES.get(r["source"], r["source"]), r["sessions"]) for r in top[:5]]
        if len(top) > 5:
            parts.append(("Nguồn khác", sum(r["sessions"] for r in top[5:])))
        with ui.element("div").classes("w-full").style(
                "display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); gap: 12px"):
            with ui.element("div").classes("sr-card q-pa-md"):
                ui.label("Tỷ lệ phiên theo nguồn AI").classes("sr-section-title")
                T.donut(ui, parts, ["#1E7C31", "#7C3AED", "#2563EB", "#B7791F", "#DB2777", "#8C8A7E"], "phiên AI", 200)
            best = max(rows, key=lambda r: r.get("sessionKeyEventRate") or 0) if rows else None
            with ui.element("div").classes("sr-bento").style("grid-template-columns: repeat(2, minmax(0, 1fr))"):
                for label, value, hint in [
                    ("Phiên AI", F.n(total), "trong kỳ đang chọn"),
                    ("Số nguồn AI", str(len(rows)), "có ít nhất 1 phiên"),
                    ("Nguồn lớn nhất", F.SOURCE_NAMES.get(top[0]["source"], top[0]["source"]) if top else "–",
                     F.pct(top[0]["sessions"] / total, 0) + " phiên AI" if top and total else ""),
                    ("Key events từ AI", F.n(sum(r["keyEvents"] or 0 for r in rows)),
                     f"tỷ lệ cao nhất: {F.SOURCE_NAMES.get(best['source'], best['source'])}"
                     if best and best.get("sessionKeyEventRate") else ""),
                ]:
                    with ui.element("div").classes("sr-bento-tile"):
                        with ui.row().classes("items-center gap-1 no-wrap"):
                            ui.element("span").classes("sr-dot").style(f"background:{T.TONES['purple'][1]}")
                            ui.label(label).classes("text-xs muted")
                        ui.label(value).classes("sr-metric-value num")
                        if hint:
                            ui.label(hint).classes("text-xs muted")
        ui.label("Bấm một nguồn để lọc cả màn theo nguồn đó.").classes("text-xs muted")
        table = ui.table(columns=[
            {"name": "name", "label": "Nguồn AI", "field": "name", "align": "left"},
            {"name": "s", "label": "Phiên", "field": "s", "align": "right"},
            {"name": "share", "label": "% phiên AI", "field": "share", "align": "right"},
            {"name": "chg", "label": "So với " + cmp_label(), "field": "chg", "align": "right"},
            {"name": "er", "label": "Tỷ lệ tương tác", "field": "er", "align": "right"},
            {"name": "t", "label": "TG tương tác TB/phiên", "field": "t", "align": "right"},
            {"name": "k", "label": "Sự kiện chính", "field": "k", "align": "right"},
            {"name": "kr", "label": "Tỷ lệ phiên có sự kiện chính", "field": "kr", "align": "right"},
            {"name": "m", "label": "Cách nhận diện", "field": "m", "align": "left"},
        ], rows=[{"code": r["source"], "name": F.SOURCE_NAMES.get(r["source"], r["source"]), "s": F.n(r["sessions"]),
                  "share": F.pct(r["sessions"] / total if total else None, 1), "chg": F.delta_pct(r.get("sessionsChange"), r.get("sessionsPrev")),
                  "er": F.pct(r.get("engagementRate")), "t": F.mmss(r.get("avgEngagementTimePerSession")),
                  "k": F.n(r["keyEvents"]), "kr": F.pct(r.get("sessionKeyEventRate")),
                  "m": " + ".join(F.METHOD_NAMES.get(m, m) for m in r["methods"] if m)} for r in rows],
            row_key="code").classes("w-full cursor-pointer").props("flat bordered dense")
        table.on("rowClick", lambda e: set_filter("source", e.args[1]["code"]) if e.args[1]["code"] != "OTHER_AI"
                 else ui.notify("Nguồn chưa nhận diện không lọc riêng được", type="warning"))
        T.team_button(ui, "Tải CSV bảng nguồn", icon="download", on_click=lambda: download_csv(src)).props("outline no-caps")

        ax = PD.axis((state["start"], state["end"]))
        daily, names = trend_daily(tr)
        series = [s for s in names if s not in ("AI Assistants", "Organic Search", "Organic Social")]
        palette = [GREEN, LIME, BLUE, "#9333EA", "#DB2777", "#8C8A7E"]
        ui.label("Phiên theo nguồn (top 5 + AI khác)").classes("text-lg font-semibold q-mt-md")
        ui.echart(_cat_chart(ax, [{"name": F.SOURCE_NAMES.get(s, s), "type": "line",
                                   "data": PD.group(daily[s], ax["cur"]),
                                   "itemStyle": {"color": palette[i % len(palette)]}} for i, s in enumerate(series)],
                             legend={"bottom": 0}, grid={"left": 48, "right": 16, "top": 24, "bottom": 48},
                             yAxis={"type": "value", "name": "Phiên"})).classes("w-full").style("height: 280px")
        if state["source"]:
            ui.label("Biểu đồ đang lọc theo nguồn đã chọn.").classes("text-xs muted")

        with ui.expansion("Chi tiết source / medium / kênh GA4 (để đối soát danh sách nhận diện)",
                          icon="manage_search").classes("w-full" + (" hidden" if cl else "")):
            ui.table(columns=[
                {"name": "src", "label": "sessionSource", "field": "src", "align": "left"},
                {"name": "med", "label": "sessionMedium", "field": "med", "align": "left"},
                {"name": "ch", "label": "Kênh GA4", "field": "ch", "align": "left"},
                {"name": "s", "label": "Phiên", "field": "s", "align": "right"},
                {"name": "sub", "label": "Nhận là", "field": "sub", "align": "left"},
                {"name": "m", "label": "Cách nhận diện", "field": "m", "align": "left"},
            ], rows=[{"id": i, "src": r["sessionSource"], "med": r["sessionMedium"], "ch": r["sessionDefaultChannelGroup"],
                      "s": F.n(r["sessions"]), "sub": F.SOURCE_NAMES.get(r["subsource"], r["subsource"]),
                      "m": F.METHOD_NAMES.get(r["method"], r["method"])} for i, r in enumerate(src["data"]["rawRows"])],
                row_key="id", pagination=20).classes("w-full").props("flat dense")
        provenance(src)

    def download_csv(src):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["# AI Search & GEO - Nguồn AI", f"{state['start']}..{state['end']}",
                    f"mode={src['classification']['mode']} {src['classification']['version']}",
                    f"property={src['sourceMeta']['propertyId']}", f"queriedAt={src['sourceMeta']['queriedAt']}",
                    f"country={state['country'] or 'all'}"])
        w.writerow(["source", "sessions", "sessions_prev", "sessions_change", "engaged_sessions", "engagement_rate",
                    "avg_engagement_time_s", "key_events", "session_key_event_rate", "classification_methods"])
        for r in src["data"]["sources"]:
            w.writerow([r["source"], r["sessions"], r.get("sessionsPrev"), r.get("sessionsChange"),
                        r.get("engagedSessions"), r.get("engagementRate"), r.get("avgEngagementTimePerSession"),
                        r["keyEvents"], r.get("sessionKeyEventRate"), "+".join(m for m in r["methods"] if m)])
        ui.download.content(("﻿" + buf.getvalue()).encode("utf-8"),
                            f"ai-nguon_{state['start']}_{state['end']}.csv")

    tabs.on_value_change(lambda e: (lazy_load(e.value), sync_url()))
    draw_chips()
    render()
    ui.timer(0.05, lambda: load(), once=True)
