"""Kỳ đang chọn trên trang Local SEO / Merchant: chi nhánh, đánh giá, biểu đồ theo kỳ (không còn "N ngày gần nhất")."""
import sqlite3
import unittest
from datetime import date, timedelta

from seo_report import gbp as G
from seo_report import gbp_reviews as GR
from seo_report import local_branches as LB
from seo_report import periods as PD

TODAY = date(2026, 12, 4)


def add_review(con, loc, rid, rating, created):
    con.execute("INSERT INTO gbp_reviews VALUES (?, ?, 'A', ?, 'x', ?, ?, NULL, NULL, 'x')",
                (loc, rid, rating, created, created))


def add_day(con, loc, d, views, calls=1):
    con.execute("INSERT INTO gbp_daily VALUES (?, ?, 'BUSINESS_IMPRESSIONS_MOBILE_MAPS', ?)", (loc, d.isoformat(), views))
    con.execute("INSERT INTO gbp_daily VALUES (?, ?, 'CALL_CLICKS', ?)", (loc, d.isoformat(), calls))


class LocalPeriodTest(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        G.ensure_tables(self.con)
        GR.ensure_tables(self.con)
        self.locs = [{"name": "L1", "title": "Shop - A"}, {"name": "L2", "title": "Shop - B"}]
        d = date(2026, 10, 1)
        while d <= date(2026, 11, 30):
            add_day(self.con, "L1", d, 10)
            add_day(self.con, "L2", d, 20)
            d += timedelta(days=1)
        add_review(self.con, "L1", "1", 1, "2026-10-15T03:00:00Z")
        add_review(self.con, "L1", "2", 5, "2026-10-31T18:30:00Z")  # 01/11 giờ Việt Nam
        add_review(self.con, "L1", "3", 2, "2026-11-20T00:00:00Z")
        add_review(self.con, "L1", "4", 2, "2026-12-02T00:00:00Z")  # sau ngày cuối kỳ

    def test_vn_day(self):
        self.assertEqual(LB.vn_day("2026-10-31T18:30:00Z"), "2026-11-01")
        self.assertEqual(LB.vn_day("2026-10-31T10:00:00Z"), "2026-10-31")
        self.assertEqual(LB.vn_day("2026-10-31"), "2026-10-31")
        self.assertEqual(LB.vn_day(None), "")

    def test_first_day(self):
        self.assertEqual(G.first_day(self.con, ["L1"]), "2026-10-01")
        self.assertIsNone(G.first_day(self.con, ["L9"]))

    def test_compare_uses_picked_period(self):
        cur, prev = (date(2026, 11, 1), date(2026, 11, 30)), (date(2026, 10, 1), date(2026, 10, 31))
        out = LB.compare(self.con, self.locs, "https://x.vn/", period=cur, prev=prev, today=TODAY)
        r1 = next(r for r in out["rows"] if r["name"] == "L1")
        self.assertEqual((r1["views"], r1["views_prev"]), (300, 310))
        self.assertEqual(r1["reviews"]["total"], 2)  # 01/11 (giờ VN) + 20/11; 02/12 ngoài kỳ
        self.assertEqual(r1["reviews_prev"]["total"], 1)
        self.assertEqual(out["perf_period"], cur)
        self.assertEqual(out["review_period"], cur)
        self.assertEqual(r1["life"]["total"], 4)

    def test_compare_days_still_works(self):
        out = LB.compare(self.con, self.locs, "https://x.vn/", 28, today=TODAY)
        self.assertEqual(out["review_period"], (TODAY - timedelta(days=27), TODAY))

    def test_month_matrix_period(self):
        m = LB.month_matrix(self.con, self.locs, period=(date(2026, 6, 1), date(2026, 11, 25)))
        self.assertEqual((m["months"][0], m["months"][-1]), ("2026-06", "2026-11"))
        nov = m["rows"][0]["cells"][-1]
        self.assertEqual(nov["total"], 2)
        short = LB.month_matrix(self.con, self.locs, period=(date(2026, 11, 3), date(2026, 11, 30)))
        self.assertEqual(short["months"], ["2026-09", "2026-10", "2026-11"])  # kỳ ngắn: 3 tháng tới tháng cuối kỳ
        self.assertEqual(short["rows"][0]["cells"][-1]["total"], 2)  # vẫn không tính sau 30/11

    def test_recent_low_period(self):
        lows = LB.recent_low(self.con, "L1", period=(date(2026, 11, 1), date(2026, 11, 30)))
        self.assertEqual([r["id"] for r in lows], ["3"])

    def test_series_marks_partial(self):
        s = G.series(self.con, ["L1"], date(2026, 10, 15), date(2026, 11, 30), "month")
        self.assertEqual([(x["period"], x["partial"], x["start"]) for x in s],
                         [("2026-10", True, "2026-10-15"), ("2026-11", False, "2026-11-01")])
        w = G.series(self.con, ["L1"], date(2026, 11, 4), date(2026, 11, 16), "week")
        self.assertEqual([x["partial"] for x in w], [True, False, True])

    def test_thin_comparison(self):
        first = date.fromisoformat(G.first_day(self.con, ["L1"]))
        cur = (date(2026, 11, 1), date(2026, 11, 30))
        self.assertTrue(PD.thin_note(cur, (date(2026, 9, 2), date(2026, 10, 1)), first))  # 1/30 ngày có số
        self.assertEqual(PD.thin_note(cur, (date(2026, 10, 1), date(2026, 10, 30)), first), "")




if __name__ == "__main__":
    unittest.main()
