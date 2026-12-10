"""Trang chi nhánh trên website: đọc schema / SĐT / địa chỉ, ghép với hồ sơ Google Maps, ba mục Đồng bộ thông tin;
dịch vụ, thuộc tính, ảnh của hồ sơ trong bảng tiêu chuẩn."""
import json
import sqlite3
import unittest
from datetime import date

from seo_report import gbp as G
from seo_report import gbp_reviews as GR
from seo_report import local_site as LSite
from seo_report import local_standard as LS

SITE = "https://x.vn/"
TODAY = date(2026, 12, 7)


class MapTest(unittest.TestCase):
    def test_map_embed_in_page_data(self):
        self.assertTrue(LSite.parse('<script>{"mapEmbedUrl":"https://www.google.com/maps/embed?pb=!1m18"}</script>')["map"])
        self.assertTrue(LSite.parse('<iframe src="https://maps.google.com/maps?q=x"></iframe>')["map"])
        self.assertFalse(LSite.parse('<a href="https://www.google.com/maps/dir/?api=1">Chỉ đường</a>')["map"])


def loc(name, phone, street, web, lat=10.80, lng=106.65, extra=None):
    data = {"phoneNumbers": {"primaryPhone": phone}, "storefrontAddress": {"addressLines": [street]},
            "websiteUri": web, "latlng": {"latitude": lat, "longitude": lng}, **(extra or {})}
    return {"name": name, "title": f"T - {name}", "data": data}


def page(shops=(), body=""):
    ld = "".join(f'<script type="application/ld+json">{json.dumps(s, ensure_ascii=False)}</script>' for s in shops)
    return f"<html><head>{ld}</head><body>{body}</body></html>"


def shop(type_, phone, street, lat=None, lng=None, name="Mắt Kính T"):
    o = {"@context": "https://schema.org", "@type": type_, "name": name, "telephone": phone,
         "address": {"@type": "PostalAddress", "streetAddress": street, "addressLocality": "TP HCM"}}
    if lat is not None:
        o["geo"] = {"@type": "GeoCoordinates", "latitude": lat, "longitude": lng}
    return o


class ParseTest(unittest.TestCase):
    def test_parse_shops_phones_tel_map(self):
        html = page([shop("Optician", "+84 28 3822 1234", "12 Lê Lợi", 10.8, 106.6),
                     {"@type": "Organization", "name": "T"}],
                    '<a href="tel:0901.000.111">Gọi</a> Hotline 0283 999 888 '
                    '<iframe src="https://www.google.com/maps/embed?pb=1"></iframe><script>var x="0909999999"</script>')
        p = LSite.parse(html)
        self.assertEqual([(s["type"], s["phone"], s["lat"]) for s in p["shops"]], [("Optician", "02838221234", 10.8)])
        self.assertTrue(LSite.has_phone(p["phones"], "0283999888"))
        self.assertTrue(LSite.has_phone(p["phones"], "0901000111"))
        self.assertFalse(LSite.has_phone(p["phones"], "0909999999"))  # số trong script bị bỏ
        self.assertTrue(p["tel"] and p["map"])

    def test_clean_url_and_street(self):
        self.assertEqual(LSite.clean_url("https://x.vn/q7?utm_source=google#a"), "https://x.vn/q7")
        self.assertEqual(LSite.street(loc("L", "", "Số 459 Trường Chinh", "")), "459truongchinh")


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.q1 = loc("L1", "0901 000 111", "12 Lê Lợi", "https://x.vn/?utm_source=gbp")
        self.q7 = loc("L2", "028 3999 888", "328 Nguyễn Thị Thập", "https://x.vn/")

    def scan(self, html_by_url):
        con = sqlite3.connect(":memory:")
        fetcher = lambda u: (200, u, html_by_url[u]) if u in html_by_url else (404, u, "")  # noqa: E731
        n = LSite.scan(con, SITE, [self.q1, self.q7], fetcher=fetcher, log=lambda *_: None)
        return n, LSite.pages(con)

    def test_branch_page_found_by_schema_phone_even_when_profile_points_home(self):
        site_pages = {"https://x.vn/": page(body="Trang chủ 0901 000 111"),
                      "https://x.vn/q7": page([shop("Optician", "0283999888", "328 Nguyễn Thị Thập", 10.80,
                                                    106.65)])}
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE urls (site TEXT, url TEXT, type TEXT)")
        from seo_report import urls as U
        con.execute("INSERT INTO urls VALUES (?, 'https://x.vn/q7', ?)", (SITE, U.STORE))
        fetcher = lambda u: (200, u, site_pages[u]) if u in site_pages else (404, u, "")  # noqa: E731
        LSite.scan(con, SITE, [self.q1, self.q7], fetcher=fetcher, log=lambda *_: None)
        ps = LSite.pages(con)
        self.assertEqual((ps["L2"]["url"], ps["L2"]["match"]), ("https://x.vn/q7", "schema"))
        self.assertEqual((ps["L1"]["url"], ps["L1"]["match"]), ("https://x.vn/", "html"))
        c = LSite.checks(self.q7, ps["L2"])
        self.assertEqual(c["entity.schema"][0], "pass")
        self.assertEqual(c["entity.nap"], ("pass", "Khớp SĐT, địa chỉ · /q7"))
        self.assertEqual(c["entity.geo"], ("pass", "Lệch 0 m"))
        c1 = LSite.checks(self.q1, ps["L1"])
        self.assertEqual(c1["entity.schema"][0], "fail")
        self.assertIn("trang không có địa chỉ", c1["entity.nap"][1].lower())

    def test_schema_phone_mismatch_and_far_geo(self):
        n, ps = self.scan({"https://x.vn/": page([shop("Store", "0909 123 456", "328 Nguyễn Thị Thập", 10.81, 106.65)])})
        self.assertEqual(n, 2)  # cả hai hồ sơ trỏ trang chủ: ghép theo link website
        c = LSite.checks(self.q7, ps["L2"])
        self.assertIn("SĐT schema 0909123456 khác hồ sơ 0283999888", c["entity.nap"][1])
        self.assertEqual(c["entity.geo"], ("fail", "Lệch 1,1 km"))

    def test_not_scanned_and_not_found(self):
        self.assertEqual(LSite.checks(self.q1, None)["entity.nap"][0], "later")
        self.assertEqual(LSite.checks(self.q1, {"url": None})["entity.schema"][0], "fail")


class ProfileExtraTest(unittest.TestCase):
    def test_services_attributes_photos(self):
        con = sqlite3.connect(":memory:")
        G.ensure_tables(con)
        GR.ensure_tables(con)
        data = {"serviceItems": [{"freeFormServiceItem": {}}], "metadata": {"hasVoiceOfMerchant": True}}
        con.execute("INSERT INTO gbp_locations (name, account, title, data, linked) VALUES ('L1', 'a', 'T - Q1', ?, 1)",
                    (json.dumps(data),))
        con.execute("INSERT INTO gbp_locations (name, account, title, data, linked) VALUES ('L2', 'a', 'T - Q7', ?, 1)",
                    (json.dumps({"metadata": {}}),))
        G.save_extra(con, "L1", attributes=[{"name": f"attributes/a{i}", "values": [True]} for i in range(3)])
        G.save_extra(con, "L1", media_total=12, media_latest="2026-11-20T03:00:00Z")
        G.save_extra(con, "L2", attributes=[{"name": "attributes/a", "values": []}])
        sc = LS.scorecard(con, SITE, G.linked(con), TODAY, local_pack={})
        r = {b["name"]: {i["key"]: i for i in b["results"]} for b in sc["branches"]}
        self.assertEqual((r["L1"]["gbp.services"]["status"], r["L1"]["gbp.services"]["detail"]), ("pass", "1 dịch vụ"))
        self.assertEqual(r["L1"]["gbp.attributes"]["status"], "pass")
        self.assertEqual(r["L1"]["gbp.photos"]["detail"], "12 ảnh · mới nhất 20/11/2026")
        self.assertEqual(r["L2"]["gbp.services"]["status"], "later")  # hồ sơ lấy trước khi có phần dịch vụ
        self.assertEqual(r["L2"]["gbp.attributes"]["status"], "fail")
        self.assertEqual(r["L2"]["gbp.photos"]["status"], "later")
        self.assertEqual(r["L1"]["entity.nap"]["status"], "later")  # chưa đọc trang website

    def test_save_extra_keeps_other_part(self):
        con = sqlite3.connect(":memory:")
        G.save_extra(con, "L1", attributes=[])
        G.save_extra(con, "L1", media_total=0, media_latest=None)
        self.assertEqual(G.extra(con, "L1"), {"attributes": [], "media_total": 0, "media_latest": None})


if __name__ == "__main__":
    unittest.main()


class PageChecksTest(unittest.TestCase):
    """Năm mục Trang chi nhánh (Giai đoạn 3)."""

    def run_scan(self, locs, site_pages, stores=()):
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE urls (site TEXT, url TEXT, type TEXT)")
        from seo_report import urls as U
        for u in stores:
            con.execute("INSERT INTO urls VALUES (?, ?, ?)", (SITE, u, U.STORE))
        fetcher = lambda u: site_pages.get(u, (404, u, "", ""))  # noqa: E731
        LSite.scan(con, SITE, locs, fetcher=fetcher, log=lambda *_: None)
        return LSite.pages(con)

    def test_branch_pages(self):
        foot = " ".join(f"menu{i}" for i in range(40))  # đầu / chân trang chung với trang chủ
        same = " ".join(f"noi dung gioi thieu cua hang {i}" for i in range(30))
        q1 = loc("L1", "0901 000 111", "12 Lê Lợi, Quận 1, TP. Hồ Chí Minh", "https://x.vn/q1?utm_source=gbp")
        q7 = loc("L2", "0283 999 888", "328 Nguyễn Thị Thập, Quận 7, TP. Hồ Chí Minh", "https://x.vn/")
        q9 = loc("L3", "0909 555 444", "1 Lê Văn Việt, Thủ Đức, TP. Hồ Chí Minh", "https://x.vn/q9")
        for x, t in ((q1, "Mắt Kính T - Quận 1"), (q7, "Mắt Kính T - Quận 7"), (q9, "Mắt Kính T - Thủ Đức")):
            x["title"] = t
        pg = lambda title, body, extra="": (200, "", f"<html><head><title>{title}</title>{extra}</head>"  # noqa: E731
                                                     f"<body>{body} {foot}</body></html>", "")
        site_pages = {
            "https://x.vn/": pg("Trang chủ", foot),
            "https://x.vn/q1": pg("Cửa hàng mắt kính Q1", f'{same} 12 Lê Lợi <a href="tel:0901000111">0901 000 111</a>'
                                  '<iframe src="https://maps.google.com/maps?q=1"></iframe>'),
            "https://x.vn/q7": pg("Cửa hàng Nguyễn Thị Thập", f"{same} 0283 999 888 328 Nguyễn Thị Thập",
                                  '<link rel="canonical" href="https://x.vn/">'),
            "https://x.vn/q9": pg("Cửa hàng Thủ Đức", "Giới thiệu riêng ở Thủ Đức 0909 555 444",
                                  '<meta name="robots" content="noindex,follow">'),
        }
        site_pages = {u: (st, u, h, hd) for u, (st, _, h, hd) in site_pages.items()}
        ps = self.run_scan([q1, q7, q9], site_pages, stores=["https://x.vn/q7"])
        c1, c7, c9 = (LSite.page_checks(x, ps[x["name"]]) for x in (q1, q7, q9))
        self.assertEqual(c1["pages.own_page"], ("pass", "/q1"))
        self.assertEqual(c7["pages.own_page"], ("fail", "Hồ sơ trỏ về trang chủ; trang của chi nhánh là /q7"))
        self.assertEqual(c1["pages.indexable"][0], "pass")
        self.assertEqual(c7["pages.indexable"], ("fail", "Canonical trỏ / · /q7"))
        self.assertEqual(c9["pages.indexable"], ("fail", "Có noindex · /q9"))
        self.assertEqual(c1["pages.contact"][0], "pass")
        self.assertEqual(c7["pages.contact"], ("fail", "Thiếu nút gọi (tel:), bản đồ nhúng"))
        self.assertEqual(c1["pages.unique"][0], "fail")  # Q1 và Q7 chép cùng một đoạn giới thiệu
        self.assertIn("Giống /q7", c1["pages.unique"][1])
        self.assertEqual(c9["pages.unique"][0], "pass")
        self.assertEqual(c1["pages.area_title"][0], "pass")  # "Q1" khớp "Quận 1"
        self.assertEqual(c7["pages.area_title"][0], "fail")
        self.assertEqual(c9["pages.area_title"][0], "pass")

    def test_single_branch_and_shared_page(self):
        a = loc("L1", "0901 000 111", "12 Lê Lợi, Tân Bình", "https://x.vn/")
        ps = self.run_scan([a], {"https://x.vn/": (200, "https://x.vn/", "<title>Nha khoa Tân Bình</title> 0901000111",
                                                   "")})
        c = LSite.page_checks(a, ps["L1"])
        self.assertEqual(c["pages.own_page"], ("pass", "/"))  # một chi nhánh: trỏ trang chủ là đúng
        self.assertEqual(c["pages.unique"], ("na", "Một chi nhánh"))
        self.assertEqual(c["pages.area_title"][0], "pass")
        b = loc("L2", "0283 999 888", "1 A, Quận 3", "https://x.vn/")
        ps = self.run_scan([a, b], {"https://x.vn/": (200, "https://x.vn/", "0901000111 0283999888", "noindex")})
        cb = LSite.page_checks(b, ps["L2"])
        self.assertIn("dùng chung với", cb["pages.own_page"][1])
        self.assertEqual(cb["pages.unique"][0], "na")
        self.assertIn("Có noindex", cb["pages.indexable"][1])  # header X-Robots-Tag

    def test_areas(self):
        x = loc("L", "", "12 Lê Lợi, Phường Bến Nghé, Quận 1, TP. Hồ Chí Minh", "")
        x["title"] = "T - Quận 1"
        self.assertEqual(LSite.areas(x, multi=True)[:3], ["phuongbennghe", "bennghe", "quan1"])
        self.assertIn("q1", LSite.areas(x))
