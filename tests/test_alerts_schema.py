import json
import sqlite3
import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from seo_report import gsc_types as GT
from seo_report import notices as N

LD = """<html><head><title>Kính</title><script type="application/ld+json">{"@context":"https://schema.org",
"@graph":[{"@type":"Product","name":"Gọng A","image":"a.jpg","sku":"A1","offers":{"@type":"Offer","price":"0",
"priceCurrency":"VND"}}]}</script></head><body><h1>Gọng A</h1></body></html>"""
OK = LD.replace('"price":"0"', '"price":"416000","availability":"https://schema.org/InStock"').replace(
    '"sku":"A1"', '"sku":"A1","brand":{"@type":"Brand","name":"X"},"aggregateRating":{"ratingValue":4.8,"reviewCount":9}')




class AlertsTest(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        GT.ensure_tables(self.con)
        self.cfg = SimpleNamespace(site_url="s")

    def test_hourly_drop_and_rich_drop(self):
        base = datetime(2026, 11, 10, 0, tzinfo=timezone.utc)
        rows = []
        for h in range(48):
            t = (base + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00")
            rows.append(("s", t, 10 if h < 24 else 4, 100, None, "x"))
        self.con.executemany("INSERT INTO gsc_hourly VALUES (?, ?, ?, ?, ?, ?)", rows)
        self.con.executemany("INSERT INTO gsc_appearance VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
            ("s", "now", "PRODUCT_SNIPPETS", 60, 1000, 5, "a", "2026-11-09"),
            ("s", "prev", "PRODUCT_SNIPPETS", 100, 1000, 5, "b", "c")])
        got = N._traffic(self.con, self.cfg)
        self.assertEqual([n["kind"] for n in got], ["traffic", "traffic"])
        self.assertIn("60%", got[0]["title"])  # 96 so với 240 click
        self.assertIn("40%", got[1]["title"])

    def test_no_alert_small_site(self):
        base = datetime(2026, 11, 10, 0, tzinfo=timezone.utc)
        self.con.executemany("INSERT INTO gsc_hourly VALUES (?, ?, ?, ?, ?, ?)", [
            ("s", (base + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00"), 1 if h < 24 else 0, 5, None, "x")
            for h in range(48)])
        self.assertEqual(N._traffic(self.con, self.cfg), [])  # 24 click: dưới ngưỡng tối thiểu

    def test_low_reviews(self):
        from seo_report import gbp_reviews as GR
        GR.ensure_tables(self.con)
        today = date(2026, 11, 13)
        self.con.executemany("INSERT INTO gbp_reviews VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            ("l", "r1", "An", 2, "Chậm", "2026-11-01T00:00:00Z", None, None, None, "x"),
            ("l", "r2", "Bình", 5, "Tốt", "2026-11-02T00:00:00Z", None, None, None, "x"),
            ("l", "r3", "Chi", 1, "Tệ", "2026-11-03T00:00:00Z", None, "Xin lỗi", None, "x"),
            ("l", "r4", "Dũng", 3, "Cũ", "2026-08-01T00:00:00Z", None, None, None, "x")])
        self.assertEqual([n["key"] for n in N._local(self.con, today)], ["review:r1"])



class PopupTest(unittest.TestCase):
    def test_once_per_day_only_important_unseen(self):
        con = sqlite3.connect(":memory:")
        items = [{"key": "a", "level": "high", "seen": False}, {"key": "b", "level": "info", "seen": False},
                 {"key": "c", "level": "medium", "seen": True}]
        self.assertEqual([n["key"] for n in N.popup_items(con, "u", items, "2026-11-13")], ["a"])
        self.assertEqual(N.popup_items(con, "u", items, "2026-11-13"), [])  # đã hiện hôm nay
        self.assertEqual(len(N.popup_items(con, "v", items, "2026-11-13")), 1)  # người khác vẫn hiện
        self.assertEqual(N.popup_items(con, "w", [items[1]], "2026-11-13"), [])  # không có gì đáng báo
        self.assertEqual(len(N.popup_items(con, "w", items, "2026-11-13")), 1)  # chưa ghi nhận nên vẫn hiện được
