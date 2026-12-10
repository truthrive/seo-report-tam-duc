import unittest
from types import SimpleNamespace
from datetime import date

from seo_report import md_html as M
from seo_report import report_pdf as RPDF
from seo_report.report import Kpi

class MarkdownTest(unittest.TestCase):
    def test_escape_and_blocks(self):
        h = M.to_html("## Mục\n\n- **đậm** <script>x</script>\n\n| A | B |\n|---|---:|\n| 1 | 2 |", shift=1)
        self.assertIn("<h3>Mục</h3>", h)
        self.assertIn("<b>đậm</b>", h)
        self.assertNotIn("<script>", h)
        self.assertIn('<td style="text-align:right">2</td>', h)


class HtmlTest(unittest.TestCase):
    def rep(self):
        return SimpleNamespace(site_kpi=Kpi(120, 4000, 5.0), site_prev=Kpi(100, 3800, 5.2), trend=[], by_type=[],
                               top_queries=[], note="Ghi chú **tháng**", plan="", data_until=date(2026, 10, 31),
                               kind="month", compare="prev", thin="", week=(date(2026, 10, 1), date(2026, 10, 31)),
                               prev_week=(date(2026, 9, 1), date(2026, 9, 30)))

    def data(self):
        okr = {"cycle": "OKR", "counts": {"done": 1}, "total": 2, "late": [], "waiting": [], "objectives": [],
               "period": {"done": [{"code": "O1.01", "title": "Việc A", "start": "2026-10-01", "end": "2026-10-10",
                                    "pic": "VENDOR X", "status": "done"}], "next": []}}
        return {"rep": self.rep(), "cur": (date(2026, 10, 1), date(2026, 10, 31)),
                "prev": (date(2026, 9, 1), date(2026, 9, 30)), "okr": okr,
                "rank": {"error": "x"}, "tech": None, "ga4": None}

    def test_internal_vs_client(self):
        internal = RPDF.build_html(self.data(), "Shop", "https://shop.vn/", "internal")
        client = RPDF.build_html(self.data(), "Shop", "https://shop.vn/", "client")
        self.assertIn("VENDOR X", internal)
        self.assertNotIn("VENDOR X", client)
        self.assertIn("BẢN GỬI KHÁCH HÀNG", client)
        self.assertIn("▲ 20,0%", internal)  # 100 → 120 click
        self.assertIn("<b>tháng</b>", internal)

    def test_local_section(self):
        d = self.data()
        blk = {"total": 12, "avg": 4.8, "stars": {}, "low": 0, "low_share": 0}
        row = lambda s: {"short": s, "views": 500, "calls": 20, "directions": 30, "web": 10, "reviews": blk}
        d["local"] = {"now": {"views": 1000, "CALL_CLICKS": 40, "BUSINESS_DIRECTION_REQUESTS": 60},
                      "prev": {"views": 800, "CALL_CLICKS": 40, "BUSINESS_DIRECTION_REQUESTS": 50},
                      "rows": [row("Quận 1"), row("Quận 7")], "reviews": blk, "reviews_prev": {"total": 6},
                      "pack": {"with_pack": 10, "in_top3": 4},
                      "groups": {"gbp": {"pass": 15, "total": 18, "critical": 1, "should": 2, "check": 0},
                                 "ai": {"pass": 0, "total": 0, "critical": 0, "should": 0, "check": 0}},
                      "group_titles": {"gbp": "Hồ sơ Google Maps", "ai": "Tìm kiếm AI"},
                      "todos": [{"title": "Trả lời đánh giá thấp", "level": "high", "n": "2 chi nhánh", "detail": ""}]}
        internal = RPDF.build_html(d, "Shop", "https://shop.vn/", "internal")
        client = RPDF.build_html(d, "Shop", "https://shop.vn/", "client")
        self.assertIn("Local SEO", internal)
        self.assertIn("4/10", internal)          # top 3 Bản đồ
        self.assertIn("15/18", internal)         # nhóm tiêu chuẩn
        self.assertNotIn("Tìm kiếm AI", internal)  # nhóm chưa đo không in
        self.assertIn("Quận 7", internal)
        self.assertIn("Trả lời đánh giá thấp", internal)
        self.assertNotIn("Trả lời đánh giá thấp", client)  # việc nội bộ
        self.assertNotIn("Local SEO", RPDF.build_html(d, "Shop", "https://shop.vn/", "internal", ["gsc"]))

    def test_thin_compare_hides_gsc_change(self):
        d = self.data()
        d["rep"].thin = "Kỳ so sánh chỉ có số 21/30 ngày"
        h = RPDF.build_html(d, "Shop", "https://shop.vn/", "internal")
        self.assertNotIn("▲ 20,0%", h)
        self.assertIn("kỳ so sánh chỉ có số 21/30 ngày", h)

    def test_sections(self):
        h = RPDF.build_html(self.data(), "Shop", "https://shop.vn/", "internal", ["okr"])
        self.assertNotIn("Tóm tắt", h)
        self.assertNotIn("<h2>Nhận xét</h2>", h)
        self.assertIn("<h2>Công việc & OKR</h2>", h)

    def test_saved_sections(self):
        import sqlite3
        from seo_report.report import NOTES_SCHEMA
        con = sqlite3.connect(":memory:")
        con.executescript(NOTES_SCHEMA)
        self.assertEqual(RPDF.saved_sections(con, "s", "client"), RPDF.KEYS)  # chưa lưu: đủ mọi phần
        RPDF.save_sections(con, "s", "client", ["gsc", "summary", "lạ"], "u")
        self.assertEqual(RPDF.saved_sections(con, "s", "client"), ["summary", "gsc"])
        self.assertEqual(RPDF.saved_sections(con, "s", "internal"), RPDF.KEYS)  # mỗi bản nhớ riêng

    def test_filename(self):
        rep = SimpleNamespace(week=(date(2026, 10, 1), date(2026, 10, 31)))
        self.assertEqual(RPDF.filename(rep, "Tâm Đức", "client"), "Bao-cao-tong-hop_Tam-Duc_2026-10_khach-hang")


if __name__ == "__main__":
    unittest.main()
