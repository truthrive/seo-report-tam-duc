"""Màn Traffic từ AI (/ai, số GA4): địa chỉ trang giữ bộ lọc, biểu đồ theo periods.axis, chỉ còn các tab GA4."""
import unittest
from datetime import date, timedelta

from seo_report import access as A
from seo_report import periods as PD
from seo_report import web_ai as WA


class ParamsTest(unittest.TestCase):
    def test_url_params_roundtrip(self):
        today = date(2026, 10, 30)
        st = WA.state_from_params({"preset": "custom", "from": "2026-09-01", "to": "2026-09-30",
                                   "source": "GEMINI", "tab": "nguon"}, today)
        self.assertEqual((st["start"], st["end"], st["compare"], st["source"], st["tab"]),
                         (date(2026, 9, 1), date(2026, 9, 30), (date(2026, 8, 2), date(2026, 8, 31)), "GEMINI",
                          "Nguồn AI"))
        self.assertEqual(WA.params_from_state(st, st["tab"]), {"p": "r:2026-09-01:2026-09-30", "source": "GEMINI",
                                                               "tab": "nguon"})
        bad = WA.state_from_params({"tab": "co-hoi"}, today)  # tab đã bỏ: mở Tổng quan
        self.assertEqual(bad["tab"], "Tổng quan")

    def test_only_ga4_tabs(self):
        self.assertEqual(set(WA.TAB_SLUGS.values()), {"Tổng quan", "Nguồn AI", "Trang đích"})

    def test_guest_can_open(self):
        self.assertIn("/ai", A.CLIENT_PAGES)


class ChartTest(unittest.TestCase):
    def test_trend_daily_and_month_axis(self):
        start, end = date(2025, 8, 15), date(2026, 11, 30)
        days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        tr = {"data": {"interval": "day", "series": ["AI Assistants"],
                       "points": [{"date": f"{d:%Y%m%d}", "AI Assistants": 1} for d in days]}}
        daily, _ = WA.trend_daily(tr)
        ax = PD.axis((start, end))
        vals = PD.group(daily["AI Assistants"], ax["cur"])
        self.assertEqual((vals[0], vals[1], len(vals)), (17, 30, 16))
        cfg = WA._cat_chart(ax, [{"name": "AI", "type": "bar", "data": vals, "itemStyle": {"color": "#000"}}])
        self.assertEqual(cfg["xAxis"]["data"][0], "08/2025")


if __name__ == "__main__":
    unittest.main()
