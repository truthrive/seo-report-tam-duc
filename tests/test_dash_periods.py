"""Tổng quan theo kỳ dài / kỳ so sánh tự chọn: gộp điểm biểu đồ, dời kỳ cho nguồn trễ hơn GSC, Local SEO theo kỳ."""
import json
import sqlite3
import unittest
from datetime import date, timedelta

from seo_report import dash_extra as X
from seo_report import dash_widgets as W
from seo_report import periods as PD
from seo_report.web_dashboard import fill_days, series


class SeriesTest(unittest.TestCase):
    def test_twelve_months_grouped_by_month_with_gap_before_first_day(self):
        cur = (date(2025, 12, 1), date(2026, 11, 30))
        prev = PD.compare(cur, "prev", "m12")
        first = date(2025, 7, 6)
        daily = {}
        d = first
        while d <= cur[1]:
            daily[d] = (10, 100)
            d += timedelta(days=1)
        ax = PD.axis(cur, prev)
        self.assertEqual(ax["grain"], "month")
        now, before = series(fill_days(daily, prev[0], cur[1], (0, 0)), ax, 0)
        self.assertEqual(len(now), 12)
        self.assertEqual(now[0], 310)                    # tháng 12/2025: 31 ngày × 10
        self.assertIsNone(before[0])                     # 12/2024: chưa có số GSC → khoảng trống, không phải 0
        self.assertEqual(before[7], 260)                 # 07/2025: từ 06/07 (26 ngày)
        self.assertTrue(all("/" in t for t in ax["prev_tips"]))
        self.assertTrue(PD.thin_note(cur, prev, first))  # kỳ so sánh thiếu số: ẩn % thay đổi

    def test_short_period_unchanged_one_point_per_day(self):
        cur = (date(2026, 11, 4), date(2026, 12, 1))
        prev = PD.compare(cur, "prev", "d28")
        daily = {cur[0] + timedelta(days=k): (k, 1) for k in range(28)}
        daily.update({prev[0] + timedelta(days=k): (1, 1) for k in range(28)})
        ax = PD.axis(cur, prev)
        now, before = series(fill_days(daily, prev[0], cur[1], (0, 0)), ax, 0)
        self.assertEqual(now, list(range(28)))
        self.assertEqual(before, [1] * 28)
        self.assertEqual(PD.thin_note(cur, prev, prev[0]), "")

    def test_missing_days_after_first_are_zero(self):
        out = fill_days({date(2026, 1, 3): 5}, date(2026, 1, 1), date(2026, 1, 5))
        self.assertNotIn(date(2026, 1, 1), out)
        self.assertEqual(out[date(2026, 1, 4)], 0)


class FitPeriodTest(unittest.TestCase):
    def test_days_code_shifts_both_periods(self):
        cur = (date(2026, 11, 4), date(2026, 12, 1))
        prev = PD.compare(cur, "prev", "d28")
        c2, p2 = X.fit_period(cur, prev, "d28", "prev", date(2026, 11, 28))
        self.assertEqual(c2, (date(2026, 11, 1), date(2026, 11, 28)))
        self.assertEqual(p2, (date(2026, 10, 4), date(2026, 10, 31)))

    def test_yoy_kept_and_custom_compare_kept(self):
        cur = (date(2025, 12, 1), date(2026, 11, 30))
        c2, p2 = X.fit_period(cur, PD.compare(cur, "yoy", "m12"), "m12", "yoy", date(2026, 11, 27))
        self.assertEqual(c2, (date(2025, 12, 1), date(2026, 11, 27)))
        self.assertEqual(p2, (date(2024, 12, 1), date(2025, 11, 27)))
        custom = (date(2024, 1, 1), date(2024, 6, 30))
        self.assertEqual(X.fit_period(cur, custom, "m12", PD.range_code(custom), date(2026, 11, 27))[1], custom)

    def test_inside_data_untouched(self):
        cur, prev = (date(2026, 1, 1), date(2026, 1, 31)), (date(2025, 12, 1), date(2025, 12, 31))
        self.assertEqual(X.fit_period(cur, prev, "r:x", "prev", date(2026, 2, 1)), (cur, prev))


class LocalTest(unittest.TestCase):
    def setUp(self):
        from seo_report import gbp as G
        self.con = sqlite3.connect(":memory:")
        G.ensure_tables(self.con)
        self.con.execute("INSERT INTO gbp_locations (name, title, linked) VALUES ('locations/1', 'A', 1)")
        d = date(2026, 10, 1)
        while d <= date(2026, 11, 28):
            self.con.execute("INSERT INTO gbp_daily VALUES ('locations/1', ?, 'BUSINESS_IMPRESSIONS_MOBILE_MAPS', 10)",
                             (d.isoformat(),))
            self.con.execute("INSERT INTO gbp_daily VALUES ('locations/1', ?, 'CALL_CLICKS', 1)", (d.isoformat(),))
            d += timedelta(days=1)

    def test_uses_chosen_period_and_flags_thin_compare(self):
        cur = (date(2026, 11, 1), date(2026, 11, 30))
        prev = (date(2026, 9, 1), date(2026, 9, 30))   # trước ngày đầu có số GBP
        out = X.local(self.con, cur, prev, "r:2026-11-01:2026-11-30", PD.range_code(prev))
        self.assertEqual(out["cur"][1], date(2026, 11, 28))  # cắt ở ngày cuối có số đủ
        self.assertEqual(out["now"]["CALL_CLICKS"], 28)
        self.assertEqual(out["prev_range"], prev)
        self.assertEqual(out["note"], "Kỳ so sánh chưa có số")

    def test_prev_compare_fair(self):
        cur = (date(2026, 11, 1), date(2026, 11, 14))
        out = X.local(self.con, cur, PD.compare(cur, "prev", "r:x"), "r:x", "prev")
        self.assertEqual(out["note"], "")
        self.assertEqual(out["prev"]["CALL_CLICKS"], 14)


class TipTest(unittest.TestCase):
    def test_tooltip_uses_full_labels(self):
        js = W._tip_js(["T12", "T1"], ["Tháng 12/2025", "Tháng 01/2026"], ["Tháng 12/2024", ""])
        self.assertIn(json.dumps(["Tháng 12/2025", "Tháng 01/2026"], ensure_ascii=False), js)
        self.assertIn("Tháng 12/2024", js)
        self.assertIn("p.axisValue", W._tip_js(["a"], None, ["b"]))


if __name__ == "__main__":
    unittest.main()
