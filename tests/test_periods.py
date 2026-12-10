import unittest
from datetime import date

from seo_report import periods as P
from seo_report import report as RP


class PeriodsTest(unittest.TestCase):
    END = date(2026, 11, 28)

    def test_resolve_codes(self):
        self.assertEqual(P.resolve("d28", self.END), (date(2026, 11, 1), self.END))
        self.assertEqual(P.resolve("m3", self.END), (date(2026, 8, 1), date(2026, 10, 31)))
        self.assertEqual(P.resolve("q:2026-07-01", self.END), (date(2026, 7, 1), date(2026, 9, 30)))
        self.assertEqual(P.resolve("r:2026-10-13:2026-12-05", self.END), (date(2026, 10, 13), self.END))  # cắt tới ngày có số
        self.assertEqual(P.resolve("m16", self.END, earliest=date(2026, 1, 15))[0], date(2026, 1, 15))
        for bad in ("", "x", "r:2026-11-05:2026-11-01", "q:2026-08-01", "r:abc"):
            self.assertIsNone(P.resolve(bad, self.END), bad)

    def test_quarters_are_full(self):
        self.assertEqual(P.quarters(self.END, 2), [(date(2026, 7, 1), date(2026, 9, 30)),
                                                   (date(2026, 4, 1), date(2026, 6, 30))])
        self.assertEqual(P.quarters(date(2026, 1, 10), 1), [(date(2025, 10, 1), date(2025, 12, 31))])

    def test_compare(self):
        cur = (date(2026, 10, 1), date(2026, 10, 10))
        self.assertEqual(P.compare(cur, "prev"), (date(2026, 9, 21), date(2026, 9, 30)))
        self.assertEqual(P.compare(cur, "yoy"), (date(2025, 10, 1), date(2025, 10, 10)))
        self.assertEqual(P.compare(cur, "r:2026-01-01:2026-01-31"), (date(2026, 1, 1), date(2026, 1, 31)))
        self.assertEqual(P.compare((date(2028, 2, 29), date(2028, 3, 5)), "yoy")[0], date(2027, 2, 28))
        # quý / N tháng: kỳ trước lùi theo tháng, không theo số ngày
        q3 = (date(2026, 7, 1), date(2026, 9, 30))
        self.assertEqual(P.compare(q3, "prev", "q:2026-07-01"), (date(2026, 4, 1), date(2026, 6, 30)))
        self.assertEqual(P.compare((date(2026, 1, 1), date(2026, 3, 31)), "prev", "m3"),
                         (date(2025, 10, 1), date(2025, 12, 31)))

    def test_report_compare_period_custom_and_range(self):
        wk = (date(2026, 11, 16), date(2026, 11, 22))
        dflt = (date(2026, 11, 9), date(2026, 11, 15))
        self.assertEqual(RP.compare_period("week", wk, dflt, "r:2026-10-01:2026-10-07"),
                         (date(2026, 10, 1), date(2026, 10, 7)))
        self.assertEqual(RP.compare_period("week", wk, dflt, "prev"), dflt)
        rng = (date(2026, 10, 13), date(2026, 11, 28))
        self.assertEqual(RP.compare_period("range", rng, (date(1, 1, 1), date(1, 1, 1)), "yoy"),
                         (date(2025, 10, 13), date(2025, 11, 28)))
        self.assertEqual(RP.period_text("range", rng), "kỳ 13/10 – 28/11/2026")
        self.assertEqual(P.code_label("q:2026-07-01", (date(2026, 7, 1), date(2026, 9, 30))), "Quý 3/2026")


class InlinePickerTest(unittest.TestCase):
    """Phần không giao diện của thanh chọn kỳ trong trang (Nguồn traffic, Local SEO, Merchant, Bing, AI)."""

    def test_window_defaults_and_months(self):
        from seo_report import web_period as WP
        ctx = WP.source_ctx(date(2026, 11, 29))
        self.assertEqual(WP.window(ctx, None, None),
                         ("d28", (date(2026, 11, 2), date(2026, 11, 29)), (date(2026, 10, 5), date(2026, 11, 1))))
        self.assertEqual(WP.window(ctx, "mo:2026-10-01", "prev")[1:],
                         ((date(2026, 10, 1), date(2026, 10, 31)), (date(2026, 9, 1), date(2026, 9, 30))))
        self.assertEqual(WP.window(ctx, "mo:2026-10-01", "yoy")[2], (date(2025, 10, 1), date(2025, 10, 31)))
        self.assertEqual(WP.window(ctx, "x", "prev")[0], "d28")  # mã hỏng: về mặc định
        opts = WP.day_options(ctx, "d28", "prev", quick=(28, ("m12", "12 tháng")))
        self.assertEqual(opts["quick"], [("d28", "28 ngày"), ("m12", "12 tháng")])
        self.assertEqual([r[1] for r in opts["rows"]], ["days", "months", "mo", "r"])



class HelpersTest(unittest.TestCase):
    def test_partial_quarter_compares_same_days(self):
        from datetime import date as D
        self.assertEqual(P.compare((D(2026, 10, 1), D(2026, 12, 3)), "prev", "q:2026-10-01"),
                         (D(2026, 7, 1), D(2026, 9, 2)))
        self.assertEqual(P.compare((D(2026, 7, 1), D(2026, 9, 30)), "prev", "q:2026-07-01"),
                         (D(2026, 4, 1), D(2026, 6, 30)))

    def test_thin_note(self):
        from datetime import date as D
        cur, prev = (D(2025, 12, 1), D(2026, 11, 30)), (D(2024, 12, 1), D(2025, 11, 30))
        self.assertEqual(P.thin_note(cur, prev, D(2025, 7, 6)), "Kỳ so sánh chỉ có số 148/365 ngày")
        self.assertEqual(P.thin_note(cur, prev, D(2020, 1, 1)), "")
        self.assertEqual(P.thin_note(cur, prev, D(2026, 1, 1)), "Kỳ so sánh chưa có số")
        self.assertEqual(P.thin_note(cur, prev), "")
        self.assertEqual(P.thin_note(cur, prev, cur_days=365, prev_days=300), "Kỳ so sánh chỉ có số 300/365 ngày")
        self.assertEqual(P.thin_note(cur, prev, cur_days=200, prev_days=200), "")  # hai kỳ thiếu như nhau
        self.assertEqual(P.thin_note(cur, prev, cur_days=134, prev_days=365), "Kỳ này chỉ có số 134/365 ngày")

    def test_cmp_name(self):
        from datetime import date as D
        self.assertEqual(P.cmp_name("prev"), "Kỳ trước")
        self.assertEqual(P.cmp_name("yoy"), "Cùng kỳ năm trước")
        self.assertEqual(P.cmp_name("r:2026-01-01:2026-01-31", (D(2026, 1, 1), D(2026, 1, 31))).count("01"), 3)

    def test_axis_grain_and_labels(self):
        from datetime import date as D
        a = P.axis((D(2026, 11, 4), D(2026, 12, 1)), (D(2026, 10, 7), D(2026, 11, 3)))
        self.assertEqual((a["grain"], len(a["labels"]), a["labels"][0]), ("day", 28, "04/11"))
        self.assertEqual((a["tips"][0], a["prev_tips"][0]), ("04/11/2026", "07/10/2026"))
        a = P.axis((D(2026, 6, 1), D(2026, 11, 30)))
        self.assertEqual(a["grain"], "week")
        self.assertEqual(a["cur"][0], (D(2026, 6, 1), D(2026, 6, 7)))
        self.assertTrue(a["partial"][-1])  # 30/11 là thứ Hai: tuần cuối chỉ 1 ngày
        a = P.axis((D(2025, 12, 1), D(2026, 11, 30)), (D(2024, 12, 1), D(2025, 11, 30)))
        self.assertEqual((a["grain"], len(a["cur"]), a["labels"][0], a["prev_tips"][0]),
                         ("month", 12, "12/2025", "Tháng 12/2024"))
        a = P.axis((D(2026, 9, 1), D(2026, 11, 30)), (D(2026, 6, 1), D(2026, 8, 31)))
        self.assertEqual(len(a["prev"]), len(a["cur"]))  # 91 vs 92 ngày: cùng số điểm

    def test_group(self):
        from datetime import date as D
        rs = [(D(2026, 1, 1), D(2026, 1, 7)), (D(2026, 1, 8), D(2026, 1, 14)), None]
        daily = {D(2026, 1, 2): 3, D(2026, 1, 5): 4, D(2026, 1, 9): None}
        self.assertEqual(P.group(daily, rs), [7, None, None])

if __name__ == "__main__":
    unittest.main()
