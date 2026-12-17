import unittest
from audit_candidates import index, issues


class AuditTests(unittest.TestCase):
    def test_duplicate_escaped_id(self):
        with self.assertRaises(ValueError):
            index([{"id": r"a\_b"}, {"id": "a_b"}], "id")

    def test_review_exceptions(self):
        review = {i: {"公開可否": status, "整理区分": category}
                  for i, status, category in [
                      ("ok", "公開可", "継続掲載"), ("delete", "公開可", "削除候補"),
                      ("legacy", "", "継続掲載"), ("pending", "承認待ち", "継続掲載"),
                      ("unexpected", "公開可", "不明"), ("unknown", "公開可", "")]}
        flagged = {i for i, _ in issues(set(review) | {"missing"}, review)}
        self.assertEqual(flagged, {"unexpected", "delete", "legacy", "pending", "unknown", "missing"})
