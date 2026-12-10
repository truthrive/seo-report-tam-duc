"""File audit Local SEO xuất ra (Tổng quan, Kế hoạch hành động, tiêu chuẩn, dữ liệu thô) và mục tốc độ trang chi nhánh."""
import io
import unittest
from datetime import date
from types import SimpleNamespace

from openpyxl import load_workbook

from seo_report import local_export as LX
from seo_report import local_standard as LS
from seo_report import work_marks as WM
from tests.test_local_standard import SITE, TODAY, db_with, loc


class KeywordMixTest(unittest.TestCase):
    def test_brand_rival_other(self):
        cfg = SimpleNamespace(keywords=SimpleNamespace(brand_terms=("tâm đức",)))
        brands = [{"name": "Tâm Đức", "aliases": ["Mắt kính Tâm Đức"], "domains": ["matkinhtamduc.com"], "own": True},
                  {"name": "HMK Eyewear", "aliases": ["HMK"], "domains": [], "own": False},
                  {"name": "hatoeyewear.com", "aliases": [], "domains": [], "own": False}]
        x = loc("L1", "Tâm Đức - Quận 1")
        x["data"]["storefrontAddress"]["addressLines"] = ["459 Trường Chinh, P. 14"]
        own, rival = LX.brand_terms(cfg, brands, [x])
        t = lambda k: LX.kw_type(k, own, rival)
        self.assertEqual([t("mat kinh tam duc"), t("matkinhtamduc"), t("459 đường trường chinh")], ["brand"] * 3)
        self.assertEqual([t("hmk eyewear quận 1"), t("hato eyewear")], ["rival", "rival"])
        self.assertEqual(t("mắt kính gần đây"), "other")
        mix = LX.keyword_mix([{"keyword": "tâm đức", "value": 100}, {"keyword": "mắt kính", "value": 40},
                              {"keyword": "kính rẻ", "value": None, "below": 15}], own, rival)
        self.assertEqual(mix["types"]["brand"], {"n": 1, "value": 100})
        self.assertEqual(mix["types"]["other"], {"n": 2, "value": 40})  # từ khóa chỉ có ngưỡng: không cộng lượt
        self.assertEqual([r["keyword"] for r in mix["nonbrand"]], ["mắt kính"])


class AuditFileTest(unittest.TestCase):
    def setUp(self):
        self.locs = [loc("L1", "Tâm Đức - Quận 1"), loc("L2", "Tâm Đức - Quận 7", cid="222")]
        self.con = db_with(self.locs, reviews=[("L1", 2, 5, None)])
        self.cfg = SimpleNamespace(site_url=SITE, keywords=SimpleNamespace(brand_terms=("tâm đức",)))

    def test_actions_and_branch_counts(self):
        sc = LS.scorecard(self.con, SITE, self.locs, TODAY, local_pack={})
        WM.set_mark(self.con, SITE, "local", "danh-gia-thap", "x", "doing", "an", TODAY)
        acts = LX.actions(sc, WM.marks(self.con, SITE, "local"))
        low = next(a for a in acts if a["title"] == "Đánh giá 1–3 sao chưa trả lời")
        self.assertEqual((low["where"], low["status"], low["level"]), ("Quận 1", "Đang làm", "Cần sửa"))
        self.assertTrue(acts[0]["high"])  # Cần sửa trước
        manual = [a for a in acts if a.get("manual")]
        self.assertTrue(manual and all(a["detail"].startswith("Kiểm tra tay") for a in manual))
        self.assertTrue(any(a["where"] == "Cả 2 chi nhánh" for a in manual))
        bc = LX.branch_counts(sc)
        self.assertEqual(bc[0]["short"], "Quận 1")  # nhiều mục Cần sửa hơn
        self.assertEqual(bc[0]["total"], bc[0]["pass"] + bc[0]["critical"] + bc[0]["should"])

    def test_build_opens_with_overview(self):
        data = LX.xlsx(self.con, self.cfg, self.locs, ["L1", "L2"], TODAY)
        wb = load_workbook(io.BytesIO(data))
        self.assertEqual(wb.sheetnames, ["Tổng quan", "Kế hoạch hành động", "Tiêu chuẩn Local SEO",
                                         "Tiêu chuẩn theo chi nhánh", "Hiệu suất theo ngày", "Từ khóa 12 tháng"])
        text = [str(c) for row in wb["Tổng quan"].iter_rows(values_only=True) for c in row if c is not None]
        self.assertIn("Theo chi nhánh (chi nhánh nhiều mục Cần sửa trước)", text)
        self.assertIn("Chưa có lần check thứ hạng nào thấy khối Bản đồ: số có từ lần check tới (miễn phí, đọc từ "
                      "kết quả check).", text)
        plan = wb["Kế hoạch hành động"]
        self.assertEqual([c.value for c in plan[1]][7:10], ["Người phụ trách", "Hạn xử lý", "Trạng thái"])


class SpeedAndReachTest(unittest.TestCase):
    def page(self, url="https://x.vn/cua-hang-q1/"):
        return {"url": url, "final": url}

    def test_reach_separates_unmeasured_and_manual(self):
        locs = [loc(f"L{i}", f"Tâm Đức - Quận {i}", cid=str(i)) for i in range(1, 4)]
        con = db_with(locs)
        sc = LS.scorecard(con, SITE, locs, date(2026, 12, 7), local_pack={})
        rows = {r["item"]["key"]: r for r in LS.rows_for(sc)}
        self.assertEqual(rows["gbp.name"]["reach"], "3 chưa kiểm tra")  # mục kiểm tra tay: không ghi 0/3
        geo = rows["entity.geo"]  # trang chi nhánh chưa đọc: cả 3 chưa đo, ghi lý do
        self.assertEqual(geo["reach"], "Chưa đo")
        self.assertIn("Lấy số mới", geo["later_note"])


if __name__ == "__main__":
    unittest.main()
