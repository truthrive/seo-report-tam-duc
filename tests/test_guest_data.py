import unittest

from seo_report import table_kit as TK


class GuestDataTest(unittest.TestCase):
    ROWS = [{"k": "a.com", "rank": 50, "spam": 70, "spammy": True, "cost_n": 5}]

    def test_client_rows_lose_private_fields(self):
        out = TK.strip_private(self.ROWS, TK.hidden_for(True))
        self.assertEqual(out, [{"k": "a.com", "rank": 50}])
        self.assertIn("spam", self.ROWS[0])  # dòng gốc ở máy chủ không bị đổi

    def test_team_rows_unchanged(self):
        self.assertIs(TK.strip_private(self.ROWS, TK.hidden_for(False)), self.ROWS)


if __name__ == "__main__":
    unittest.main()
