"""Tiêu chuẩn Local SEO (bảng chấm theo chi nhánh) và khối Bản đồ đọc từ kết quả check rank."""
import json
import sqlite3
import unittest
from datetime import date, timedelta
from unittest import mock

from seo_report import aio as AO
from seo_report import gbp as G
from seo_report import gbp_reviews as GR
from seo_report import local_pack as LP
from seo_report import local_standard as LS
from seo_report import rank as R

SITE = "https://x.vn/"
TODAY = date(2026, 12, 7)


def loc(name, title, phone="0901 000 111", cid="111", web="https://x.vn/?utm_source=google"):
    data = {"metadata": {"hasVoiceOfMerchant": True, "mapsUri": f"https://maps.google.com/maps?cid={cid}"},
            "categories": {"primaryCategory": {"displayName": "Cửa hàng kính"},
                           "additionalCategories": [{}, {}]},
            "profile": {"description": "x" * 300}, "phoneNumbers": {"primaryPhone": phone}, "websiteUri": web,
            "regularHours": {"periods": [{}]}, "storefrontAddress": {"addressLines": ["1 A"]},
            "specialHours": {"specialHourPeriods": [{}]}}
    return {"name": name, "title": title, "data": data}


def db_with(locs, reviews=()):
    con = sqlite3.connect(":memory:")
    G.ensure_tables(con)
    GR.ensure_tables(con)
    for x in locs:
        con.execute("INSERT INTO gbp_locations (name, account, title, data, linked) VALUES (?, 'a', ?, ?, 1)",
                    (x["name"], x["title"], json.dumps(x["data"])))
    for i, (l_, rating, days_ago, reply) in enumerate(reviews):
        d = (TODAY - timedelta(days=days_ago)).isoformat() + "T03:00:00Z"
        con.execute("INSERT INTO gbp_reviews (location, review_id, rating, created, reply, reply_at, fetched_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)", (l_, f"r{i}", rating, d, reply, d if reply else None, d))
    return con


def pack_db(rows):
    """rank_serp với các lần check: (keyword_id, ngày, có khối Bản đồ, local_pack)."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE rank_serp (keyword_id INTEGER, check_date TEXT, features TEXT, local_pack TEXT)")
    for kid, d, has, pack in rows:
        con.execute("INSERT INTO rank_serp VALUES (?, ?, ?, ?)",
                    (kid, d, json.dumps(["local_pack"] if has else []), json.dumps(pack) if pack else None))
    return con


def store(pos, title, cid="", phone="", domain_="", paid=False, rating=4.5, votes=10):
    return {"pos": pos, "title": title, "cid": cid, "phone": phone, "domain": domain_, "rating": rating,
            "votes": votes, "paid": paid}


class ParseSerpTest(unittest.TestCase):
    def test_local_pack_items_read_from_serp(self):
        items = [{"type": "local_pack", "rank_group": 1, "title": "Mắt Kính A ", "cid": 999, "domain": "www.a.vn",
                  "phone": "+84 901 000 111", "rating": {"value": 4.8, "votes_count": 120}, "is_paid": False},
                 {"type": "local_pack", "rank_group": 2, "title": "B", "is_paid": True},
                 {"type": "organic", "rank_group": 1, "domain": "x.vn", "url": "https://x.vn/"}]
        s = R.parse_serp({"result": [{"items": items}]}, SITE)
        self.assertEqual(s["local_pack"][0], {"pos": 1, "title": "Mắt Kính A", "cid": "999", "domain": "a.vn",
                                              "phone": "+84 901 000 111", "rating": 4.8, "votes": 120,
                                              "paid": False})
        self.assertTrue(s["local_pack"][1]["paid"])
        self.assertIn("local_pack", s["features"])

    def test_no_local_pack(self):
        s = R.parse_serp({"result": [{"items": [{"type": "organic", "rank_group": 1, "domain": "x.vn"}]}]}, SITE)
        self.assertEqual(s["local_pack"], [])


class LocalPackTest(unittest.TestCase):
    def summary(self, con, locs, kws):
        with mock.patch.object(AO, "scope_keywords", return_value=[{"id": i, "keyword": k} for i, k in kws]):
            return LP.summary(con, SITE, locs, TODAY)

    def test_phone_key(self):
        self.assertEqual(LP.phone_key("+84 901 000 111"), LP.phone_key("0901.000.111"))

    def test_match_by_cid_phone_domain_and_rivals(self):
        locs = [loc("L1", "Tâm Đức - Quận 1", cid="111"), loc("L2", "Tâm Đức - Quận 7", phone="0283 999 888", cid="")]
        con = pack_db([
            (1, "2026-12-01", True, [store(1, "Rival", cid="5"), store(2, "Tâm Đức Q1", cid="111")]),
            (2, "2026-12-01", True, [store(1, "Tâm Đức Q7", phone="+84 283 999 888"), store(2, "Rival", cid="5")]),
            (3, "2026-12-01", True, [store(1, "Ad", paid=True), store(2, "Other", cid="6")]),
            (4, "2026-11-20", True, [store(1, "Tâm Đức", domain_="x.vn")]),
            (4, "2026-12-01", True, None),   # lần check mới nhất chưa đọc khối Bản đồ
            (5, "2026-12-01", False, None),  # không có khối Bản đồ
        ])
        s = self.summary(con, locs, [(1, "kính q1"), (2, "kính q7"), (3, "kính"), (4, "tâm đức"), (5, "gọng")])
        self.assertEqual((s["with_pack"], s["in_top3"], s["unparsed"]), (3, 2, 1))
        self.assertEqual(s["branches"], {"L1": 1, "L2": 1})
        self.assertEqual([(r["title"], r["n"]) for r in s["rivals"]], [("Rival", 2), ("Other", 1)])  # bỏ quảng cáo
        self.assertEqual(s["keywords"][0]["own_pos"], 1)

    def test_domain_match_single_branch(self):
        con = pack_db([(1, "2026-12-01", True, [store(3, "X", domain_="www.x.vn".removeprefix("www."))])])
        s = self.summary(con, [loc("L1", "X - Q1", cid="")], [(1, "k")])
        self.assertEqual(s["branches"], {"L1": 1})


class MapsRivalsTest(unittest.TestCase):
    def test_velocity_needs_two_weeks(self):
        self.assertEqual(LP.velocity([("2026-12-01", 100)]), (None, 0))
        self.assertEqual(LP.velocity([("2026-12-01", 100), ("2026-12-07", 110)]), (None, 6))
        v, span = LP.velocity([("2026-11-07", 100), ("2026-11-20", 104), ("2026-12-07", 130)])
        self.assertEqual((round(v), span), (30, 30))

    def test_stuffed_name(self):
        kws = ["nha khoa tân bình", "niềng răng", "implant"]
        self.assertEqual(LP.stuffed("NHA KHOA CITY | Nha khoa Tân Bình uy tín", kws), "nha khoa tân bình")
        self.assertEqual(LP.stuffed("Implant Center", kws), "")  # từ khóa một chữ không tính
        self.assertEqual(LP.stuffed("Nha Khoa Vinh An", kws), "")

    def test_rival_mark_top5_median(self):
        rivals = [{"votes": v} for v in (10, None, 30, 50, 70, 900)]
        self.assertEqual(LP.rival_mark(rivals), 40)  # 5 đối thủ đầu, bỏ số trống: 10, 30, 50, 70
        self.assertIsNone(LP.rival_mark([{"votes": None}]))

    def test_report_own_and_history(self):
        locs = [loc("L1", "Tâm Đức - Quận 1", cid="111")]
        con = db_with(locs, reviews=[("L1", 5, 3, None), ("L1", 5, 40, None)])
        con.execute("INSERT INTO gbp_review_stats VALUES ('L1', 4.8, 120, 'x')")
        con.execute("CREATE TABLE rank_serp (keyword_id INTEGER, check_date TEXT, features TEXT, local_pack TEXT)")
        for d, votes in (("2026-11-07", 200), ("2026-12-07", 230)):
            con.execute("INSERT INTO rank_serp VALUES (1, ?, ?, ?)", (d, json.dumps(["local_pack"]), json.dumps(
                [store(1, "Kính Quận 1 Giá Rẻ", cid="5", votes=votes), store(2, "Tâm Đức Q1", cid="111")])))
        con.execute("INSERT INTO rank_serp VALUES (2, '2026-12-07', ?, ?)", (json.dumps(["local_pack"]), json.dumps(
            [store(1, "Kính Quận 1 Giá Rẻ", cid="5", votes=230)])))
        with mock.patch.object(AO, "scope_keywords", return_value=[{"id": 1, "keyword": "kính quận 1"},
                                                                    {"id": 2, "keyword": "cắt kính"}]):
            rp = LP.rivals_report(con, SITE, locs, TODAY)
        g = rp["rivals"][0]
        self.assertEqual((g["n"], g["votes"], round(g["velocity"]), g["stuffed"]), (2, 230, 30, "kính quận 1"))
        self.assertEqual(rp["own"][0] | {}, {"name": "L1", "short": rp["own"][0]["short"], "rating": 4.8, "votes": 120,
                                             "new_30": 1, "n": 1})
        self.assertEqual([k["keyword"] for k in rp["missing"]], ["cắt kính"])
        self.assertEqual(rp["mark"], 230)

    def test_rival_reviews_item(self):
        locs = [loc("L1", "Tâm Đức - Quận 1"), loc("L2", "Tâm Đức - Quận 7", cid="222")]
        con = db_with(locs)
        con.execute("INSERT INTO gbp_review_stats VALUES ('L1', 4.8, 300, 'x'), ('L2', 4.9, 50, 'x')")
        get = lambda lp: {b["name"]: next(r for r in b["results"] if r["key"] == "rank.rival_reviews")
                          for b in LS.scorecard(con, SITE, locs, TODAY, local_pack=lp)["branches"]}
        self.assertEqual(get({})["L1"]["status"], "later")
        r = get({"rivals": [{"votes": 100}, {"votes": 200}]})
        self.assertEqual((r["L1"]["status"], r["L2"]["status"]), ("pass", "fail"))
        self.assertEqual(r["L2"]["detail"], "50 đánh giá · đối thủ 150")


class Phase6Test(unittest.TestCase):
    def test_todo_items_from_scorecard(self):
        locs = [loc("L1", "Tâm Đức - Quận 1"), loc("L2", "Tâm Đức - Quận 7", cid="222", web="")]
        con = db_with(locs, reviews=[("L1", 2, 5, None), ("L2", 5, 5, "ok")])
        sc = LS.scorecard(con, SITE, locs, TODAY, local_pack={"with_pack": 4, "in_top3": 0})
        todos = {t["key"]: t for t in LS.todo_items(sc)}
        self.assertEqual(todos["danh-gia-thap"]["level"], "high")  # khóa cũ giữ đánh dấu Đã làm
        self.assertEqual(todos["danh-gia-thap"]["title"], "Đánh giá 1–3 sao chưa trả lời")
        self.assertEqual(todos["danh-gia-thap"]["n"], "1 chi nhánh")
        self.assertIn("Quận 1", todos["danh-gia-thap"]["detail"])
        self.assertEqual(todos["tc:rank.local_pack"]["detail"], "0 / 4 từ khóa")
        self.assertIn("ho-so:website", todos)  # mục hồ sơ: khóa "ho-so:<mục>" như trước
        self.assertFalse(any(t["key"].startswith("tc:") and LS.item(t["key"][3:])["source"] == "manual"
                             for t in todos.values()))
        one = {t["key"]: t for t in LS.todo_items(sc, ["L1"])}
        self.assertEqual(one["danh-gia-thap"]["n"], "")  # một chi nhánh: không ghi số chi nhánh

    def test_notices(self):
        from types import SimpleNamespace

        from seo_report import notices as N
        x = loc("L1", "Tâm Đức - Quận 1")
        x["data"]["metadata"]["hasGoogleUpdated"] = True
        con = db_with([x, loc("L2", "Tâm Đức - Quận 7", cid="222")])
        drop = {"keyword_id": 3, "keyword": "cắt kính", "date": "2026-12-07", "prev_date": "2026-11-30",
                "prev_pos": 2, "location": "L1"}
        with mock.patch.object(LP, "drops", return_value=[drop]):
            ns = N._maps(con, SimpleNamespace(site_url=SITE), TODAY)
        self.assertEqual([n["key"] for n in ns], ["maps-drop:3:2026-12-07", "google-updated:L1"])
        self.assertIn("#2 (Quận 1)", ns[0]["detail"])
        self.assertIn("Quận 1", ns[1]["title"])

    def test_export_rows(self):
        locs = [loc("L1", "Tâm Đức - Quận 1"), loc("L2", "Tâm Đức - Quận 7", cid="222")]
        con = db_with(locs, reviews=[("L1", 2, 5, None)])
        LS.set_mark(con, SITE, "reviews.policy", LS.BRAND, "pass", "an", "Đã rà", "https://x.vn/bang-chung", TODAY)
        sc = LS.scorecard(con, SITE, locs, TODAY, local_pack={})
        summary, detail = LS.export_rows(sc, LS.marks(con, SITE))
        by = {r[1]: r for r in summary}
        low = by[LS.item("reviews.unanswered_low")["title"]]
        self.assertEqual((low[2], low[3], low[4], low[5], low[6]), ("Cần sửa", "Chưa đạt", "1/2", "Quận 1", ""))
        self.assertEqual(by[LS.item("reviews.policy")["title"]][3:5], ["Đạt", "Cả thương hiệu"])
        pol = next(r for r in detail if r[2] == LS.item("reviews.policy")["title"])
        self.assertEqual((pol[0], pol[6], pol[7]), ("Cả thương hiệu", "Đã rà", "https://x.vn/bang-chung"))
        n_brand = len(LS.items("brand"))
        self.assertEqual(len(detail), n_brand + 2 * len(LS.items("branch")))
        _, one = LS.export_rows(sc, {}, ["L2"])
        self.assertEqual({r[0] for r in one[n_brand:]}, {"Quận 7"})

    def test_drops(self):
        locs = [loc("L1", "Tâm Đức - Quận 1", cid="111")]
        mine, other = store(2, "Tâm Đức", cid="111"), store(1, "Rival", cid="5")
        con = pack_db([(1, "2026-11-30", True, [other, mine]), (1, "2026-12-07", True, [other]),
                       (2, "2026-11-30", True, [mine]), (2, "2026-12-07", True, [mine]),
                       (3, "2026-11-30", True, [other]), (3, "2026-12-07", True, [other]),
                       (4, "2026-12-07", True, [other])])
        with mock.patch.object(AO, "scope_keywords", return_value=[{"id": i, "keyword": f"k{i}"} for i in (1, 2, 3, 4)]):
            ds = LP.drops(con, SITE, locs, TODAY)
        self.assertEqual([(d["keyword"], d["prev_pos"], d["location"]) for d in ds], [("k1", 2, "L1")])


class StandardTest(unittest.TestCase):
    def test_items_well_formed(self):
        groups = {g["key"] for g in LS.standard()["groups"]}
        keys = [i["key"] for i in LS.items()]
        self.assertEqual(len(keys), len(set(keys)))
        for i in LS.items():
            self.assertIn(i["group"], groups)
            self.assertIn(i["level"], LS.LEVELS)
            self.assertIn(i["scope"], ("branch", "brand"))
            self.assertIn(i["source"], ("tool", "manual"))
            if i["source"] == "manual":
                self.assertGreater(i["freq_days"], 0)
            else:
                self.assertIn("phase", i)

    def test_gbp_audit_keys_all_covered(self):
        keys = {c["key"] for c in G.audit(loc("L1", "A - B"), SITE)}
        self.assertTrue({f"gbp.{k}" for k in keys} <= {i["key"] for i in LS.items()})

    def test_branch_results(self):
        x = loc("L1", "Tâm Đức - Quận 1", web="https://x.vn/")
        con = db_with([x], [("L1", 5, 10, "Cảm ơn"), ("L1", 2, 20, None), ("L1", 5, 1, None)])
        sc = LS.scorecard(con, SITE, G.linked(con), TODAY, local_pack={})
        r = {i["key"]: i for i in sc["branches"][0]["results"]}
        self.assertEqual(r["gbp.verified"]["status"], "pass")
        self.assertEqual(r["reviews.unanswered_low"]["status"], "fail")
        self.assertEqual(r["reviews.reply_all"]["detail"], "1 / 2 chưa trả lời")  # bỏ đánh giá mới viết 1 ngày
        self.assertEqual(r["reviews.recency"]["status"], "pass")
        self.assertEqual(r["reviews.rating"]["status"], "fail")  # 4,0 sao
        self.assertEqual(r["measure.utm"]["status"], "fail")
        self.assertEqual(r["gbp.posts"]["detail"], "Chưa có bài đăng")
        self.assertEqual(r["pages.indexable"]["status"], "later")
        self.assertEqual(r["gbp.pin"]["status"], "check")
        c = sc["branches"][0]["counts"]
        self.assertEqual(c["fail_critical"], 1)
        self.assertEqual(sum(c[k] for k in LS.STATUS), len(LS.items("branch")))

    def test_brand_local_pack_threshold(self):
        con = db_with([])
        get = lambda lp: {i["key"]: i for i in LS.scorecard(con, SITE, [], TODAY, local_pack=lp)["brand"]}
        self.assertEqual(get({})["rank.local_pack"]["status"], "later")
        self.assertEqual(get({"with_pack": 4, "in_top3": 2})["rank.local_pack"]["status"], "pass")
        self.assertEqual(get({"with_pack": 4, "in_top3": 1})["rank.local_pack"]["status"], "fail")

    def test_category_chain(self):
        def cat(x, gcid, label):
            x["data"]["categories"]["primaryCategory"] = {"name": f"categories/gcid:{gcid}", "displayName": label}
            return x
        a = cat(loc("l/1", "Shop - Quận 1"), "optician", "Cửa hàng kính mắt")
        b = cat(loc("l/2", "Shop - Quận 7"), "optician", "Optician")  # cùng mã, khác ngôn ngữ: vẫn là một
        c = cat(loc("l/3", "Shop - Quận 9"), "optometrist", "Người đo thị lực")
        self.assertEqual(LS._category_chain([a, b])[0], "pass")
        st, detail = LS._category_chain([a, b, c])
        self.assertEqual(st, "fail")
        self.assertIn("Quận 9: Người đo thị lực", detail)
        self.assertEqual(LS._category_chain([a])[0], "na")
        con = db_with([a, c])
        brand = {i["key"]: i for i in LS.scorecard(con, SITE, [a, c], TODAY, local_pack={})["brand"]}
        self.assertEqual(brand["gbp.category_chain"]["status"], "fail")

    def test_manual_marks_history_and_expiry(self):
        con = db_with([])
        LS.set_mark(con, SITE, "reviews.policy", "L1", "fail", "a@x.vn", today=date(2026, 1, 1))
        LS.set_mark(con, SITE, "reviews.policy", "", "pass", "b@x.vn", note="QR", today=TODAY)
        m = LS.marks(con, SITE)
        self.assertEqual(m[("reviews.policy", "")]["status"], "pass")  # mục cấp thương hiệu: location luôn ''
        self.assertEqual(len(LS.history(con, SITE, "reviews.policy")), 2)
        r = {i["key"]: i for i in LS.brand_results(con, SITE, m, TODAY)}
        self.assertEqual(r["reviews.policy"]["status"], "pass")
        later = {i["key"]: i for i in LS.brand_results(con, SITE, m, TODAY + timedelta(days=181))}
        self.assertEqual(later["reviews.policy"]["status"], "check")
        self.assertIn("Quá hạn", later["reviews.policy"]["detail"])
        LS.set_mark(con, SITE, "reviews.policy", "", None, "b@x.vn", today=TODAY)
        self.assertNotIn(("reviews.policy", ""), LS.marks(con, SITE))

    def test_rows_for_merges_branches(self):
        a, b = loc("L1", "T - Q1", web="https://x.vn/"), loc("L2", "T - Q7")
        con = db_with([a, b])
        sc = LS.scorecard(con, SITE, G.linked(con), TODAY, local_pack={})
        rows = {r["item"]["key"]: r for r in LS.rows_for(sc)}
        utm = rows["measure.utm"]
        self.assertEqual((utm["status"], utm["detail"], [f[0] for f in utm["fails"]]), ("fail", "1/2 chi nhánh đạt", ["Q1"]))
        self.assertEqual(rows["gbp.pin"]["checks"], ["Q1", "Q7"])
        one = {r["item"]["key"]: r for r in LS.rows_for(sc, ["L2"])}
        self.assertEqual(one["measure.utm"]["status"], "pass")
        gc = LS.group_counts(LS.rows_for(sc))
        self.assertEqual(gc["measure"]["total"], 3)  # utm (chưa đạt) + 2 mục kiểm tra tay (rà số, khách tại quầy)
        self.assertEqual((gc["measure"]["should"], gc["measure"]["check"]), (1, 2))
        self.assertEqual(gc["pages"]["total"], 1)  # chỉ mục kiểm tra tay; mục Chưa đo không tính

    def test_tool_items_cannot_be_marked(self):
        con = db_with([])
        with self.assertRaises(ValueError):
            LS.set_mark(con, SITE, "gbp.verified", "L1", "pass", "a@x.vn")


if __name__ == "__main__":
    unittest.main()
