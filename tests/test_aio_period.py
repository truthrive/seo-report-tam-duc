"""Kỳ của số AI Search Console (/aio, /ai khách): theo ngày đầu / cuối thật của file AI, biểu đồ theo periods.axis."""
import sqlite3
import unittest
from datetime import date, timedelta

from seo_report import ai_gsc_import as G
from seo_report import periods as PD
from seo_report import web_period as WP

SITE = "https://example.vn/"


def _db(first: date, last: date, deleted: bool = False) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    G.init(con)
    con.execute("INSERT INTO gsc_ai_imports VALUES (1, ?, '2026-12-01', 't', 'x.zip', 'text', ?, ?, '{}', '{}', ?)",
                (SITE, first.isoformat(), last.isoformat(), "2026-12-02" if deleted else None))
    d = first
    while d <= last:
        con.execute("INSERT INTO gsc_ai_daily (import_id, date, impressions, clicks) VALUES (1, ?, 100, 2)",
                    (d.isoformat(),))
        d += timedelta(days=1)
    return con


class BoundsTest(unittest.TestCase):
    def test_bounds(self):
        con = _db(date(2026, 11, 4), date(2026, 11, 29))
        self.assertEqual(G.bounds(con, SITE), (date(2026, 11, 4), date(2026, 11, 29)))
        self.assertIsNone(G.bounds(_db(date(2026, 11, 4), date(2026, 11, 29), deleted=True), SITE))






class ChartTest(unittest.TestCase):

    def test_week_axis_starts_at_period_start(self):
        ax = PD.axis((date(2026, 6, 3), date(2026, 11, 30)))  # thứ Tư
        self.assertEqual(ax["grain"], "week")
        self.assertEqual(ax["cur"][0][0], date(2026, 6, 3))  # không ghi ngày thứ Hai trước kỳ
        self.assertTrue(ax["partial"][0])


if __name__ == "__main__":
    unittest.main()
