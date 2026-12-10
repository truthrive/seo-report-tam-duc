"""Trang Local SEO (/local): hồ sơ Google Business Profile của dự án (một hoặc nhiều chi nhánh).

Tab Tổng quan (lượt xem, cuộc gọi, chỉ đường, click website, tin nhắn; xu hướng; từng chi nhánh) · Từ khóa (từ khóa
người dùng tìm rồi thấy hồ sơ, theo tháng) · Kiểm tra hồ sơ (thông tin còn thiếu / sai).
Khách hàng xem được; người sửa được mới gắn chi nhánh và bấm lấy số mới (API miễn phí).
"""
from datetime import date, timedelta

from . import points as PT
from . import access as A
from . import ai_format as F
from . import gbp as G
from . import ui_theme as T

TABS = (("overview", "Tổng quan"), ("reviews", "Đánh giá"), ("posts", "Bài đăng"), ("profile", "Tiêu chuẩn"))
STD_STATUS = {"pass": ("Đạt", "green", "check_circle"), "check": ("Kiểm tra tay", "blue", "fact_check"),
              "later": ("Chưa đo", "grey", "schedule"), "na": ("Không áp dụng", "grey", "remove_circle_outline")}  # chưa đạt: theo mức (Cần sửa / Nên sửa) ở LEVELS
STD_LEVEL = {"critical": "high", "should": "medium"}
STD_ICONS = {"gbp": "storefront", "reviews": "reviews", "pages": "web", "entity": "hub", "rank": "emoji_events",
             "ai": "smart_toy", "measure": "query_stats"}
OLD_TABS = {"branches": "overview", "keywords": "overview", "audit": "profile"}  # link cũ vẫn mở đúng chỗ
VIEW_COLORS = ["#2a78d6", "#8DB8EA", "#0E7C86", "#86C5C0"]  # Search ĐT / MT · Maps ĐT / MT
LOW_COLORS = ["#C2410C", "#E08B5B", "#D99A2B", "#A8805F", "#C9C6B8", "#E4E2D8"]
STAR_COLORS = {5: "#1E7C31", 4: "#7FB77E", 3: "#C9C6B8", 2: "#E08B5B", 1: "#C2410C"}  # xanh → xám (giữa) → đỏ
LEVELS = {"high": ("Cần sửa", "red", "error"), "medium": ("Nên sửa", "amber", "warning"),
          "info": ("Tham khảo", "blue", "info"), "ok": ("Ổn", "green", "check_circle")}


def _short(title: str) -> str:
    from .local_branches import short
    return short(title)


def _vn(d: date) -> str:
    return f"{d:%d/%m/%Y}"


def build_local_page(ui, cfg, connect, user, start: str = "") -> None:
    from nicegui import run

    from . import auth
    site = cfg.site_url
    ed = A.can_edit(user)
    cl = A.is_client(user)  # khách hàng: một màn kết quả Google Maps, không việc vận hành (trả lời, bài đăng, hồ sơ)
    right = T.page_header(ui, "storefront", "Local SEO",
                          "Hồ sơ Google Maps của các chi nhánh")
    right.classes("no-wrap").style("flex:none")  # hai nút không bị ép hẹp (chữ xuống dưới icon)
    start = OLD_TABS.get(start, start)
    state = {"tab": start if start in dict(TABS) else "overview", "loc": "all", "days": 28, "month": "", "q": ""}
    has_scope = not auth.missing_scopes(_scopes(cfg), (auth.BUSINESS_SCOPE,))

    async def fetch(btn) -> None:
        if not ed:
            return
        from contextlib import closing

        from . import db
        _pt = PT.take(ui, user, cfg, "local")
        if _pt is False:
            return
        btn.props("loading")

        def work():
            logs: list[str] = []
            with closing(db.connect(cfg.db_path)) as c:
                r = G.refresh(c, cfg, log=logs.append)
                from . import local_site as LSite  # trang chi nhánh trên website (đọc trang công khai, miễn phí)
                LSite.scan(c, site, G.linked(c), log=logs.append)
            return r, [m for m in logs if m.startswith("Không")]
        try:
            r, bad = await run.io_bound(work)
            ui.notify(f"Đã lấy số {r['locations']} hồ sơ" + (f" ({len(bad)} lỗi)" if bad else ""),
                      caption=" · ".join(bad)[:300] or None, type="warning" if bad else "positive",
                      position="bottom-right", classes="sr-toast", multi_line=True)
        except (Exception, SystemExit) as e:  # noqa: BLE001
            PT.give_back(_pt)
            ui.notify("Không lấy được số Google Business Profile", caption=G.explain(e), type="negative",
                      position="bottom-right", classes="sr-toast", timeout=0, close_button="Đóng")
        btn.props(remove="loading")
        body.refresh()

    async def link_dialog() -> None:
        """Chọn các hồ sơ (chi nhánh) thuộc dự án này trong danh sách hồ sơ tài khoản Google của tool quản lý.

        Danh sách này là hồ sơ của MỌI khách hàng mà tài khoản Google chung của tool quản lý, nên chỉ Owner / Admin
        được xem và gắn (Member chỉ lấy số của hồ sơ đã gắn)."""
        if not A.is_admin(user):
            return
        from . import form_kit as FK
        dlg, card = FK.dialog(ui, width=640)
        with card:
            FK.head(ui, "Gắn chi nhánh Google Business Profile", "storefront", "Chọn các hồ sơ thuộc website này",
                    dlg.close)
            box = FK.body(ui)
            with box:
                T.spinner(ui, "Đang đọc danh sách hồ sơ từ Google…")
            foot = FK.foot(ui)
        dlg.open()

        def load():
            return G.all_locations(G.Client(auth.get_credentials(cfg, need=(auth.BUSINESS_SCOPE,))))
        try:
            locs = await run.io_bound(load)
        except (Exception, SystemExit) as e:  # noqa: BLE001
            box.clear()
            with box:
                ui.label(f"Không đọc được danh sách hồ sơ. {G.explain(e)}").classes("text-sm").style(
                    f"color:{T.RED}")
            with foot:
                ui.button("Đóng", on_click=dlg.close).props(FK.SECONDARY)
            return
        with connect() as c:
            current = {x["name"] for x in G.linked(c)}
        from .projects import domain
        want = domain(site)
        box.clear()

        def same(x) -> bool:
            return bool(x["website"]) and (domain(x["website"]) == want or domain(x["website"]).endswith("." + want))
        with box:
            if not locs:
                ui.label("Chưa có hồ sơ nào. Thêm email của tool làm người quản lý hồ sơ trên Google Business "
                         "Profile.").classes("text-sm muted")
            # hồ sơ cùng website lên trước; mô tả: cùng website · địa chỉ · tài khoản
            locs = sorted(locs, key=lambda x: (not same(x), x["title"]))
            pick = FK.options(ui, [(x["name"], "link" if same(x) else "storefront", x["title"],
                                    " · ".join(p for p in ("Cùng website" if same(x) else x["website"], x["address"],
                                                           x["account_name"]) if p)) for x in locs],
                              [x["name"] for x in locs if x["name"] in current or (not current and same(x))],
                              lambda v: None, multi=True, label="Hồ sơ")

        def save():
            if not A.is_admin(user):  # chặn cả sự kiện giả từ trình duyệt
                return
            chosen = [x for x in locs if x["name"] in pick()]
            with connect() as c:
                G.link(c, chosen, str(user))
            dlg.close()
            ui.notify(f"Đã gắn {len(chosen)} chi nhánh. Bấm “Lấy số mới” để lấy số lần đầu.", type="positive",
                      position="bottom-right", classes="sr-toast")
            body.refresh()
        with foot:
            ui.button("Hủy", on_click=dlg.close).props(FK.SECONDARY)
            ui.button("Lưu", on_click=save).props(FK.PRIMARY)

    if ed:
        with right, ui.row().classes("items-center no-wrap gap-2"):
            if A.is_admin(user):
                ui.button("Chi nhánh", icon="storefront", on_click=link_dialog).props(
                    "outline no-caps color=grey-9").tooltip("Gắn / bỏ các hồ sơ Google Business Profile của dự án")
            ui.button("Giờ lễ", icon="event_busy", on_click=lambda: hours_dialog()).props(
                "outline no-caps color=grey-9").tooltip("Đặt giờ lễ / Tết (đóng cửa hoặc giờ khác) cho nhiều chi nhánh "
                                                        "một lần")
            b = ui.button("Lấy số mới", icon="refresh").props("unelevated no-caps color=primary")
            b.on_click(lambda _, b=b: fetch(b))
            b.tooltip("Lấy số mới từ Google (miễn phí)")

    @ui.refreshable
    def body():
        with connect() as c:
            locs = G.linked(c)
            last = G.complete_day(c)
        if not has_scope:
            T.empty_state(ui, "lock", "Tool chưa có quyền Google Business Profile",
                          "Owner kết nối lại Google và cấp quyền Google Business Profile ở Cài đặt tích hợp." if ed else "Số Local SEO sẽ có sau khi tool được cấp quyền.")
            return
        if not locs:
            T.empty_state(ui, "storefront", "Chưa gắn hồ sơ Google Business Profile",
                          "Bấm “Chi nhánh” để chọn hồ sơ của website này." if ed
                          else "Số Local SEO sẽ có sau khi gắn hồ sơ.")
            return
        names_all = [x["name"] for x in locs]
        names = names_all if state["loc"] == "all" else [state["loc"]]
        from . import gbp_reviews as GR
        with connect() as c:
            revs = GR.rows(c, names)
        from . import local_standard as LS
        with connect() as c:
            sc = LS.scorecard(c, site, locs)
        todos = LS.todo_items(sc, names)
        n_todo = sum(1 for t_ in todos if t_["level"] == "high")
        if cl:
            if len(locs) > 1:
                with ui.row().classes("items-center gap-2 q-mb-sm"):
                    sel = ui.select({"all": f"Tất cả {len(locs)} chi nhánh",
                                     **{x["name"]: _short(x["title"]) for x in locs}},
                                    value=state["loc"], on_change=lambda e: (state.update(loc=e.value),
                                                                             body.refresh())).props(
                        "dense outlined options-dense").classes("sr-lc-sel")
                    sel.props['aria-label'] = "Chi nhánh"
            overview(locs, names, last, revs)
            return
        with ui.element("div").classes("w-full sr-lc-bar"):
            with ui.tabs(value=state["tab"], on_change=lambda e: pick(e.value)).props(
                    "align=left no-caps dense").classes("sr-tabs sr-bl-tabs sr-lc-tabs"):
                for k, label in TABS:
                    with ui.tab(k, label):
                        if k == "overview" and n_todo:
                            T.count_badge(ui, n_todo, f"{n_todo} việc cần sửa").classes("sr-tab-badge")
            with ui.row().classes("items-center gap-2 no-wrap sr-lc-tools"):
                if len(locs) > 1:
                    sel = ui.select({"all": f"Tất cả {len(locs)} chi nhánh",
                                     **{x["name"]: _short(x["title"]) for x in locs}},
                                    value=state["loc"], on_change=lambda e: (state.update(loc=e.value),
                                                                             body.refresh())).props(
                        "dense outlined options-dense").classes("sr-lc-sel")
                    sel.props['aria-label'] = "Chi nhánh"
                from .web_export import export_menu
                export_menu(ui, cfg, connect, f"local-seo_{date.today():%Y-%m-%d}",
                            lambda: make_xlsx(locs, names, last), label="Xuất Local SEO (Excel / Google Sheets)",
                            user=user, icon_only=True, category="local")
        with ui.tab_panels(value=state["tab"]).classes("w-full").props("animated=false") as panels:
            state["panels"] = panels
            with ui.tab_panel("overview").classes("q-px-none"):
                todo_tab(todos)
                overview(locs, names, last)
            with ui.tab_panel("reviews").classes("q-px-none"):
                reviews_tab(locs, revs)
            with ui.tab_panel("posts").classes("q-px-none"):
                posts_tab(locs)
            with ui.tab_panel("profile").classes("q-px-none"):
                standard_tab(locs, names, sc)

    # ---------------------------------------------------------------- bài đăng Google Business Profile
    def public_base() -> str:
        """Địa chỉ tool đang được mở (để Google tải ảnh bài đăng qua link công khai)."""
        try:
            from nicegui import context
            req = context.client.request
            proto = req.headers.get("x-forwarded-proto") or req.url.scheme
            host = req.headers.get("x-forwarded-host") or req.headers.get("host") or req.url.netloc
            return f"{proto}://{host}"
        except Exception:  # noqa: BLE001
            return ""
    base_url = public_base()
    local_host = not base_url or any(x in base_url for x in ("localhost", "127.0.0.1", "[::1]", "0.0.0.0"))

    def _when(iso: str | None) -> str:
        from datetime import datetime
        if not iso:
            return ""
        try:
            return f"{datetime.fromisoformat(iso).astimezone():%H:%M %d/%m/%Y}"
        except ValueError:
            return iso

    @ui.refreshable
    def posts_tab(locs) -> None:
        """Bài đăng GBP: soạn (ảnh, nút kêu gọi), đăng ngay hoặc đặt lịch; tool tự đăng đúng giờ."""
        from . import gbp_posts as GP
        with connect() as c:
            posts = GP.all_posts(c)
        titles = {x["name"]: x["title"] for x in locs}
        with ui.row().classes("w-full items-center gap-2 q-mb-sm") as toolbar:
            ui.space()
            if ed:
                ui.button("Đọc từ Google", icon="sync", on_click=lambda: sync_posts(locs)).props(
                    "outline no-caps dense color=grey-9").tooltip(
                    "Cập nhật trạng thái bài và lấy bài đăng thẳng trên Google")
                ui.button("Viết bài mới", icon="edit_square", on_click=lambda: post_dialog(locs)).props(
                    "unelevated no-caps color=primary")
        if not posts:
            T.empty_state(ui, "campaign", "Chưa có bài đăng",
                          "Bấm “Viết bài mới” để soạn." if ed else "Bài đăng của các chi nhánh sẽ hiện ở đây.")
            return
        if state["loc"] != "all":
            posts = [p for p in posts if state["loc"] in (p["locations"] or [])]

        def cat(p) -> str:
            if p["status"] in ("scheduled", "draft"):
                return p["status"]
            if p["status"] in ("partial", "failed") or any(r.get("state") == "REJECTED"
                                                            for r in (p["results"] or {}).values()):
                return "error"
            return "posted"
        cats = {"all": "Tất cả", "scheduled": "Đã lên lịch", "draft": "Nháp", "posted": "Đã đăng", "error": "Lỗi"}
        cnt = {k: (len(posts) if k == "all" else sum(1 for p in posts if cat(p) == k)) for k in cats}
        flt = state.setdefault("post_f", "all")
        if not cnt.get(flt):
            flt = state["post_f"] = "all"
        lim = state.setdefault("post_lim", {})
        with toolbar:
            tg = ui.toggle({k: f"{v} · {cnt[k]}" for k, v in cats.items() if k == "all" or cnt[k]}, value=flt,
                           on_change=lambda e: (state.update(post_f=e.value), posts_tab.refresh(locs))).props(
                "unelevated no-caps dense toggle-color=white toggle-text-color=dark text-color=grey-8").classes(
                "sr-seg")
            tg.props["aria-label"] = "Lọc bài đăng"
            tg.move(toolbar, 0)
        its = [p for p in posts if flt == "all" or cat(p) == flt]
        its.sort(key=lambda p: (0, p["scheduled_at"] or "") if p["status"] == "scheduled" else (1, ""))
        limit = lim.get(flt, 15)  # bài đọc về từ Google có thể hàng trăm: hiện dần
        if not its:
            ui.label("Không có bài nào").classes("text-sm muted q-py-md")
        with ui.element("div").classes("sr-gp-list"):
            for p in its[:limit]:
                post_row(p, titles, locs)
        if len(its) > limit:
            ui.button(f"Xem thêm ({len(its) - limit} bài nữa)", icon="expand_more",
                      on_click=lambda _, f_=flt, l_=limit: (lim.update({f_: l_ + 30}), posts_tab.refresh(locs))).props(
                "flat no-caps dense color=grey-9").classes("q-mt-xs")

    def post_row(p: dict, titles: dict, locs) -> None:
        from . import gbp_posts as GP
        st, tone = GP.STATUS.get(p["status"], ("", "grey"))
        with ui.element("div").classes("sr-gp-row"):
            if p["image"]:
                ui.image(f"/gbp-media/{p['image']}").classes("sr-gp-thumb")
            elif p.get("source") == "google" and p["image_url"]:
                ui.image(p["image_url"]).classes("sr-gp-thumb")
            else:
                with ui.element("div").classes("sr-gp-thumb empty"):
                    ui.icon("image", size="22px").props('aria-hidden="true"')
            with ui.column().classes("gap-1 col").style("min-width:0"):
                with ui.row().classes("items-center gap-2"):
                    # một nhãn màu (trạng thái, bị từ chối thì đỏ); loại bài, nguồn, ngày là chữ phụ
                    rej = [n for n, r in (p["results"] or {}).items() if r.get("state") == "REJECTED"]
                    if rej:
                        T.pill(ui, "Bị từ chối" + (f" · {len(rej)}" if len(p["locations"]) > 1 else ""), "red")
                    else:
                        T.pill(ui, st, tone)
                    when = (f"đăng lúc {_when(p['scheduled_at'])}" if p["status"] == "scheduled" else
                            f"{'đăng trên Google' if p.get('source') == 'google' else 'đã đăng'} "
                            f"{_when(p['posted_at'])}" if p["posted_at"] else f"tạo {_when(p['created_at'])}")
                    ui.label(f"{GP.KINDS.get(p['kind'], p['kind'])} · {when}").classes("text-xs muted")
                if p["title"]:
                    ui.label(p["title"]).classes("text-sm font-semibold")
                ui.label(p["summary"] or "(chưa có nội dung)").classes("text-sm sr-gp-sum")
                names_ = [titles.get(n, n.rsplit("/", 1)[-1]) for n in p["locations"]]
                ui.label(("Chi nhánh: " + ", ".join(names_)) if len(names_) <= 2 else
                         f"{len(names_)} chi nhánh").classes("text-xs muted").tooltip(", ".join(names_))
                for n, r in (p["results"] or {}).items():
                    if r.get("error"):
                        ui.label(f"{titles.get(n, n)}: {r['error']}").classes("text-xs text-negative")
                    elif r.get("state") == "REJECTED":
                        ui.label(f"{titles.get(n, n)}: Google từ chối bài (xem chính sách nội dung)").classes(
                            "text-xs text-negative")
            with ui.column().classes("gap-1 items-end"):
                links_ = [(titles.get(n, n), r["url"]) for n, r in (p["results"] or {}).items() if r.get("url")]
                if len(links_) == 1:
                    ui.button("Xem trên Google", icon="open_in_new", on_click=lambda _, u=links_[0][1]: ui.navigate.to(
                        u, new_tab=True)).props("flat no-caps dense color=primary")
                elif links_:
                    with ui.button("Xem trên Google", icon="open_in_new").props("flat no-caps dense color=primary"):
                        with ui.menu():
                            for t_, u in links_:
                                ui.menu_item(t_, on_click=lambda _, u=u: ui.navigate.to(u, new_tab=True))
                if ed and p["status"] in ("draft", "scheduled"):
                    ui.button("Sửa", icon="edit", on_click=lambda _, p=p: post_dialog(locs, p)).props(
                        "flat no-caps dense color=grey-9")
                if ed and p["status"] in ("partial", "failed"):
                    ui.button("Đăng lại phần lỗi", icon="refresh", on_click=lambda _, p=p: confirm_publish(
                        locs, p["id"])).props("flat no-caps dense color=primary")
                if ed and p["status"] != "posting" and p.get("source") != "google":
                    ui.button(icon="delete_outline", on_click=lambda _, p=p: delete_post(p)).props(
                        'flat round dense color=grey-7 aria-label="Xóa bài khỏi tool"').tooltip(
                        "Xóa khỏi tool" + (" (bài đã đăng vẫn còn trên Google)" if p["posted_at"] else ""))

    def delete_post(p: dict) -> None:
        from . import gbp_posts as GP
        from . import form_kit as FK

        def go(d, _b):
            with connect() as c:
                GP.delete(c, p["id"])
            d.close()
            posts_tab.refresh(G_locs())
        FK.confirm(ui, "Xóa bài khỏi tool?",
                   "Bài đã đăng vẫn còn trên Google; xóa trên Google ở trang quản lý hồ sơ." if p["posted_at"] else
                   "Bài chưa đăng sẽ không được đăng nữa.", "Xóa", go, icon="delete_outline", ok_icon="delete",
                   danger=True)

    def G_locs():
        with connect() as c:
            return G.linked(c)

    async def sync_posts(locs) -> None:
        from . import gbp_posts as GP
        from nicegui import run as run_

        def work():
            creds = auth.get_credentials(cfg, need=(auth.BUSINESS_SCOPE,))
            with connect() as c:
                return GP.import_from_google(c, locs, GP.Client(creds))
        try:
            r = await run_.io_bound(work)
            ui.notify(f"Đã đọc từ Google: {r['new']} bài mới, {r['updated']} bài đổi trạng thái"
                      if r["new"] or r["updated"] else "Không có bài mới hay thay đổi", type="positive",
                      position="bottom-right")
        except Exception as e:  # noqa: BLE001
            ui.notify(f"Chưa đọc được: {G.explain(e)}", type="negative", position="bottom-right", multi_line=True,
                      timeout=0, close_button="Đóng")
        posts_tab.refresh(locs)

    def confirm_publish(locs, pid: int) -> None:
        from . import gbp_posts as GP
        with connect() as c:
            p = GP.get(c, pid)
        if not p:
            return
        titles = {x["name"]: x["title"] for x in locs}
        from . import form_kit as FK

        async def go(d, b_go):
            b_go.props("loading")
            await publish_now(locs, pid)
            d.close()
        FK.confirm(ui, "Đăng bài lên Google ngay?",
                   "Bài hiện công khai trên Google Maps / Search của: "
                   + ", ".join(_short(titles.get(n, n)) for n in p["locations"]) + ".", "Đăng ngay", go,
                   icon="send", ok_icon="send", note="Google không cho sửa bài qua tool sau khi đăng.")

    async def publish_now(locs, pid: int) -> None:
        from . import gbp_posts as GP
        from nicegui import run as run_

        def work():
            creds = auth.get_credentials(cfg, need=(auth.BUSINESS_SCOPE,))
            with connect() as c:
                return GP.publish(c, pid, G.linked(c), GP.Client(creds), G.explain)
        try:
            r = await run_.io_bound(work)
            ui.notify(f"Đã đăng lên {r['ok']}/{r['total']} chi nhánh", type="positive" if r["ok"] == r["total"]
                      else "warning", position="bottom-right", multi_line=True,
                      caption=" · ".join(v["error"] for v in r["results"].values() if v.get("error"))[:300] or None)
        except Exception as e:  # noqa: BLE001
            ui.notify(f"Chưa đăng được: {G.explain(e) if not isinstance(e, ValueError) else e}", type="negative",
                      position="bottom-right", multi_line=True, timeout=0, close_button="Đóng")
        posts_tab.refresh(locs)

    def post_dialog(locs, cur: dict | None = None) -> None:
        """Soạn / sửa bài: bên trái các ô (chi nhánh, loại, nội dung, nút kêu gọi, ảnh), bên phải xem trước
        và đăng ngay / đặt lịch."""
        from datetime import datetime, timedelta, timezone

        from . import gbp_posts as GP
        cur = cur or {}
        f = {"locations": cur.get("locations") or [x["name"] for x in locs], "kind": cur.get("kind") or "STANDARD",
             "summary": cur.get("summary") or "", "cta": cur.get("cta") or "", "cta_url": cur.get("cta_url") or site,
             "title": cur.get("title") or "", "start": cur.get("start") or "", "end": cur.get("end") or "",
             "coupon": cur.get("coupon") or "", "terms": cur.get("terms") or "",
             "redeem_url": cur.get("redeem_url") or "", "image": cur.get("image") or "",
             "image_url": cur.get("image_url") or ""}
        when0 = (datetime.fromisoformat(cur["scheduled_at"]).astimezone() if cur.get("scheduled_at") else
                 (datetime.now().astimezone() + timedelta(days=1)).replace(hour=9, minute=0))
        from . import form_kit as FK
        d, card = FK.dialog(ui, width=1040)
        with card:
            FK.head(ui, "Sửa bài đăng" if cur.get("id") else "Bài đăng mới", "post_add",
                    "Đăng cùng lúc lên các chi nhánh trên Google Maps", d.close)
            with ui.element("div").classes("sr-gp-body"):
                # ---- cột trái: soạn
                with ui.element("section").classes("sr-gp-col"):
                    if len(locs) > 1:
                        with FK.field(ui, "Đăng lên chi nhánh"):
                            ui.select({x["name"]: _short(x["title"]) for x in locs}, value=f["locations"],
                                      multiple=True, on_change=lambda e: f.update(locations=e.value or [])
                                      ).props("outlined dense options-dense use-chips max-values=20").classes(
                                "w-full sr-gp-locs")
                    else:
                        ui.label(f"Chi nhánh: {locs[0]['title']}").classes("text-sm")
                    with FK.field(ui, "Loại bài"):
                        FK.options(ui, [("STANDARD", "campaign", GP.KINDS["STANDARD"], "Tin mới, mẫu mới"),
                                        ("OFFER", "sell", GP.KINDS["OFFER"], "Giảm giá có hạn"),
                                        ("EVENT", "event", GP.KINDS["EVENT"], "Có ngày bắt đầu, kết thúc")],
                                   f["kind"], lambda v: (f.update(kind=v), extra.refresh(), cta_box.refresh(),
                                                         preview.refresh()), cols=3, label="Loại bài")

                    @ui.refreshable
                    def extra() -> None:
                        if f["kind"] not in ("EVENT", "OFFER"):
                            return
                        lab = "ưu đãi" if f["kind"] == "OFFER" else "sự kiện"
                        with FK.field(ui, f"Tiêu đề {lab}"):
                            ui.input(value=f["title"], on_change=lambda e: (
                                f.update(title=e.value), preview.refresh())).props("outlined dense").classes("w-full")
                        with ui.element("div").classes("sr-fm-row"):
                            with FK.field(ui, "Bắt đầu"):
                                ui.input(value=f["start"], on_change=lambda e: f.update(start=e.value)).props(
                                    "outlined dense type=date").classes("w-full")
                            with FK.field(ui, "Kết thúc"):
                                ui.input(value=f["end"], on_change=lambda e: f.update(end=e.value)).props(
                                    "outlined dense type=date").classes("w-full")
                        if f["kind"] == "OFFER":
                            with ui.element("div").classes("sr-fm-row"):
                                with FK.field(ui, "Mã giảm giá", "Không bắt buộc"):
                                    ui.input(value=f["coupon"], on_change=lambda e: f.update(coupon=e.value)).props(
                                        "outlined dense").classes("w-full")
                                with FK.field(ui, "Link đổi ưu đãi", "Không bắt buộc"):
                                    ui.input(value=f["redeem_url"], placeholder="https://",
                                             on_change=lambda e: f.update(redeem_url=e.value)).props(
                                        "outlined dense").classes("w-full")
                            with FK.field(ui, "Điều khoản", "Không bắt buộc"):
                                ui.input(value=f["terms"], on_change=lambda e: f.update(terms=e.value)).props(
                                    "outlined dense").classes("w-full")
                    extra()

                    with FK.field(ui, "Nội dung bài", "Không ghi SĐT / link (Google hay từ chối)"):
                        text = ui.textarea(value=f["summary"]).props(
                            f"outlined autogrow counter maxlength={GP.MAX_CHARS}").classes("w-full")
                    text.on_value_change(lambda e: (f.update(summary=e.value or ""), preview.refresh()))

                    @ui.refreshable
                    def cta_box() -> None:
                        if f["kind"] == "OFFER":
                            return
                        with ui.element("div").classes("sr-fm-row"):
                            with FK.field(ui, "Nút kêu gọi"):
                                ui.select(GP.CTAS, value=f["cta"], on_change=lambda e: (
                                    f.update(cta=e.value or ""), cta_box.refresh(), preview.refresh())).props(
                                    "outlined dense options-dense").classes("w-full")
                            if f["cta"] and f["cta"] != "CALL":
                                with FK.field(ui, "Link của nút"):
                                    ui.input(value=f["cta_url"], on_change=lambda e: f.update(
                                        cta_url=e.value)).props("outlined dense").classes("w-full")
                    cta_box()

                    # ảnh
                    @ui.refreshable
                    def image_box() -> None:
                        if f["image"]:
                            with ui.row().classes("items-center gap-2"):
                                ui.image(f"/gbp-media/{f['image']}").classes("sr-gp-thumb")
                                ui.button("Bỏ ảnh", icon="close", on_click=lambda: (
                                    f.update(image="", image_url=""), image_box.refresh(), preview.refresh())).props(
                                    "flat no-caps dense color=grey-8")
                            return

                        async def got(e):
                            try:
                                data = e.content.read() if hasattr(e, "content") else await e.file.read()
                                ctype = getattr(e, "type", "") or getattr(getattr(e, "file", None), "content_type", "")
                                name = GP.save_image(None, data, ctype)
                            except ValueError as ex:
                                ui.notify(str(ex), type="warning", position="bottom-right")
                                return
                            f.update(image=name, image_url=f"{base_url}/gbp-media/{name}" if base_url else "")
                            image_box.refresh()
                            preview.refresh()
                        ui.upload(label="Chọn ảnh (JPG / PNG, tối đa 5 MB)", auto_upload=True, max_files=1,
                                  on_upload=got).props('accept="image/jpeg,image/png" flat bordered color=grey-2 text-color=grey-9').classes(
                            "w-full")
                        if local_host:
                            ui.label("Đang mở tool bằng localhost: Google không tải được ảnh. Mở tool bằng tên miền "
                                     "public (vd report…) rồi chèn ảnh.").classes("text-xs text-negative")
                    image_box()

                # ---- cột phải: xem trước + đăng
                with ui.element("section").classes("sr-gp-col side"):
                    FK.section(ui, "Xem trước")

                    @ui.refreshable
                    def preview() -> None:
                        with ui.element("div").classes("sr-gp-prev"):
                            ui.label(locs[0]["title"] if locs else "").classes("text-xs muted")
                            if f["image"]:
                                ui.image(f"/gbp-media/{f['image']}").classes("sr-gp-prev-img")
                            if f["kind"] in ("EVENT", "OFFER") and f["title"]:
                                ui.label(f["title"]).classes("text-base font-semibold")
                            ui.label(f["summary"] or "Nội dung bài sẽ hiện ở đây…").classes("text-sm").style(
                                "white-space:pre-wrap" + ("" if f["summary"] else ";color:#8C8A7E"))
                            lab = ("Nhận ưu đãi" if f["kind"] == "OFFER" else GP.CTAS.get(f["cta"]) if f["cta"]
                                   else "")
                            if lab:
                                ui.label(lab).classes("sr-gp-cta")
                    preview()

                    FK.section(ui, "Hẹn giờ đăng")
                    with ui.element("div").classes("sr-fm-row"):
                        with FK.field(ui, "Ngày"):
                            dd = ui.input(value=f"{when0:%Y-%m-%d}").props("outlined dense type=date").classes(
                                "w-full")
                        with FK.field(ui, "Giờ"):
                            tt = ui.input(value=f"{when0:%H:%M}").props("outlined dense type=time").classes(
                                "w-full")
                    ui.label("Máy tắt đúng giờ đó thì đăng bù khi bật lại").classes("sr-fm-hint")

                    def collect() -> dict:
                        return {**f, "summary": text.value or ""}

                    def save_as(status: str) -> int | None:
                        data = collect()
                        if status == "scheduled":
                            try:
                                at = datetime.fromisoformat(f"{dd.value}T{tt.value}").astimezone()
                            except ValueError:
                                ui.notify("Chọn ngày giờ đăng", type="warning")
                                return None
                            if at < datetime.now().astimezone():
                                ui.notify("Giờ đăng đã qua: chọn giờ sau bây giờ hoặc bấm Đăng ngay",
                                          type="warning")
                                return None
                            data["scheduled_at"] = at.astimezone(timezone.utc).isoformat(timespec="seconds")
                        try:
                            with connect() as c:
                                return GP.save(c, data, str(user), cur.get("id"), status)
                        except ValueError as e:
                            ui.notify(str(e), type="warning", position="bottom-right")
                            return None

                    def do_draft():
                        if save_as("draft"):
                            ui.notify("Đã lưu nháp", type="positive", position="bottom-right")
                            d.close()
                            posts_tab.refresh(locs)

                    def do_schedule():
                        if save_as("scheduled"):
                            ui.notify(f"Đã đặt lịch đăng {dd.value} {tt.value}", type="positive",
                                      position="bottom-right")
                            d.close()
                            posts_tab.refresh(locs)

                    def do_now():
                        try:
                            GP.validate(collect())
                        except ValueError as e:
                            ui.notify(str(e), type="warning", position="bottom-right")
                            return
                        pid = save_as("draft")
                        if pid:
                            d.close()
                            confirm_publish(locs, pid)
            with FK.foot(ui):
                ui.button("Lưu nháp", icon="save", on_click=do_draft).props("flat no-caps color=grey-9")
                ui.space()
                ui.button("Đăng ngay", icon="send", on_click=do_now).props(FK.SECONDARY)
                ui.button("Đặt lịch đăng", icon="event", on_click=do_schedule).props(FK.PRIMARY)
        d.open()

    def reviews_tab(locs, revs) -> None:
        """Đánh giá Google Maps: điểm, phân bố sao, theo tháng; danh sách (lọc chưa trả lời); trả lời bằng mẫu / tự gõ."""
        from . import gbp_reviews as GR
        from . import table_kit as TK
        if not revs:
            T.empty_state(ui, "reviews", "Chưa có đánh giá nào",
                          "Đánh giá được lấy cùng lượt “Lấy số mới” (miễn phí)." if ed else "Chưa có đánh giá nào.")
            return
        stt = GR.stats(revs)
        titles = {x["name"]: x["title"] for x in locs}
        speed = GR.reply_speed(revs)
        allsp = speed.get("_all") or {}
        low_all = sum(stt["stars"].get(x, 0) for x in (1, 2, 3))
        rated = sum(stt["stars"].values())
        # việc cần làm: số chưa trả lời + nút trả lời ngay trên đầu tab
        todo_tone = "red" if stt["low_unanswered"] else "amber" if stt["unanswered"] else None
        with ui.element("div").classes("sr-card w-full sr-rv-todo" + (f" st-{todo_tone}" if todo_tone else "")):
            with ui.element("div").classes("sr-icon-bubble").style(
                    f"background:{T.TONES['red' if stt['low_unanswered'] else 'green'][0]}"):
                ui.icon("mark_chat_unread" if stt["unanswered"] else "task_alt", size="20px").style(
                    f"color:{T.TONES['red' if stt['low_unanswered'] else 'green'][1]}")
            with ui.column().classes("gap-0 col").style("min-width:0"):
                if stt["unanswered"]:
                    ui.label(f"{F.n(stt['unanswered'])} đánh giá chưa trả lời").classes("text-base font-semibold")
                    if stt["low_unanswered"]:
                        ui.label(f"{stt['low_unanswered']} đánh giá 1–3 sao, nên trả lời trước").classes(
                            "text-sm").style("color:#C2410C")
                else:
                    ui.label("Đã trả lời hết đánh giá").classes("text-base font-semibold")
            if ed:
                with ui.row().classes("items-center gap-2 sr-rv-acts"):
                    ui.button("Mẫu & giọng trả lời", icon="tune", on_click=lambda: voice_dialog()).props(
                        "outline no-caps color=grey-9")
                    if stt["unanswered"]:
                        ui.button("Trả lời hàng loạt", icon="quickreply",
                                  on_click=lambda: bulk_dialog(locs, revs)).props("unelevated no-caps color=primary")
        with T.kpi_row(ui).classes("sr-lc-kpis"):
            T.kpi(ui, "star", "Điểm trung bình", f"{stt['avg']:.1f}".replace(".", ",") if stt["avg"] else "–",
                  tone="lime", info=("Tính trên các đánh giá đã lấy về (Google Maps có thể làm tròn khác).",))
            T.kpi(ui, "reviews", "Đánh giá", F.n(stt["total"]), tone="blue")
            T.kpi(ui, "sentiment_dissatisfied", "Tỉ lệ 1–3 sao",
                  f"{low_all / rated * 100:.1f}%".replace(".", ",") if rated else "–",
                  tone="red", hint=f"{F.n(low_all)} đánh giá",
                  status="red" if rated and low_all / rated > 0.05 else None)
            med = allsp.get("median_days")
            T.kpi(ui, "schedule", "Trả lời sau",
                  ("trong ngày" if med is not None and med < 1 else f"{med:.0f} ngày".replace(".", ",")) if med is not None
                  else "–", tone="amber", status="amber" if med and med > 3 else None,
                  hint=(f"{allsp['rate'] * 100:.0f}% đã trả lời · 90 ngày" if allsp.get("rate") is not None
                        else ""),
                  info=("Số ngày trung vị từ lúc khách viết tới lúc được trả lời, tính trên đánh giá 90 ngày qua. Nên "
                        "trả lời trong 1–2 ngày, nhất là đánh giá thấp.",))
        with ui.element("div").classes("sr-bl-two w-full"):
            with T.section(ui, "Phân bố sao", "star_half",
                           f"1–3 sao: {F.n(low_all)} ({low_all / rated * 100:.1f}%)".replace(".", ",") if rated
                           else ""):
                T.donut(ui, [(f"{x} sao", stt["stars"].get(x, 0)) for x in (5, 4, 3, 2, 1)],
                        [STAR_COLORS[x] for x in (5, 4, 3, 2, 1)], "đánh giá", height=220)
            months = [m["month"] for m in stt["months"][-12:]]
            if len(months) >= 2:
                per = {m: [0, 0] for m in months}
                for r in revs:
                    m = (r["created"] or "")[:7]
                    if m in per and r["rating"]:
                        per[m][0] += 1
                        per[m][1] += 1 if r["rating"] <= 3 else 0
                today_ = date.today()
                cur_m = today_.isoformat()[:7]  # tháng đang chạy: cột nhạt, nhãn "đến dd/mm" để không đọc nhầm là giảm
                xlab = [f"{m[5:]}/{m[2:4]}" + (f"\nđến {today_:%d/%m}" if m == cur_m else "") for m in months]
                bars = [{"value": per[m][0], "itemStyle": {"color": "#E3EEE4"}} if m == cur_m else per[m][0]
                        for m in months]
                with T.section(ui, "Đánh giá theo tháng", "bar_chart"):
                    ui.echart({"animation": False, "grid": {"left": 40, "right": 44, "top": 30, "bottom": 36},
                               "tooltip": {"trigger": "axis"},
                               "legend": {"top": 0, "right": 0, "icon": "roundRect", "itemWidth": 10,
                                          "itemHeight": 10, "textStyle": {"fontSize": 12, "color": "#4A4A40"}},
                               "xAxis": {"type": "category", "data": xlab,
                                         "axisTick": {"show": False}, "axisLabel": {"color": "#8C8A7E"}},
                               "yAxis": [{"type": "value", "min": 0, "splitLine": {"lineStyle": {"color": "#EEECE4"}},
                                          "axisLabel": {"color": "#8C8A7E"}},
                                         {"type": "value", "min": 0, "splitLine": {"show": False},
                                          "axisLabel": {"color": "#C2410C", "formatter": "{value}%"}}],
                               "series": [{"type": "bar", "name": "Đánh giá mới", "barMaxWidth": 16,
                                           "itemStyle": {"color": "#BFD9C2", "borderRadius": [3, 3, 0, 0]},
                                           "data": bars},
                                          {"type": "line", "name": "% 1–3 sao", "yAxisIndex": 1, "symbolSize": 7,
                                           "symbol": "circle", "lineStyle": {"width": 2, "color": "#C2410C"},
                                           "itemStyle": {"color": "#C2410C"},
                                           "data": [round(per[m][1] / per[m][0] * 100, 1) if per[m][0] else None
                                                    for m in months]}]}
                              ).classes("w-full").style("height:240px")
        st = state.setdefault("rv", {"view": "todo" if stt["unanswered"] else "all", "kit": TK.new_state()})
        with T.section(ui, "Danh sách đánh giá", "reviews"):
            ui.toggle({"todo": f"Chưa trả lời · {stt['unanswered']}", "all": f"Tất cả · {stt['total']}"},
                      value=st["view"], on_change=lambda e: (st.update(view=e.value), body.refresh())).props(
                "unelevated no-caps dense toggle-color=white toggle-text-color=dark text-color=grey-8").classes(
                "sr-seg q-mb-sm")
            shown = [r for r in revs if st["view"] == "all" or not r["reply"]]
            rows = [{"k": f"{r['location']}|{r['id']}", "loc": _short(titles.get(r["location"], "")), "author": r["author"],
                     "rating": r["rating"], "stars_l": f"{r['rating']} sao" if r["rating"] else "",
                     "stars": "★" * r["rating"] + "☆" * (5 - r["rating"]) if r["rating"] else "–",
                     "comment": r["comment"], "reply": r["reply"] or "", "date_iso": (r["created"] or "")[:10],
                     "date": _vn(date.fromisoformat(r["created"][:10])) if r["created"] else "–",
                     "state": "Đã trả lời" if r["reply"] else "Chưa trả lời"} for r in shown]
            cols = [{"name": "date", "label": "Ngày", "field": "date_iso", "align": "left", "sortable": True,
                     "width": 105},
                    {"name": "stars", "label": "Sao", "field": "rating", "align": "left", "sortable": True, "width": 95},
                    {"name": "comment", "label": "Đánh giá", "field": "comment", "align": "left"},
                    {"name": "reply", "label": "Trả lời của bạn", "field": "reply", "align": "left", "width": 280}]
            if len(locs) > 1:
                cols.insert(1, {"name": "loc", "label": "Chi nhánh", "field": "loc", "align": "left", "sortable": True,
                                "width": 150})
            if ed:
                cols.append({"name": "act", "label": "", "field": "k", "align": "right", "width": 100})
            TK.table(ui, columns=cols, rows=rows, row_key="k", st=st["kit"], noun="đánh giá", classes="sr-kw-tbl",
                     page_size=20, selectable=False,
                     filters=[("text", "Nội dung / người viết", ["comment", "author", "reply"]),
                              ("pick", "Số sao", "stars_l"), ("enum", "Trạng thái", "state"),
                              ("date", "Ngày", "date_iso")],
                     copy=[("Ngày", "date_iso"), ("Chi nhánh", "loc"), ("Người viết", "author"), ("Sao", "rating"),
                           ("Đánh giá", "comment"), ("Trả lời", "reply")], export="danh-gia-google-maps",
                     events={"reply": lambda e: reply_dialog(locs, revs, e.args)} if ed else None,
                     slots={
                         "body-cell-date": """<q-td :props="props">{{ props.row.date }}</q-td>""",
                         "body-cell-stars": """
                <q-td :props="props"><span :style="{color: props.row.rating >= 4 ? '#1E7C31' : props.row.rating === 3
                  ? '#B45309' : '#C2410C', letterSpacing: '1px'}">{{ props.row.stars }}</span></q-td>""",
                         "body-cell-comment": """
                <q-td :props="props"><div class="sr-bb-sub" style="font-size:12.5px;color:#1F221E">{{ props.row.author }}
                  </div><div style="white-space:normal; line-height:1.45">{{ props.row.comment || '(không có chữ)' }}
                  </div></q-td>""",
                         "body-cell-reply": """
                <q-td :props="props"><div v-if="props.row.reply" style="white-space:normal; line-height:1.45">
                  {{ props.row.reply }}</div><span v-else class="sr-bl-type k-lost is-status">Chưa trả lời</span></q-td>""",
                         "body-cell-act": """
                <q-td :props="props"><q-btn flat dense no-caps size="sm" color="primary"
                  :label="props.row.reply ? 'Sửa trả lời' : 'Trả lời'" @click.stop="$parent.$emit('reply', props.row.k)"/>
                </q-td>"""})

    # ---------------------------------------------------------------- mẫu & giọng trả lời
    def voice_dialog() -> None:
        from . import gbp_reviews as GR
        with connect() as c:
            v = GR.voice(c)
            tpls = [dict(t) for t in GR.templates(c)]
        labels = {"brand": ("Tên thương hiệu", "trống: lấy theo tên hồ sơ, vd “Mắt Kính Tâm Đức”"),
                  "self": ("Cửa hàng tự xưng", "trống: tự chọn theo loại (shop / nha khoa / cửa hàng…)"),
                  "customer": ("Gọi khách", "vd: anh/chị / quý khách / bạn"),
                  "tone": ("Tone giọng", "vd: thân thiện, chân thành, chuyên nghiệp"),
                  "contact": ("Kênh liên hệ khi khách không hài lòng", "vd: hotline 1900 xxxx hoặc Zalo OA Tâm Đức"),
                  "sign": ("Câu ký cuối (không bắt buộc)", "vd: — Mắt Kính Tâm Đức")}
        stars_opt = {"5": "5 sao", "4": "4 sao", "3": "3 sao", "low": "1–2 sao", "all": "Mọi mức sao"}
        from . import form_kit as FK
        d, card = FK.dialog(ui, width=1040)
        with card:
            FK.head(ui, "Mẫu & giọng trả lời đánh giá", "record_voice_over", "Dùng chung cả dự án", d.close)
            with ui.element("div").classes("sr-gp-body"):
                with ui.element("section").classes("sr-gp-col"):
                    FK.section(ui, "Thông tin chèn vào mẫu")
                    fields = {}
                    for k_, (lab, ph) in labels.items():
                        with FK.field(ui, lab):
                            w = (ui.textarea if k_ == "tone" else ui.input)(
                                value=v.get(k_, ""), placeholder=ph).props(
                                "outlined dense" + (" autogrow" if k_ == "tone" else ""))
                        fields[k_] = w.classes("w-full")
                with ui.element("section").classes("sr-gp-col side"):
                    with ui.row().classes("w-full items-center"):
                        FK.section(ui, "Mẫu trả lời").classes("col")
                        ui.button("Khôi phục mặc định", icon="restart_alt", on_click=lambda: (
                            tpls.clear(), tpls.extend(dict(t) for t in GR.DEFAULT_TEMPLATES), tlist.refresh())).props(
                            "flat no-caps dense color=grey-8")
                    ui.label("Chèn được: {khach} · {xung} (shop / nha khoa…) · {thuong_hieu} · {chi_nhanh} · {lien_he}"
                             ).classes("text-xs muted")

                    @ui.refreshable
                    def tlist() -> None:
                        for i, t in enumerate(tpls):
                            with ui.element("div").classes("sr-bq-item"):
                                with ui.row().classes("w-full items-center gap-2 no-wrap"):
                                    ui.input(value=t["name"], on_change=lambda e, t=t: t.update(name=e.value)).props(
                                        "dense borderless").classes("col text-sm font-semibold")
                                    ui.select(stars_opt, value=t["stars"],
                                              on_change=lambda e, t=t: t.update(stars=e.value)).props(
                                        "dense outlined options-dense").classes("w-32")
                                    ui.button(icon="delete_outline", on_click=lambda _, i=i: (
                                        tpls.pop(i), tlist.refresh())).props(
                                        'flat round dense size=sm color=grey-7 aria-label="Xóa mẫu"')
                                ui.textarea(value=t["text"], on_change=lambda e, t=t: t.update(text=e.value)).props(
                                    "outlined dense autogrow").classes("w-full")
                        ui.button("Thêm mẫu", icon="add", on_click=lambda: (
                            tpls.append({"id": "", "name": "Mẫu mới", "stars": "all", "text": ""}),
                            tlist.refresh())).props("outline no-caps dense color=grey-9")
                    tlist()

            def save():
                with connect() as c:
                    GR.save_voice(c, {**v, **{k_: w.value for k_, w in fields.items()}})
                    n = len(GR.save_templates(c, tpls))
                ui.notify(f"Đã lưu giọng trả lời và {n} mẫu", type="positive", position="bottom-right")
                d.close()
            with FK.foot(ui):
                ui.button("Hủy", on_click=d.close).props(FK.SECONDARY)
                ui.button("Lưu", icon="save", on_click=save).props(FK.PRIMARY)
        d.open()

    # ---------------------------------------------------------------- trả lời hàng loạt
    def open_bulk() -> None:
        """Mở lại hàng chờ (từ chip ở góc màn hình): đọc lại đánh giá + nháp mới nhất."""
        from . import gbp_reviews as GR
        with connect() as c:
            locs_ = G.linked(c)
            names_ = [x["name"] for x in locs_] if state["loc"] == "all" else [state["loc"]]
            revs_ = GR.rows(c, names_)
        bulk_dialog(locs_, revs_)

    def bulk_dialog(locs, revs) -> None:
        """Hàng chờ trả lời: điền mẫu / tự gõ, sửa / bỏ chọn, gửi một lượt (chạy nền trên máy chủ, có tiến độ, thu
        nhỏ được). Nháp được lưu: đóng / thu nhỏ rồi mở lại vẫn còn."""
        from . import gbp_reviews as GR
        titles = {x["name"]: x["title"] for x in locs}
        items = GR.queue(revs)
        with connect() as c:
            saved = GR.drafts(c)
            v = GR.voice(c)
            tpls = GR.templates(c)
        rows = {}
        from . import form_kit as FK
        with ui.dialog().props("persistent") as d, ui.card().classes("sr-fm").style("width:900px"):
            with ui.element("div").classes("sr-fm-head"):
                with ui.element("div").classes("sr-fm-ico"):
                    ui.icon("forum", size="20px").props('aria-hidden="true"')
                with ui.element("div").classes("sr-fm-titles"):
                    ui.label(f"Trả lời hàng loạt · {len(items)} đánh giá").classes("sr-fm-title")
                    ui.label("1–3 sao xếp trước · nháp tự lưu").classes("sr-fm-sub")
                ui.button("Thu nhỏ", icon="close_fullscreen", on_click=d.close).props(
                    "flat no-caps dense color=grey-8").tooltip("Ẩn xuống góc màn hình; việc đang chạy vẫn tiếp tục, "
                                                              "xong sẽ báo")
                ui.button(icon="close", on_click=d.close).props('flat round dense aria-label="Đóng"')
            with ui.row().classes("w-full items-center gap-2 sr-fm-pad q-pt-sm"):
                b_fill = ui.button("Điền mẫu cho câu còn trống", icon="text_snippet",
                                   on_click=lambda: fill_all()).props("flat no-caps dense color=grey-9").tooltip(
                    "Chọn mẫu hợp số sao cho các câu còn trống (miễn phí); sửa lại cho hợp từng khách")
            # chọn / bỏ chọn hàng loạt, xóa nội dung đã điền
            with ui.row().classes("w-full items-center gap-1 sr-fm-pad sr-rq-sel"):
                ui.label("Chọn:").classes("text-xs muted")
                ui.button("Tất cả", on_click=lambda: select(lambda x: True)).props("flat no-caps dense size=sm")
                ui.button("Câu có nội dung", on_click=lambda: select(lambda x: bool((x["ta"].value or "").strip()))
                          ).props("flat no-caps dense size=sm")
                with ui.button("Theo số sao").props("flat no-caps dense size=sm icon-right=expand_more"):
                    with ui.menu():
                        for lab_, test_ in (("1–2 sao", lambda st_: 0 < st_ <= 2), ("3 sao", lambda st_: st_ == 3),
                                            ("4–5 sao", lambda st_: st_ >= 4)):
                            ui.menu_item(lab_, on_click=lambda _, t_=test_: select(
                                lambda x, t_=t_: t_(x["r"]["rating"] or 0)))
                ui.button("Bỏ chọn", on_click=lambda: select(lambda x: False)).props("flat no-caps dense size=sm")
                ui.space()
                b_clear = ui.button("Xóa nội dung các câu đã chọn", icon="backspace",
                                    on_click=lambda: confirm_clear()).props(
                    "flat no-caps dense size=sm color=negative").tooltip(
                    "Xóa câu trả lời đã điền (mẫu / tự gõ) của các đánh giá đang tick, để điền lại")
            # tiến độ việc nền (gửi)
            with ui.element("div").classes("sr-rq-prog") as prog_box:
                with ui.row().classes("w-full items-center gap-2 no-wrap"):
                    prog_l = ui.label("").classes("text-sm font-semibold col")
                    b_stop = ui.button("Dừng", icon="stop", on_click=lambda: stop_job()).props(
                        "flat no-caps dense color=negative")
                prog_bar = ui.linear_progress(value=0, show_value=False, size="8px", color="green-8").props(
                    "rounded track-color=grey-3")
                prog_sub = ui.label("").classes("text-xs muted")
            prog_box.set_visibility(False)
            with ui.element("div").classes("sr-bq-list"):
                for r in items:
                    k = (r["location"], r["id"])
                    with ui.element("div").classes("sr-bq-item") as box:
                        with ui.row().classes("w-full items-start no-wrap gap-2"):
                            cb = ui.checkbox(value=bool(saved.get(k))).props("dense")
                            with ui.column().classes("gap-0 col").style("min-width:0"):
                                with ui.row().classes("items-center gap-2"):
                                    color = "#1E7C31" if (r["rating"] or 0) >= 4 else "#B45309" if r["rating"] == 3 \
                                        else "#C2410C"
                                    ui.label("★" * (r["rating"] or 0)).style(f"color:{color}; letter-spacing:1px")
                                    ui.label(r["author"] or "khách").classes("text-sm font-semibold")
                                    ui.label(" · ".join(x for x in (titles.get(r["location"], ""),
                                                                    (r["created"] or "")[:10]) if x)).classes(
                                        "text-xs muted")
                                ui.label(r["comment"] or "(không có chữ)").classes("text-sm").style(
                                    "white-space:pre-wrap")
                                ta = ui.textarea(value=saved.get(k, ""), placeholder="Câu trả lời…").props(
                                    "outlined dense autogrow").classes("w-full q-mt-xs")
                                with ui.row().classes("items-center gap-1"):
                                    with ui.button("Mẫu", icon="text_snippet").props(
                                            "flat no-caps dense size=sm color=grey-8"):
                                        with ui.menu():
                                            for t_ in GR.templates_for(tpls, r["rating"] or 0):
                                                ui.menu_item(t_["name"], on_click=lambda _, t_=t_, r=r, ta=ta, k=k: (
                                                    ta.set_value(GR.fill(t_["text"], r, titles.get(r["location"], ""),
                                                                         v)), keep(k, ta)))
                                    st_l = ui.label("").classes("text-xs")

                                def on_blur(_, k=k, ta=ta, cb=cb):
                                    with connect() as c:
                                        GR.save_draft(c, k[0], k[1], ta.value or "", str(user))
                                    if (ta.value or "").strip():
                                        cb.value = True
                                ta.on("blur", on_blur)
                        rows[k] = {"r": r, "ta": ta, "cb": cb, "st": st_l, "box": box}
            with FK.foot(ui):
                sel_l = ui.label("").classes("text-xs muted col")
                ui.button("Thu nhỏ", icon="close_fullscreen", on_click=d.close).props(FK.SECONDARY)
                b_send = ui.button("Gửi các câu đã chọn", icon="send", on_click=lambda: confirm_send()).props(
                    FK.PRIMARY)

        def select(pred) -> None:
            for x in rows.values():
                x["cb"].value = bool(pred(x))

        def confirm_clear() -> None:
            keys = [k for k, x in rows.items() if x["cb"].value and (x["ta"].value or "").strip()]
            if not keys:
                ui.notify("Chưa tick câu nào có nội dung để xóa", type="warning")
                return
            from . import form_kit as FK

            def go(cd, _b):
                with connect() as c:
                    for k in keys:
                        GR.save_draft(c, k[0], k[1], "", str(user))
                for k in keys:
                    rows[k]["ta"].set_value("")
                    rows[k]["cb"].value = False
                    rows[k]["st"].text = ""
                cd.close()
                ui.notify(f"Đã xóa nội dung {len(keys)} câu", type="positive", position="bottom-right")
            FK.confirm(ui, f"Xóa nội dung {len(keys)} câu trả lời đã điền?",
                       "Chỉ xóa nháp trong tool (chưa gửi lên Google), để điền lại bằng mẫu.", "Xóa", go,
                       icon="backspace", ok_icon="backspace", danger=True)

        def keep(k, ta):
            rows[k]["cb"].value = True
            with connect() as c:
                GR.save_draft(c, k[0], k[1], ta.value or "", str(user))

        def fill_all():
            n = 0
            for k, row_ in rows.items():
                if (row_["ta"].value or "").strip():
                    continue
                cand = GR.templates_for(tpls, row_["r"]["rating"] or 0)
                if not cand:
                    continue
                t_ = cand[n % len(cand)]  # xoay vòng các mẫu cùng nhóm để các câu không giống hệt nhau
                row_["ta"].set_value(GR.fill(t_["text"], row_["r"], titles.get(row_["r"]["location"], ""), v))
                keep(k, row_["ta"])
                n += 1
            ui.notify(f"Đã điền mẫu cho {n} câu; nên đọc lại và sửa cho hợp từng khách" if n else
                      "Không còn câu nào trống", type="positive" if n else "info", position="bottom-right")

        def confirm_send():
            chosen = [(k, (x["ta"].value or "").strip()) for k, x in rows.items()
                      if x["cb"].value and (x["ta"].value or "").strip()]
            if not chosen:
                ui.notify("Chưa chọn câu trả lời nào có nội dung", type="warning")
                return
            if JOBS.get(job_key, {}).get("running"):
                ui.notify("Đang có việc chạy, đợi xong hoặc bấm Dừng", type="warning")
                return
            for k, text in chosen:  # lưu nháp lần cuối (ô vừa sửa chưa rời ra)
                with connect() as c:
                    GR.save_draft(c, k[0], k[1], text, str(user))
            from . import form_kit as FK

            def go(cd, _b):
                cd.close()
                start_job("send", [{**rows[k]["r"], "text": t} for k, t in chosen], locs=locs)
            FK.confirm(ui, f"Gửi {len(chosen)} câu trả lời lên Google Maps?",
                       "Hiện công khai ngay. Có thể thu nhỏ, xong sẽ báo.", "Gửi", go, icon="send", ok_icon="send")

        def tick():
            job = JOBS.get(job_key)
            n_sel = sum(1 for x in rows.values() if x["cb"].value and (x["ta"].value or "").strip())
            sel_l.text = f"Đã chọn {n_sel} câu để gửi · tick ô đầu mỗi đánh giá để chọn / bỏ"
            if not job:
                return
            for k, msg in list(job.get("status", {}).items()):
                k = tuple(k)
                if k in rows:
                    ok = msg.startswith("✓")
                    rows[k]["st"].text = msg
                    rows[k]["st"].style(f"color:{'#1E7C31' if ok else '#C2410C' if msg.startswith('✗') else '#6B6A5E'}")
                    if job["kind"] == "send" and ok:
                        rows[k]["cb"].value = False
            running = job.get("running")
            prog_box.set_visibility(bool(running) or bool(job.get("finished") and not job.get("seen_in_dialog")))
            total = job["total"] or 1
            prog_bar.value = job["done"] / total
            verb = "Đang gửi lên Google Maps"
            if running:
                prog_l.text = f"{verb}: {job['done']}/{job['total']}"
                prog_sub.text = (f"Đang làm: {job.get('current') or '…'} · có thể bấm “Thu nhỏ”, xong sẽ báo" +
                                 (f" · {job['errors']} lỗi" if job["errors"] else ""))
            else:
                prog_l.text = (f"Đã gửi {job['ok']}/{job['total']}"
                               + (f" · {job['errors']} lỗi" if job["errors"] else "")
                               + (" · đã dừng" if job.get("stopped") else ""))
                prog_sub.text = "Câu gửi xong đã bỏ chọn; câu lỗi giữ lại để gửi lại."
            b_stop.set_visibility(bool(running))
            for b_ in (b_fill, b_send, b_clear):
                b_.set_enabled(not running)
        timer = ui.timer(0.8, tick)
        tick()

        def stop_job():
            if JOBS.get(job_key):
                JOBS[job_key]["stop"] = True

        def closed():
            timer.cancel()
            d.delete()
            job = JOBS.get(job_key)
            if job and not job.get("running"):
                job["seen_in_dialog"] = True
                body.refresh()
        d.on("hide", closed)
        d.open()

    # ---------------------------------------------------------------- việc nền: gửi trả lời
    job_key = str(cfg.db_path)

    def start_job(kind: str, its: list[dict], titles: dict | None = None, voice: dict | None = None,
                  locs: list | None = None, force: bool = False) -> None:
        from nicegui import background_tasks
        job = {"id": next(_JOB_IDS), "kind": kind, "total": len(its), "done": 0, "ok": 0, "errors": 0,
               "running": True, "stop": False, "results": {}, "status": {}, "current": "", "by": str(user),
               "finished": False, "force": force}
        JOBS[job_key] = job
        background_tasks.create(_run_job(job, its, cfg, user, titles or {}, voice or {}, locs or []),
                                name=f"review-{kind}")

    @ui.refreshable
    def job_chip() -> None:
        """Góc màn hình: việc nền đang chạy (tiến độ) / vừa xong (mở để kiểm tra)."""
        job = JOBS.get(job_key)
        if not job or job.get("seen_in_dialog") or job.get("by") != str(user):
            return
        verb = "Gửi trả lời"
        with ui.element("div").classes("sr-job-chip" + (" done" if not job["running"] else "")):
            if job["running"]:
                ui.spinner(size="18px", color="green-8")
                ui.label(f"{verb} {job['done']}/{job['total']}").classes("text-sm font-semibold")
            else:
                ui.icon("check_circle" if not job["errors"] else "error", size="18px").style(
                    f"color:{'#1E7C31' if not job['errors'] else '#C2410C'}")
                ui.label(f"{verb} xong {job['ok']}/{job['total']}" + (f" · {job['errors']} lỗi" if job["errors"]
                                                                       else "")).classes("text-sm font-semibold")
            ui.button("Mở", on_click=lambda: open_bulk()).props("flat no-caps dense color=primary")
            if not job["running"]:
                ui.button(icon="close", on_click=lambda: (job.update(seen_in_dialog=True), job_chip.refresh())).props(
                    'flat round dense size=sm color=grey-7 aria-label="Ẩn"')

    chip_state = {"sig": None}

    def chip_tick():
        job = JOBS.get(job_key)
        sig = (job["id"], job["done"], job["running"], job.get("seen_in_dialog")) if job else None
        if sig != chip_state["sig"]:
            if job and chip_state["sig"] and chip_state["sig"][2] and not job["running"] \
                    and job.get("by") == str(user):  # vừa xong
                ui.notify("Đã gửi xong "
                          + f"{job['ok']}/{job['total']} câu trả lời" + (f" ({job['errors']} lỗi)" if job["errors"]
                                                                         else "") + ". Bấm “Mở” để kiểm tra.",
                          type="positive" if not job["errors"] else "warning", position="bottom-right",
                          timeout=8000)
                if job["kind"] == "send":
                    body.refresh()
            chip_state["sig"] = sig
            job_chip.refresh()
    with ui.element("div").classes("sr-job-wrap"):
        job_chip()
    ui.timer(1.5, chip_tick)

    # ---------------------------------------------------------------- giờ lễ nhiều chi nhánh
    def hours_dialog() -> None:
        from datetime import date as d_, timedelta as td

        from nicegui import run as run_
        with connect() as c:
            locs = G.linked(c)
        if not locs:
            ui.notify("Chưa gắn hồ sơ Google Business Profile", type="warning")
            return
        f = {"names": [x["name"] for x in locs], "mode": "closed"}
        from . import form_kit as FK
        dlg, card = FK.dialog(ui, width=720)
        with card:
            FK.head(ui, "Giờ lễ / giờ đặc biệt", "event_busy", "Đặt một lần cho nhiều chi nhánh, Google hiện trên Maps "
                    "sau vài phút", dlg.close)
            with FK.body(ui):
                if len(locs) > 1:
                    with FK.field(ui, "Chi nhánh"):
                        ui.select({x["name"]: _short(x["title"]) for x in locs}, value=f["names"], multiple=True,
                                  on_change=lambda e: f.update(names=e.value or [])).props(
                            "outlined dense options-dense use-chips").classes("w-full sr-gp-locs")
                with ui.element("div").classes("sr-fm-row"):
                    with FK.field(ui, "Từ ngày"):
                        s_in = ui.input(value=(d_.today() + td(days=1)).isoformat()).props(
                            "outlined dense type=date").classes("w-full")
                    with FK.field(ui, "Đến ngày"):
                        e_in = ui.input(value=(d_.today() + td(days=1)).isoformat()).props(
                            "outlined dense type=date").classes("w-full")

                @ui.refreshable
                def times() -> None:
                    if f["mode"] != "hours":
                        return
                    with ui.element("div").classes("sr-fm-row"):
                        with FK.field(ui, "Mở cửa"):
                            f["open"] = ui.input(value="08:00").props("outlined dense type=time").classes("w-full")
                        with FK.field(ui, "Đóng cửa"):
                            f["close"] = ui.input(value="17:00").props("outlined dense type=time").classes("w-full")
                with FK.field(ui, "Những ngày này"):
                    FK.options(ui, [("closed", "block", "Đóng cửa", "Hồ sơ hiện “Đóng cửa” cả ngày"),
                                    ("hours", "schedule", "Mở giờ khác", "Đặt giờ mở và đóng riêng"),
                                    ("remove", "event_available", "Bỏ giờ đặc biệt", "Quay về giờ mở cửa thường")],
                               f["mode"], lambda v: (f.update(mode=v), times.refresh()), cols=3,
                               label="Những ngày này")
                times()
                FK.section(ui, "Giờ đặc biệt sắp tới đang có")
                cur_rows = []
                for x in locs:
                    for p in G.special_periods(x.get("data") or {}):
                        cur_rows.append({"id": f"{x['name']}{p['start']}", "loc": x["title"],
                                         "days": p["start"][8:10] + "/" + p["start"][5:7]
                                         + ("" if p["end"] == p["start"] else
                                            f" – {p['end'][8:10]}/{p['end'][5:7]}"),
                                         "what": "Đóng cửa" if p["closed"] else f"{p['open']} – {p['close']}"})
                if cur_rows:
                    ui.table(columns=[{"name": "loc", "label": "Chi nhánh", "field": "loc", "align": "left"},
                                      {"name": "days", "label": "Ngày", "field": "days", "align": "left"},
                                      {"name": "what", "label": "Giờ", "field": "what", "align": "left"}],
                             rows=cur_rows, row_key="id", pagination=8).props("flat dense").classes(
                        "w-full sr-bl-table")
                else:
                    ui.label("Chưa có (theo lần lấy số gần nhất).").classes("text-sm muted")
                res = ui.column().classes("w-full gap-0")

                async def apply():
                    if not f["names"]:
                        ui.notify("Chọn ít nhất một chi nhánh", type="warning")
                        return
                    try:
                        G.merge_special([], s_in.value, e_in.value, f["mode"],
                                        f["open"].value if f.get("open") and f["mode"] == "hours" else "",
                                        f["close"].value if f.get("close") and f["mode"] == "hours" else "")
                    except ValueError as e:
                        ui.notify(str(e), type="warning")
                        return
                    b_apply.props("loading")
                    names, mode = list(f["names"]), f["mode"]
                    o_t = f["open"].value if mode == "hours" else ""
                    c_t = f["close"].value if mode == "hours" else ""
                    a_, b__ = s_in.value, e_in.value

                    def work():
                        client = G.Client(auth.get_credentials(cfg, need=(auth.BUSINESS_SCOPE,)))
                        with connect() as c:
                            return G.apply_special(c, client, names, a_, b__, mode, o_t, c_t)
                    try:
                        out = await run_.io_bound(work)
                    except Exception as e:  # noqa: BLE001
                        ui.notify(f"Chưa đặt được: {G.explain(e)}", type="negative", multi_line=True)
                        b_apply.props(remove="loading")
                        return
                    b_apply.props(remove="loading")
                    res.clear()
                    titles_ = {x["name"]: x["title"] for x in locs}
                    with res:
                        for n, err in out.items():
                            ui.label(f"{'✓' if not err else '✗'} {titles_.get(n, n)}"
                                     + (f": {err}" if err else "")).classes("text-sm").style(
                                f"color:{'#1E7C31' if not err else '#C2410C'}")
                    ok = sum(1 for v in out.values() if not v)
                    ui.notify(f"Đã cập nhật giờ cho {ok}/{len(out)} chi nhánh", type="positive" if ok == len(out)
                              else "warning", position="bottom-right")

                def confirm():
                    n = len(f["names"])
                    what = {"closed": "đóng cửa", "hours": "giờ khác", "remove": "bỏ giờ đặc biệt"}[f["mode"]]
                    async def go(cd, _b):
                        cd.close()
                        await apply()
                    FK.confirm(ui, f"Cập nhật giờ cho {n} chi nhánh?",
                               f"{s_in.value} → {e_in.value}: {what}. Google hiện giờ mới trên Maps / Search sau vài "
                               "phút.", "Cập nhật", go, icon="event_busy", ok_icon="check")
            with FK.foot(ui):
                ui.button("Đóng", on_click=dlg.close).props(FK.SECONDARY)
                b_apply = ui.button("Cập nhật lên Google", icon="cloud_upload", on_click=confirm).props(FK.PRIMARY)
        dlg.open()

    def reply_dialog(locs, revs, key: str) -> None:
        """Trả lời một đánh giá: chèn mẫu / tự gõ, sửa, gửi công khai lên Google Maps."""
        from nicegui import run as run_

        from . import gbp_reviews as GR
        loc_name, rid = key.split("|", 1)
        r = next((x for x in revs if x["location"] == loc_name and x["id"] == rid), None)
        loc = next((x for x in locs if x["name"] == loc_name), None)
        if not r or not loc:
            return
        from . import form_kit as FK
        d, card = FK.dialog(ui, width=640)
        with card:
            FK.head(ui, f"Trả lời đánh giá {r['rating']}★", "rate_review",
                    f"{r['author'] or 'Khách'} · {_short(loc['title'])} · gửi là hiện công khai ngay", d.close)
            fbody = FK.body(ui)
            with fbody:
                ui.label(r["comment"] or "(không có chữ)").classes("text-sm").style(
                    "background:#F6F6F1; border-radius:12px; padding:12px 14px; white-space:pre-wrap")
                with FK.field(ui, "Câu trả lời"):
                    box = ui.textarea(value=r["reply"] or "").props("outlined autogrow").classes("w-full")
                with connect() as c:
                    v1, tpl1 = GR.voice(c), GR.templates(c)
                with ui.row().classes("items-center gap-2"):
                    with ui.button("Chèn mẫu", icon="text_snippet").props(FK.SECONDARY + " dense"):
                        with ui.menu():
                            for t_ in GR.templates_for(tpl1, r["rating"] or 0):
                                ui.menu_item(t_["name"], on_click=lambda _, t_=t_: box.set_value(
                                    GR.fill(t_["text"], r, loc["title"], v1)))

            async def send():
                text = (box.value or "").strip()
                if not text:
                    ui.notify("Câu trả lời đang trống", type="warning")
                    return
                b_send.props("loading")
                try:
                    def work():
                        creds = auth.get_credentials(cfg, need=(auth.BUSINESS_SCOPE,))
                        GR.Client(creds).reply(loc, rid, text)
                        with connect() as c:
                            GR.mark_replied(c, loc_name, rid, text)
                    await run_.io_bound(work)
                    d.close()
                    ui.notify("Đã gửi câu trả lời lên Google Maps", type="positive", position="bottom-right")
                    body.refresh()
                except Exception as e:  # noqa: BLE001
                    ui.notify(f"Chưa gửi được: {G.explain(e)}", type="negative", position="bottom-right",
                              multi_line=True, timeout=0, close_button="Đóng")
                b_send.props(remove="loading")
            with FK.foot(ui):
                ui.button("Hủy", on_click=d.close).props(FK.SECONDARY)
                b_send = ui.button("Gửi lên Google Maps", icon="send", on_click=send).props(FK.PRIMARY)
        d.open()

    def pick(v: str) -> None:
        state["tab"] = v
        if state.get("panels") is not None:
            state["panels"].set_value(v)
        ui.run_javascript(f"history.replaceState(null, '', '/local' + ('{v}' === 'overview' ? '' : '?tab={v}'))")

    def overview(locs, names, last, revs=None) -> None:
        """Một màn cho quản lý: hiệu suất (theo ngày, so kỳ trước), chi nhánh cần chú ý, đánh giá thấp đến từ đâu,
        bảng so sánh chi nhánh, nguồn lượt xem, từ khóa, bản đồ nhiệt sao thấp theo tháng."""
        from . import local_branches as LB
        if not last:
            T.empty_state(ui, "query_stats", "Chưa có số hiệu suất", "Bấm “Lấy số mới”." if ed else "")
            return
        from . import periods as PD
        from . import web_period as WP
        with connect() as c:
            first = G.first_day(c, names)
        # Google trả số chậm vài ngày: kỳ tính tới ngày cuối có số; kỳ dài hơn dữ liệu thì cắt ở ngày đầu có số
        pctx = WP.source_ctx(date.fromisoformat(last), date.fromisoformat(first) if first else None)
        code, (start, end), (p_start, p_end) = WP.window(pctx, state.get("period"), state.get("cmp"))
        cur_p, prev_p = (start, end), (p_start, p_end)
        thin = PD.thin_note(cur_p, prev_p, pctx["earliest"])  # kỳ so sánh thiếu số: không hiện % thay đổi
        cmp_lab = PD.cmp_name(state.get("cmp"), prev_p)
        plabel = WP.label_of(code, pctx)
        state["win"] = {"cur": cur_p, "prev": prev_p, "thin": thin, "cmp": cmp_lab}  # chi tiết chi nhánh dùng cùng kỳ
        multi = state["loc"] == "all" and len(locs) > 1
        with connect() as c:
            now, prev = G.totals(c, names, start, end), G.totals(c, names, p_start, p_end)
            cur_d, prev_d = G.daily(c, names, start, end), G.daily(c, names, p_start, p_end)
            cmp_ = LB.compare(c, locs, site, period=cur_p, prev=prev_p) if multi else None
            mat = LB.month_matrix(c, locs, period=cur_p) if multi else None
            kw_months, kw = G.keyword_months(c, names), []
            while kw_months and not kw:  # Google cho số tháng chậm: lấy tháng gần nhất có từ khóa
                kw = G.keyword_rows(c, names, kw_months[-1:])
                if not kw:
                    kw_months = kw_months[:-1]
        with ui.row().classes("items-center gap-2 q-mb-sm"):
            WP.inline(ui, pctx, state, body.refresh, quick=(28, 90, ("m12", "12 tháng")))

        # ---- hiệu suất theo ngày (kỳ dài: theo tuần / tháng), kiểu Search Console
        ax = PD.axis(cur_p, prev_p)

        def ser(key, rs, src):
            return PD.group({date.fromisoformat(d): v.get(key) for d, v in src.items()}, rs)
        defs = [("views", "Lượt xem hồ sơ", T.GREEN, "visibility",
                 "Số lần hồ sơ hiện trên Google Search và Google Maps"),
                ("CALL_CLICKS", "Cuộc gọi", T.BLUE, "call", "Số lần bấm nút gọi trên hồ sơ"),
                ("BUSINESS_DIRECTION_REQUESTS", "Chỉ đường", "#0E7C86", "directions", "Số lần bấm chỉ đường"),
                ("WEBSITE_CLICKS", "Click website", "#7C3AED", "open_in_new", "Số lần bấm vào website"),
                ("BUSINESS_CONVERSATIONS", "Tin nhắn", "#B7791F", "chat", "Số cuộc nhắn tin qua hồ sơ")]
        metrics = []
        for i, (k, lab, col, ic, info) in enumerate(defs):
            v, p = now.get(k, 0), prev.get(k, 0)
            if k == "BUSINESS_CONVERSATIONS" and not v and not p:
                continue  # không dùng tin nhắn: bỏ ô trống
            ch = (v - p) / p if p and not thin else None
            metrics.append({"key": k, "label": lab, "color": col, "icon": ic, "value": F.n(v),
                            "delta": "" if thin else F.delta_pct(ch, p), "good": T.good_of(ch),
                            "prev": ({"label": cmp_lab, "value": F.n(p), "diff": ""} if thin else
                                     F.vs_parts(v, p, label=cmp_lab)) if p else None,
                            "hint": thin,
                            "data": ser(k, ax["cur"], cur_d), "compare": ser(k, ax["prev"], prev_d), "zero": True,
                            "on": i < 2, "info": (info,)})
        with T.section(ui, "Hiệu suất hồ sơ", "show_chart"):
            T.trend_chart(ui, metrics, ax["labels"], compare_labels=ax["prev_tips"], tips=ax["tips"],
                          unit=PD.GRAIN_NAME[ax["grain"]].capitalize())
        if cl and revs:  # khách hàng: điểm đánh giá gọn, không danh sách / việc trả lời
            from . import gbp_reviews as GR
            stt = GR.stats(revs)
            new = [r for r in revs if start.isoformat() <= LB.vn_day(r.get("created")) <= end.isoformat()]
            with T.kpi_row(ui):
                T.kpi(ui, "star", "Điểm trung bình", f"{stt['avg']:.1f}".replace(".", ",") if stt["avg"] else "–",
                      tone="lime")
                T.kpi(ui, "reviews", "Tổng đánh giá", F.n(stt["total"]), tone="blue")
                T.kpi(ui, "fiber_new", f"Đánh giá mới · {plabel}", F.n(len(new)), tone="green")

        if multi and not cl:
            branch_table(cmp_["rows"], cmp_["totals"]["reviews"], locs)
        with ui.element("div").classes("sr-bl-two w-full"):
            views = now.get("views") or 0
            with T.section(ui, "Khách thấy hồ sơ ở đâu", "devices"):
                if views:
                    with ui.element("div").classes("sr-src"):
                        with ui.element("div").classes("sr-src-donut"):
                            T.donut(ui, [(G.METRICS[k].replace("Xem trên Google ", "").replace(" · ", " "),
                                          now.get(k, 0)) for k in G.VIEWS], VIEW_COLORS, "lượt xem", height=170,
                                    legend=False)
                        with ui.element("div").classes("sr-src-list"):
                            for k, col in zip(G.VIEWS, VIEW_COLORS):
                                v, p = now.get(k, 0), prev.get(k, 0)
                                with ui.element("div").classes("sr-src-row"):
                                    ui.element("span").classes("sr-src-dot").style(f"background:{col}")
                                    ui.label(G.METRICS[k].replace("Xem trên Google ", "")).classes("sr-lsrc-name")
                                    ui.label(F.n(v)).classes("num text-sm")
                                    ui.label(f"{v / views * 100:.0f}%").classes("num text-xs muted")
                                    if p and not thin:
                                        T.delta_badge(ui, f"{(v - p) / p * 100:+.0f}%", v >= p,
                                                      since=cmp_lab)
                                    else:
                                        ui.label("")
                else:
                    ui.label("Chưa có lượt xem trong kỳ").classes("text-sm muted")
            with T.section(ui, "Khách tìm gì", "manage_search",
                           f"Tháng {kw_months[-1][5:]}/{kw_months[-1][:4]}" if kw_months else ""):
                if not kw:
                    ui.label("Chưa có từ khóa (Google cho số theo tháng)").classes("text-sm muted")
                else:
                    with ui.element("div").classes("sr-lk-top"):
                        for r in kw[:8]:
                            v, p = r["value"] or 0, r["prev"]
                            with ui.element("div").classes("sr-lk-row"):
                                ui.label(r["keyword"]).classes("sr-lk-k")
                                ui.label(F.n(v) if v else f"< {r['below']}").classes("num text-sm")
                                if v and p:
                                    T.delta_badge(ui, f"{'+' if v >= p else '-'}{F.n(abs(v - p))}", v >= p)
                                else:
                                    ui.label("mới" if p is None else "").classes("text-xs muted")
                    ui.button(f"Xem tất cả {F.n(len(kw))} từ khóa", icon="list",
                              on_click=lambda: keywords_dialog(names)).props(
                        "flat no-caps dense color=primary").classes("q-mt-xs")
        local_pack_section(locs, names)
        if multi and cl:
            branch_table(cmp_["rows"], cmp_["totals"]["reviews"], locs)
        if multi and not cl:
            low_section(cmp_["rows"], cmp_["totals"]["reviews"], mat, end)

    def branch_table(rows, rv, all_locs) -> None:
        # ---- bảng so sánh
        thin = (state.get("win") or {}).get("thin") or ""
        with T.section(ui, "So sánh chi nhánh", "table_chart",
                       " · ".join(x for x in ("" if cl else "Bấm dòng để xem chi tiết", thin) if x)):
            data = []
            for r in rows:
                dv, gv = _delta(r["views"], r["views_prev"])
                da, ga = _delta(r["actions"], r["actions_prev"])
                data.append({"id": r["name"], "branch": r["short"], "views": r["views"], "dv": dv, "gv": gv,
                             "actions": r["actions"], "da": da, "ga": ga,
                             "conv": round(r["conv"] * 100, 1) if r["conv"] is not None else None,
                             "rv": r["reviews"]["total"], "avg": r["reviews"]["avg"],
                             "low": round(r["reviews"]["low_share"] * 100, 1) if r["reviews"]["low_share"] is not None
                             else None, "low_n": r["reviews"]["low"], "lowu": r["low_unanswered"],
                             "reply": r["reply_days"], "posts": r["posts_30"], "audit": r["audit_high"]})
            base_low = (rv["low_share"] or 0) * 100
            cols = [
                {"name": "branch", "label": "Chi nhánh", "field": "branch", "align": "left", "sortable": True},
                {"name": "views", "label": "Lượt xem", "field": "views", "align": "right", "sortable": True},
                {"name": "actions", "label": "Hành động", "field": "actions", "align": "right", "sortable": True},
                {"name": "conv", "label": "Hành động / xem", "field": "conv", "align": "right", "sortable": True},
                {"name": "rv", "label": "Đánh giá mới", "field": "rv", "align": "right", "sortable": True},
                {"name": "avg", "label": "Điểm TB", "field": "avg", "align": "right", "sortable": True},
                {"name": "low", "label": "% 1–3 sao", "field": "low", "align": "right", "sortable": True},
                {"name": "lowu", "label": "Thấp chưa trả lời", "field": "lowu", "align": "right", "sortable": True},
                {"name": "reply", "label": "Trả lời sau (ngày)", "field": "reply", "align": "right", "sortable": True},
                {"name": "posts", "label": "Bài 30 ngày", "field": "posts", "align": "right", "sortable": True},
                {"name": "audit", "label": "Lỗi hồ sơ", "field": "audit", "align": "right", "sortable": True},
            ]
            if cl:  # khách hàng: kết quả, không số vận hành (chưa trả lời, tốc độ trả lời, bài đăng, lỗi hồ sơ)
                cols = [c_ for c_ in cols if c_["name"] in ("branch", "views", "actions", "conv", "rv", "avg")]
            tb = ui.table(columns=cols, rows=data, row_key="id", pagination=0).props("flat dense hide-bottom binary-state-sort").classes(
                "w-full sr-bl-table sr-oi-rows sr-lb-table")
            tb.add_slot("body-cell-views", """<q-td :props="props"><span class="num">
                {{ props.value.toLocaleString('vi-VN') }}</span> <span class="sr-lb-d" :class="props.row.gv">
                {{ props.row.dv }}</span></q-td>""")
            tb.add_slot("body-cell-actions", """<q-td :props="props"><span class="num">
                {{ props.value.toLocaleString('vi-VN') }}</span> <span class="sr-lb-d" :class="props.row.ga">
                {{ props.row.da }}</span></q-td>""")
            tb.add_slot("body-cell-conv", """<q-td :props="props">{{ props.value === null ? '–' :
                String(props.value).replace('.', ',') + '%' }}</q-td>""")
            tb.add_slot("body-cell-avg", """<q-td :props="props">{{ props.value === null ? '–' :
                String(props.value.toFixed(2)).replace('.', ',') }}</q-td>""")
            tb.add_slot("body-cell-low", f"""<q-td :props="props"><span v-if="props.value !== null" class="sr-lb-heat"
                :style="{{background: 'rgba(194,65,12,' + Math.min(0.85, props.value / Math.max({base_low * 2:.1f}, 8))
                + ')', color: props.value > {max(base_low * 1.4, 6):.1f} ? '#fff' : '#3A3D36'}}">
                {{{{ String(props.value).replace('.', ',') }}}}% · {{{{ props.row.low_n }}}}</span><span v-else>–</span>
                </q-td>""")
            tb.add_slot("body-cell-lowu", """<q-td :props="props"><span :style="props.value ? 'color:#C2410C;font-weight:700'
                : 'color:#8C8A7E'">{{ props.value }}</span></q-td>""")
            tb.add_slot("body-cell-reply", """<q-td :props="props"><span :style="props.value > 3 ? 'color:#8F5F14;font-weight:600'
                : ''">{{ props.value === null ? '–' : String(props.value).replace('.', ',') }}</span></q-td>""")
            tb.add_slot("body-cell-audit", """<q-td :props="props"><span :style="props.value ? 'color:#C2410C;font-weight:700'
                : 'color:#8C8A7E'">{{ props.value }}</span></q-td>""")
            by_name = {r["name"]: r for r in rows}
            if not cl:
                tb.on("rowClick", lambda e: branch_dialog(by_name[e.args[1]["id"]], all_locs)
                      if len(e.args) > 1 else None)


    def low_section(rows, rv, mat, end: date) -> None:
        """Đánh giá 1–3 sao: chia theo chi nhánh trong kỳ (donut) + tỉ lệ theo tháng (bản đồ nhiệt), một khối."""
        with T.section(ui, "Đánh giá 1–3 sao", "sentiment_dissatisfied",
                       f"{rv['low']} / {F.n(rv['total'])} đánh giá mới trong kỳ · {_pct(rv['low_share'], 1)}"
                       if rv["total"] else ""):
            with ui.element("div").classes("sr-low"):
                with ui.element("div").classes("sr-low-donut"):
                    ui.label("Theo chi nhánh trong kỳ").classes("text-xs muted")
                    by = sorted(((r["short"], r["reviews"]["low"]) for r in rows if r["reviews"]["low"]),
                                key=lambda x: -x[1])
                    if not by:
                        with ui.row().classes("items-center gap-2 q-mt-sm"):
                            ui.icon("check_circle", size="20px").style(f"color:{T.GREEN}")
                            ui.label("Không có đánh giá 1–3 sao trong kỳ").classes("text-sm")
                    else:
                        items = by[:5] + ([("Khác", sum(v for _, v in by[5:]))] if len(by) > 5 else [])
                        T.donut(ui, items, LOW_COLORS, "đánh giá", height=220)
                with ui.element("div").classes("sr-low-map"):
                    ui.label("Tỉ lệ theo tháng · ô xám: không có đánh giá · ô nhạt: dưới 3 đánh giá").classes(
                        "text-xs muted")
                    low_heatmap(mat, end)

    def low_heatmap(mat, end: date) -> None:
        # ---- bản đồ nhiệt theo tháng; tháng chưa hết ghi "đến dd/mm", ô ít đánh giá tô nhạt
        months = [f"{m[5:]}/{m[2:4]}" for m in mat["months"]]
        if mat["months"] and mat["months"][-1] == end.isoformat()[:7]:
            nxt = date(end.year + end.month // 12, end.month % 12 + 1, 1)
            if (nxt - end).days > 1:
                months[-1] = f"{months[-1]}\nđến {end:%d/%m}"
        pts, maxv = [], 0.0
        for yi, row in enumerate(mat["rows"]):
            for xi, cell in enumerate(row["cells"]):
                if cell["total"]:
                    v = round(cell["share"] * 100, 1)
                    maxv = max(maxv, v)
                    pt = {"value": [xi, yi, v], "low": cell["low"], "total": cell["total"], "avg": cell["avg"]}
                    if cell["total"] < 3:
                        pt["itemStyle"] = {"opacity": 0.4}
                    elif v >= 30:  # ô đậm: chữ trắng cho đủ tương phản
                        pt["label"] = {"color": "#fff"}
                    pts.append(pt)
                else:
                    pts.append({"value": [xi, yi, None], "itemStyle": {"color": "#F1F0EA"}})
        ui.echart({"animation": False, "grid": {"left": 90, "right": 20, "top": 10, "bottom": 50},
                   "tooltip": {":formatter": "function (p) { const d = p.data; if (d.value[2] === null) "
                                            "return p.name; return d.value[2] + '% (' + d.low + '/' + d.total + "
                                            "' đánh giá 1–3★) · TB ' + d.avg; }"},
                   "xAxis": {"type": "category", "data": months, "splitArea": {"show": False},
                             "axisTick": {"show": False}, "axisLabel": {"color": "#8C8A7E", "fontSize": 11}},
                   "yAxis": {"type": "category", "data": [r["short"] for r in mat["rows"]],
                             "axisTick": {"show": False}, "axisLabel": {"color": "#3A3D36", "fontSize": 12}},
                   "visualMap": {"min": 0, "max": max(10, round(maxv)), "calculable": False, "orient": "horizontal",
                                 "left": "center", "bottom": 0, "itemWidth": 10, "itemHeight": 120,
                                 "text": [f"{max(10, round(maxv))}%", "0%"], "textStyle": {"color": "#6B6A5E"},
                                 "inRange": {"color": ["#F6F1E7", "#F2C063", "#E08B5B", "#C2410C"]}},
                   "series": [{"type": "heatmap", "data": pts, "itemStyle": {"borderColor": "#fff", "borderWidth": 2,
                                                                              "borderRadius": 3},
                               "label": {"show": True, "fontSize": 10, "color": "#3A3D36",
                                         ":formatter": "function (p) { return p.data.value[2] === null ? '' : "
                                                      "Math.round(p.data.value[2]) + '%'; }"}}]}
                  ).classes("w-full").style(f"height:{max(220, 34 * len(mat['rows']) + 70)}px")


    def _pct(v, d=0) -> str:
        return "–" if v is None else f"{v * 100:.{d}f}%".replace(".", ",")

    def _delta(now_, prev_) -> tuple[str, str]:
        if not prev_ or (state.get("win") or {}).get("thin"):  # kỳ so sánh thiếu số: % sai lệch, không hiện
            return "", "grey"
        d = (now_ - prev_) / prev_
        return f"{'+' if d >= 0 else '−'}{abs(d) * 100:.0f}%", "green" if d >= 0.02 else "red" if d <= -0.02 else "grey"

    def branch_dialog(r: dict, all_locs) -> None:
        """Chi tiết một chi nhánh: hiệu suất (tuần), phân bố sao, đánh giá thấp gần đây, việc cần làm."""
        from . import local_branches as LB
        import json

        from . import periods as PD
        cur = (state.get("win") or {}).get("cur")
        if not cur:
            with connect() as c:
                last = G.complete_day(c)
            end = date.fromisoformat(last) if last else date.today()
            cur = (end - timedelta(days=27), end)
        g = "month" if PD.days_in(cur) > 120 else "week"
        ax = PD.axis(cur, None, g)  # khúc tuần / tháng bị kỳ cắt (partial) vẽ nhạt, tooltip ghi rõ
        with connect() as c:
            ser = {x_["start"]: x_ for x_ in G.series(c, [r["name"]], cur[0], cur[1], g)}
            lows = LB.recent_low(c, r["name"], period=cur)
        pts = [ser.get(rg[0].isoformat()) for rg in ax["cur"]]
        tips = [t + (f" (chưa trọn {PD.GRAIN_NAME[g]})" if part else "") for t, part in zip(ax["tips"], ax["partial"])]
        rv = r["reviews"]
        from . import form_kit as FK
        d, card = FK.dialog(ui, width=1000)
        with card:
            FK.head(ui, r["title"], "storefront", PD.label(cur, short=True), d.close)
            with FK.body(ui):
                with T.kpi_row(ui):
                    dv, gv = _delta(r["views"], r["views_prev"])
                    T.kpi(ui, "visibility", "Lượt xem", F.n(r["views"]), delta=dv, good=(gv == "green") if dv else None,
                          tone="green")
                    da, ga = _delta(r["actions"], r["actions_prev"])
                    T.kpi(ui, "touch_app", "Hành động", F.n(r["actions"]), delta=da,
                          good=(ga == "green") if da else None, tone="blue",
                          hint=f"gọi {F.n(r['calls'])} · chỉ đường {F.n(r['directions'])} · web {F.n(r['web'])}")
                    T.kpi(ui, "reviews", "Đánh giá mới", F.n(rv["total"]), tone="lime",
                          hint=(f"TB {rv['avg']:.2f}".replace(".", ",") if rv["avg"] else "")
                          + f" · tổng {F.n(r['life']['total'])}")
                    T.kpi(ui, "sentiment_dissatisfied", "1–3 sao", _pct(rv["low_share"], 1), tone="red",
                          status="red" if (rv["low_share"] or 0) > 0.05 else None,
                          hint=f"{rv['low']} đánh giá · {_pct(r['low_part'])} tổng hệ thống")
                    T.kpi(ui, "mark_chat_unread", "Thấp chưa trả lời", F.n(r["low_unanswered"]), tone="red",
                          status="red" if r["low_unanswered"] else None,
                          hint=(f"trả lời sau ~{r['reply_days']:.0f} ngày".replace(".", ",")
                                if r["reply_days"] is not None else ""))
                if r["flags"]:
                    with ui.row().classes("gap-2"):
                        for tone, text in r["flags"]:
                            with ui.row().classes("items-center no-wrap gap-1 sr-lb-flag"):
                                ui.element("span").classes(f"sr-lb-dot {tone}")
                                ui.label(text).classes("text-sm")
                with ui.element("div").classes("sr-bl-two w-full"):
                    def acts(x_):
                        return None if x_ is None else (x_["CALL_CLICKS"] + x_["BUSINESS_DIRECTION_REQUESTS"]
                                                        + x_["WEBSITE_CLICKS"] + x_["BUSINESS_CONVERSATIONS"])

                    def item(v, part):
                        return {"value": v, "itemStyle": {"opacity": 0.45}} if part else v
                    with T.section(ui, "Lượt xem và hành động", "show_chart"):
                        ui.echart({"animation": False, "grid": {"left": 44, "right": 44, "top": 30, "bottom": 26},
                                   "legend": {"top": 0, "right": 0, "icon": "roundRect", "itemWidth": 10,
                                              "itemHeight": 10, "textStyle": {"fontSize": 11}},
                                   "tooltip": {"trigger": "axis", ":formatter":
                                               "function (ps) { const t = " + json.dumps(tips, ensure_ascii=False)
                                               + "; return t[ps[0].dataIndex] + ps.map(p => '<br>' + p.marker + "
                                                 "p.seriesName + ': ' + (p.value == null ? '–' : "
                                                 "p.value.toLocaleString('vi-VN'))).join(''); }"},
                                   "xAxis": {"type": "category", "data": ax["labels"], "axisTick": {"show": False},
                                             "axisLabel": {"color": "#8C8A7E", "fontSize": 11}},
                                   "yAxis": [{"type": "value", "splitLine": {"lineStyle": {"color": "#EEECE4"}},
                                              "axisLabel": {"color": "#8C8A7E", "fontSize": 11}},
                                             {"type": "value", "splitLine": {"show": False},
                                              "axisLabel": {"color": "#8C8A7E", "fontSize": 11}}],
                                   "series": [{"type": "bar", "name": "Lượt xem", "barMaxWidth": 18,
                                               "itemStyle": {"color": "#BFD9C2", "borderRadius": [3, 3, 0, 0]},
                                               "data": [item(x_ and x_["views"], part)
                                                        for x_, part in zip(pts, ax["partial"])]},
                                              {"type": "line", "name": "Hành động", "yAxisIndex": 1, "symbolSize": 6,
                                               "lineStyle": {"width": 2, "color": "#2a78d6"},
                                               "itemStyle": {"color": "#2a78d6"},
                                               "data": [item(acts(x_), part)
                                                        for x_, part in zip(pts, ax["partial"])]}]}
                                  ).classes("w-full").style("height:220px")
                    with T.section(ui, "Phân bố sao trong kỳ", "star_half"):
                        tot_ = rv["total"] or 1
                        for st in (5, 4, 3, 2, 1):
                            k_ = rv["stars"][st]
                            with ui.row().classes("w-full items-center no-wrap gap-2"):
                                ui.label(f"{st} sao").classes("text-sm").style("width:44px")
                                with ui.element("div").style("flex:1; height:8px; background:#EEECE4; "
                                                             "border-radius:4px"):
                                    ui.element("div").style(f"width:{k_ / tot_ * 100:.0f}%; height:8px; "
                                                            f"border-radius:4px; background:{STAR_COLORS[st]}")
                                ui.label(f"{k_} · {k_ / tot_ * 100:.0f}%".replace(".", ",")).classes(
                                    "text-sm num").style("width:70px; text-align:right")
                with ui.element("div").classes("sr-bl-two w-full"):
                    with T.section(ui, "Đánh giá 1–3 sao gần đây", "reviews"):
                        if not lows:
                            ui.label("Không có.").classes("text-sm muted")
                        for x_ in lows:
                            with ui.element("div").classes("sr-ri-item"):
                                with ui.row().classes("items-center gap-2"):
                                    ui.label("★" * (x_["rating"] or 0)).style("color:#C2410C")
                                    ui.label(x_["author"] or "khách").classes("text-sm font-semibold")
                                    ui.label((x_["created"] or "")[:10]).classes("text-xs muted")
                                    T.pill(ui, "Đã trả lời" if x_["reply"] else "Chưa trả lời",
                                           "green" if x_["reply"] else "red")
                                ui.label(x_["comment"] or "(không có chữ)").classes("text-sm").style(
                                    "white-space:pre-wrap")
            with FK.foot(ui):
                def go_reviews():
                    state.update(loc=r["name"], tab="reviews")
                    d.close()
                    body.refresh()
                ui.button("Đóng", on_click=d.close).props(FK.SECONDARY)
                ui.button("Xem đánh giá của chi nhánh này", icon="reviews", on_click=go_reviews).props(FK.PRIMARY)
        d.open()

    def keywords_dialog(names) -> None:
        from . import form_kit as FK
        d, card = FK.dialog(ui, width=900)
        with card:
            FK.head(ui, "Từ khóa tìm thấy hồ sơ", "manage_search", "Từ khóa khách gõ trên Google Search / Maps",
                    d.close)
            with FK.body(ui):
                keywords_body(names)
        d.open()

    @ui.refreshable
    def keywords_body(names) -> None:
        with connect() as c:
            months = G.keyword_months(c, names)
        if not months:
            ui.label("Chưa có từ khóa (Google cho số theo tháng, sau khi tháng kết thúc).").classes(
                "text-sm muted q-py-md")
            return
        opts = {"12": "12 tháng gần nhất", "3": "3 tháng gần nhất",
                **{m: f"Tháng {m[5:]}/{m[:4]}" for m in reversed(months)}}
        if state["month"] not in opts:
            state["month"] = months[-1]
        sel = state["month"]
        chosen = months[-int(sel):] if sel in ("12", "3") else [sel]
        with connect() as c:
            rows = G.keyword_rows(c, names, chosen)
        if True:
            with ui.row().classes("w-full items-center gap-2"):
                ui.select(opts, value=sel, on_change=lambda e: (state.update(month=e.value), keywords_body.refresh(names))).props(
                    "dense outlined options-dense").classes("w-56")
                ui.label(f"{len(rows)} từ khóa").classes("text-xs muted")
                ui.space()
                ui.input(placeholder="Tìm…", value=state["q"],
                         on_change=lambda e: (state.update(q=e.value or ""), table.refresh())).props(
                    "dense outlined clearable debounce=300").classes("w-56")

            @ui.refreshable
            def table():
                q = (state["q"] or "").strip().lower()
                data = []
                for i, r in enumerate(x for x in rows if not q or q in x["keyword"]):
                    v = r["value"] or 0
                    p = r["prev"]
                    data.append({"id": i, "keyword": r["keyword"],
                                 "value": F.n(v) if v else f"dưới {r['below']}", "v": v or 0,
                                 "prev": (F.n(p) if p else (f"dưới {r['prev_below']}" if r["prev_below"] else "–"))
                                 if p is not None else "mới",
                                 "change": (v - p) if v and p else None})
                cols = [{"name": "keyword", "label": "Từ khóa", "field": "keyword", "align": "left", "sortable": True},
                        {"name": "value", "label": "Lượt xem", "field": "value", "align": "right", "sortable": True,
                         ":sort": "(a, b, rowA, rowB) => rowA.v - rowB.v", "headerStyle": "width:130px"},
                        {"name": "prev", "label": "Kỳ trước", "field": "prev", "align": "right",
                         "headerStyle": "width:130px"},
                        {"name": "change", "label": "Thay đổi", "field": "change", "align": "right", "sortable": True,
                         "headerStyle": "width:110px"}]
                tb = ui.table(columns=cols, rows=data, row_key="id", pagination=25).props(
                    "flat dense binary-state-sort").classes("w-full")
                tb.add_slot("body-cell-change", """
                    <q-td :props="props" class="text-right">
                      <span v-if="props.value" class="num" :style="{color: props.value > 0 ? '#1E7C31' : '#C2410C',
                        fontWeight: 600}">{{ props.value > 0 ? '▲' : '▼' }} {{ Math.abs(props.value) }}</span>
                      <span v-else class="muted">–</span></q-td>""")
            table()

    def todo_tab(todos) -> None:
        """Việc nên làm: các mục tool chấm Chưa đạt trong bộ tiêu chuẩn (gộp chi nhánh). Bấm: mở tab tương ứng."""
        from . import web_marks as MK
        if not todos:
            return
        items = [{**t_, "open": (lambda: (pick("reviews"), body.refresh())) if t_["group"] == "reviews"
                  else (lambda: (pick("profile"), body.refresh()))} for t_ in todos]
        with T.section(ui, "Việc cần làm", "fact_check"):
            MK.todo_tab(ui, connect, site, user, "local", items, st=state.setdefault("todo", {}), card=False, limit=5)

    # ---------------------------------------------------------------- tiêu chuẩn Local SEO
    def standard_tab(locs, names, sc=None) -> None:
        """Bảng chấm theo bộ tiêu chuẩn: ô đếm đạt theo nhóm, rồi từng nhóm một khối, mỗi mục một dòng (chưa đạt →
        kiểm tra tay → chưa đo → đạt). Mục kiểm tra tay: Member trở lên đánh dấu kèm ghi chú / link bằng chứng."""
        from . import local_standard as LS
        if sc is None:
            with connect() as c:
                sc = LS.scorecard(c, site, locs)
        rows = LS.rows_for(sc, names)
        gc = LS.group_counts(rows)
        groups = {g["key"]: g["title"] for g in LS.standard()["groups"]}
        with T.section(ui, "Tiêu chuẩn Local SEO", "verified"):
            with ui.element("div").classes("sr-op-audit-sum sr-ls-sum w-full"):
                for k, title in groups.items():
                    g = gc[k]
                    tone = ("t-red" if g["critical"] else "t-amber" if g["should"] else
                            "t-green" if g["total"] and g["pass"] == g["total"] else "")
                    with ui.element("div").classes("sr-op-stat"):
                        with ui.row().classes("items-center gap-1 no-wrap"):
                            ui.icon(STD_ICONS.get(k, "checklist"), size="16px").classes("muted")
                            ui.label(title).classes("text-xs muted ellipsis")
                        ui.label(f"{g['pass']}/{g['total']}" if g["total"] else "–").classes(
                            f"sr-op-stat-num {tone}")
                        parts = ([f"{g['critical']} cần sửa"] if g["critical"] else []) + (
                            [f"{g['should']} nên sửa"] if g["should"] else []) + (
                            [f"{g['check']} kiểm tra tay"] if g["check"] else [])
                        ui.label(" · ".join(parts) if parts else "✓ Đạt hết" if g["total"] else "Chưa đo").classes(
                            "text-xs muted")
        for k, title in groups.items():
            rs = [r for r in rows if r["item"]["group"] == k]
            if not rs:
                continue
            with T.section(ui, title, STD_ICONS.get(k, "checklist")):
                for r in rs:
                    std_row(r, locs, names)

    def std_row(r: dict, locs, names) -> None:
        it, st = r["item"], r["status"]
        label, tone, icon = LEVELS[STD_LEVEL[it["level"]]] if st == "fail" else STD_STATUS[st]
        with ui.element("div").classes(f"sr-ls-row {'is-quiet' if st in ('pass', 'later', 'na') else ''}"):
            with ui.element("div").classes("sr-ls-st"):
                T.pill(ui, label, tone, icon)
            with ui.column().classes("gap-1 col").style("min-width:0"):
                with ui.row().classes("items-center gap-1 no-wrap"):
                    ui.label(it["title"]).classes("text-sm sr-ls-title")
                    T.info_icon(ui, it["title"], (it["how"],))
                fails = r["fails"] if r["n_total"] > 1 else []
                why = {d for _, d in fails}
                common = next(iter(why)) if len(why) == 1 else ""
                every = bool(fails) and len(fails) == r["n_apply"]  # cả các chi nhánh đều chưa đạt
                sub = r["detail"]
                if every:
                    sub = f"Cả {len(fails)} chi nhánh chưa đạt" + (f" · {common}" if common else "")
                elif common:
                    sub = f"{sub} · {common}"
                if sub:
                    ui.label(sub).classes("text-xs muted")
                if fails and every and not common:
                    lst = ui.column().classes("gap-0 sr-ls-why")
                    lst.set_visibility(False)
                    with lst:
                        for short_, d in fails:
                            with ui.row().classes("gap-2 no-wrap items-start"):
                                ui.label(short_).classes("text-xs sr-ls-why-n")
                                ui.label(d).classes("text-xs muted")
                    tg = ui.button("Xem từng chi nhánh", icon="expand_more").props(
                        "flat no-caps dense size=sm color=primary").classes("self-start")
                    tg.on("click", lambda _, lst=lst, tg=tg: (lst.set_visibility(not lst.visible),
                                                               tg.props(f"icon={'expand_less' if lst.visible else 'expand_more'}")))
                elif fails and not every:
                    with ui.row().classes("items-center gap-1"):
                        for short_, d in fails:
                            if common:
                                ui.label(short_).classes("sr-pf-loc is-static")
                                continue
                            with ui.element("button").props('type="button"').classes("sr-pf-loc") as ch:
                                ui.label(short_)
                                with ui.menu().props("anchor='bottom left' self='top left'"):
                                    ui.label(d).classes("text-sm q-pa-sm").style("max-width:280px")
                            ch.tooltip(d)
            if it["source"] == "manual" and ed and not cl:
                b = ui.button(icon="edit_note", on_click=lambda _, r=r: mark_dialog(r, locs, names)).props(
                    'flat round dense aria-label="Đánh dấu kiểm tra"')
                b.tooltip("Đánh dấu đạt / chưa đạt")

    def mark_dialog(r: dict, locs, names) -> None:
        from . import local_standard as LS
        it = r["item"]
        brand = it["scope"] == "brand"
        targets = [LS.BRAND] if brand else [x["name"] for x in locs if x["name"] in names]
        with connect() as c:
            hist = LS.history(c, site, it["key"], targets[0]) if len(targets) == 1 else []
        form = {"status": "pass", "note": "", "evidence": ""}
        from . import form_kit as FK
        dlg, card = FK.dialog(ui, width=560)
        where = ("Cả thương hiệu" if brand else _short(next((x["title"] for x in locs if x["name"] == targets[0]),
                                                             "")) if len(targets) == 1
                 else f"{len(targets)} chi nhánh đang xem")
        with card:
            FK.head(ui, it["title"], "fact_check", f"Kiểm tra tay · {where}", dlg.close)
            with FK.body(ui):
                ui.label(it["how"]).classes("text-sm").style("color:#3A3D36")
                with FK.field(ui, "Kết quả"):
                    FK.options(ui, [("pass", "check_circle", "Đạt", "Đã kiểm tra, đúng như tiêu chí"),
                                    ("fail", "error_outline", "Chưa đạt", "Còn việc cần sửa, ghi rõ ở ghi chú")],
                               "pass", lambda v: form.update(status=v), cols=2, label="Kết quả")
                with FK.field(ui, "Ghi chú", "Kiểm tra gì, thấy gì; chưa đạt thì cần sửa gì"):
                    ui.textarea(on_change=lambda e: form.update(note=e.value)).props(
                        "outlined dense autogrow").classes("w-full")
                with FK.field(ui, "Link bằng chứng", "Ảnh chụp, link Maps, link bài… để lần sau đối chiếu"):
                    ui.input(placeholder="https://", on_change=lambda e: form.update(evidence=e.value)).props(
                        "outlined dense").classes("w-full")
                if hist:
                    FK.section(ui, "Lần đánh dấu trước")
                    with ui.element("div").classes("sr-fm-hist"):
                        for h in hist[:5]:
                            st_ = {"pass": "Đạt", "fail": "Chưa đạt", "clear": "Bỏ đánh dấu"}.get(h["status"],
                                                                                              h["status"])
                            with ui.element("div").classes("sr-fm-hist-row"):
                                ui.label(f"{date.fromisoformat(h['at']):%d/%m/%Y}").classes("num muted")
                                ui.label(f"{st_} · {h['by']}" + (f" · {h['note']}" if h["note"] else ""))

            def save(status):
                with connect() as c:
                    for t in targets:
                        LS.set_mark(c, site, it["key"], t, status, str(user), form["note"], form["evidence"])
                dlg.close()
                ui.notify(("Đã bỏ đánh dấu: " if status is None else "Đã đánh dấu: ") + it["title"], type="positive")
                body.refresh()
            with FK.foot(ui):
                if r["status"] in ("pass", "fail") or hist:
                    ui.button("Bỏ đánh dấu", on_click=lambda: save(None)).props("flat no-caps dense color=primary")
                ui.space()
                ui.button("Hủy", on_click=dlg.close).props(FK.SECONDARY)
                ui.button("Lưu", on_click=lambda: save(form["status"])).props(FK.PRIMARY)
        dlg.open()

    # ---------------------------------------------------------------- khối Bản đồ (từ dữ liệu check rank)
    def local_pack_section(locs, names) -> None:
        """Top 3 Bản đồ ở bộ từ khóa theo dõi thứ hạng: lần check gần nhất của mỗi từ khóa, cấp thành phố."""
        from . import local_pack as LP
        with connect() as c:
            lp = LP.summary(c, site, locs)
        if not lp["with_pack"] and not lp["unparsed"]:
            return
        sub = (f"Lần check gần nhất {date.fromisoformat(lp['last_date']):%d/%m/%Y} · tìm ở cấp thành phố"
               if lp["last_date"] else "")
        with T.section(ui, "Khối Bản đồ trên Google", "emoji_events", sub):
            if not lp["with_pack"]:
                ui.label(f"{lp['unparsed']} từ khóa có khối Bản đồ. Số chi tiết có từ lần check thứ hạng tới.").classes(
                    "text-sm muted")
                return
            mine = [k for k in lp["keywords"] if k["own_pos"] and (state["loc"] == "all" or k["own_location"] in names)]
            n = lp["in_top3"] if state["loc"] == "all" else len(mine)
            with ui.row().classes("items-baseline gap-2"):
                ui.label(F.n(n)).classes("sr-op-stat-num")
                ui.label(f"/ {F.n(lp['with_pack'])} từ khóa có cửa hàng của mình trong top 3 Bản đồ "
                         f"({n / lp['with_pack'] * 100:.0f}%)".replace(".", ",")).classes("text-sm muted")
            with ui.element("div").classes("sr-lk-top"):
                for k in lp["keywords"][:10]:
                    with ui.element("div").classes("sr-lp-row"):
                        ui.label(k["keyword"]).classes("sr-lk-k")
                        if k["own_pos"]:
                            b = LP.branch_label(locs, k["own_location"])
                            T.pill(ui, f"#{k['own_pos']}" + (f" · {b}" if b else ""), "green")
                        else:
                            T.pill(ui, "Không có", "grey")
                        others = [p["title"] for p in k["pack"] if not p.get("paid")][:3]
                        ui.label(" · ".join(others)).classes("text-xs muted ellipsis sr-lp-shops")
            if len(lp["keywords"]) > 10:
                ui.label(f"Và {F.n(len(lp['keywords']) - 10)} từ khóa khác").classes("text-xs muted")
            if lp["rivals"]:
                ui.label("Đối thủ hay có mặt").classes("text-xs muted q-mt-sm")
                with ui.element("div").classes("sr-lk-top"):
                    for g in lp["rivals"][:5]:
                        with ui.element("div").classes("sr-lk-row"):
                            ui.label(g["title"]).classes("sr-lk-k")
                            ui.label(f"{F.n(g['n'])} từ khóa").classes("num text-sm")
                            ui.label(f"{g['rating']:.1f}★ ({F.n(g['votes'] or 0)})".replace(".", ",")
                                     if g.get("rating") else "").classes("num text-xs muted")

    def make_xlsx(locs, names, last) -> bytes:
        from . import local_export as LX
        with connect() as c:
            return LX.xlsx(c, cfg, locs, names)

    body()


def _scopes(cfg) -> list[str]:
    """Quyền của token Google hiện tại (không gọi mạng)."""
    from google.oauth2.credentials import Credentials
    try:
        return list(Credentials.from_authorized_user_file(str(cfg.token_path)).scopes or [])
    except (ValueError, OSError):
        return []


async def post_loop(base) -> None:
    """Bài đăng GBP đã lên lịch: mỗi 2 phút xem dự án nào có bài tới giờ thì đăng (đăng bù khi máy vừa bật lại)."""
    import asyncio
    import traceback
    from contextlib import closing

    from nicegui import run

    from . import auth
    from . import db
    from . import gbp_posts as GP
    from . import projects as PJ
    await asyncio.sleep(60)
    while True:
        try:
            with closing(db.connect(base.db_path)) as c:
                projects = PJ.list_projects(c)
            for p in projects:
                cfg = PJ.config_for(base, p)

                def work(cfg=cfg):
                    with closing(db.connect(cfg.db_path)) as c:
                        ids = GP.due(c)
                        if not ids:
                            return 0
                        creds = auth.get_credentials(cfg, need=(auth.BUSINESS_SCOPE,))
                        client, locs = GP.Client(creds), G.linked(c)
                        for pid in ids:
                            try:
                                GP.publish(c, pid, locs, client, G.explain)
                            except Exception as e:  # noqa: BLE001  (bài lỗi: ghi lỗi, không chặn bài khác)
                                GP.mark_failed(c, pid, G.explain(e))
                        return len(ids)
                await run.io_bound(work)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        await asyncio.sleep(120)


# ---------------------------------------------------------------- việc nền trả lời đánh giá (một việc mỗi dự án)
import itertools as _it

JOBS: dict[str, dict] = {}  # file dữ liệu dự án -> việc đang chạy / vừa xong (xem start_job trong trang)
_JOB_IDS = _it.count(1)


async def _run_job(job: dict, its: list[dict], cfg, user, titles: dict, voice: dict, locs: list) -> None:
    """Chạy lần lượt từng câu trong luồng nền: gửi lên Google Maps (ghi đã trả lời).
    Cập nhật job để màn hình (hộp / chip góc) đọc tiến độ; bấm Dừng thì dừng sau câu đang làm."""
    from contextlib import closing

    from nicegui import run

    from . import auth
    from . import db
    from . import gbp_reviews as GR
    try:
        client = None
        by_loc = {x["name"]: x for x in locs}
        for r in its:
            if job["stop"]:
                job["stopped"] = True
                break
            k = (r["location"], r["id"])
            job["current"] = f"{r.get('author') or 'khách'} ({r.get('rating') or 0}★)"
            job["status"][k] = "Đang gửi…"
            loc = by_loc.get(r["location"])

            def send(r=r, loc=loc):
                nonlocal client
                if client is None:
                    client = GR.Client(auth.get_credentials(cfg, need=(auth.BUSINESS_SCOPE,)))
                client.reply(loc, r["id"], r["text"])
                with closing(db.connect(cfg.db_path)) as c:
                    GR.mark_replied(c, r["location"], r["id"], r["text"])
            try:
                if not loc:
                    raise RuntimeError("Chi nhánh không còn gắn với dự án")
                await run.io_bound(send)
                job["status"][k] = "✓ Đã gửi lên Google Maps"
                job["ok"] += 1
            except Exception as e:  # noqa: BLE001
                job["status"][k] = f"✗ Chưa gửi được: {G.explain(e)[:120]}"
                job["errors"] += 1
            job["done"] += 1
    finally:
        job["running"] = False
        job["finished"] = True
        job["current"] = ""
