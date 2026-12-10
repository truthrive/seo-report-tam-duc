"""Nút tắt của trang (page_rail.js): cột icon dọc ở mép phải (màn rộng) / nút tròn nổi mở danh sách (màn hẹp).
Trang nhiều tab: dẫn tới các tab (mode "nav"). Trang dài kiểu Tổng quan: dẫn tới các khối (mode "scroll")."""
from nicegui import ui

# icon cho tab chưa có trong SUB_ICONS của menu (tab đầu thường là "Tổng quan")
LABEL_ICONS = {"Tổng quan": "space_dashboard", "Keyword Forecast": "query_stats", "Ưu tiên": "bolt", "Việc nên làm": "build",
               "Checklist": "checklist", "Cần xử lý": "build", "Việc nên làm": "build", "Theo dõi": "track_changes"}
MIN_ITEMS = 2


class PageRail(ui.element, component="page_rail.js"):
    def __init__(self, items: list[dict], mode: str = "nav", label: str = "Đi tới") -> None:
        """items: [{label, icon?, href}] (nav) hoặc [{label, icon?, target}] (scroll: id phần tử trên trang)."""
        super().__init__()
        self._props["items"] = items
        self._props["mode"] = mode
        self._props["label"] = label


def tab_items(tabs: list[tuple[str, str]], icons: dict[str, str]) -> list[dict]:
    """[(tên tab, địa chỉ)] → mục của cột: icon theo địa chỉ, rồi theo tên; không có thì hiện chữ cái đầu."""
    return [{"label": t, "href": h, "icon": icons.get(h) or LABEL_ICONS.get(t) or ""} for t, h in tabs]


def tabs_rail(tabs: list[tuple[str, str]], icons: dict[str, str], page: str) -> PageRail | None:
    if len(tabs) < MIN_ITEMS:
        return None
    return PageRail(tab_items(tabs, icons), "nav", f"Các tab của {page}")
