import json
import tempfile
import unittest
from pathlib import Path
from auto_sync_stage import stage
from delivery import employee
from sync_catalog_dev import candidate_digest
from release_gate import read

def row(i, status="最新"):
    return {"id": i, "status": status, "title": i}

def summary(old, rows):
    live = employee(rows)
    return dict(review_required=0, removed=len({r["id"] for r in old}-{r["id"] for r in rows}),
                baseline=len(old), count=len(rows), employee_count=len(live),
                sha256=candidate_digest(rows), employee_sha256=candidate_digest(live))

class StageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.old = [row("a"), row("b", "旧版")]
        for app, rows in (("dev", self.old), ("live", employee(self.old))):
            (self.root / app).mkdir()
            (self.root / app / "catalogs.js").write_text("window.CATALOGS="+json.dumps(rows)+";")
        (self.root / "scripts").mkdir()
        (self.root / "scripts/retired_catalog_ids.json").write_text('{"retired":"retired"}')
    def apply(self, rows, **overrides):
        s = summary(self.old, rows)
        s.update(overrides)
        return stage(self.root, rows, s)
    def test_no_change(self):
        self.assertFalse(self.apply(self.old))
    def test_add(self):
        rows = self.old + [row("c")]
        self.assertTrue(self.apply(rows))
        self.assertEqual(read(self.root/"dev/catalogs.js"), rows)
        self.assertEqual(read(self.root/"live/catalogs.js"), employee(rows))
    def test_old_version(self):
        rows = [row("a","旧版"), self.old[1], row("c")]
        self.assertTrue(self.apply(rows))
        self.assertEqual(read(self.root/"live/catalogs.js"), [row("c")])
    def test_reject(self):
        for rows, overrides in [(self.old[:1], {}), (self.old+[row("retired")], {}),
                                (self.old+[row("c")], {"review_required":1}),
                                (self.old+[row("c")], {"sha256":"bad"})]:
            with self.assertRaises(ValueError):
                self.apply(rows, **overrides)
            self.assertEqual(read(self.root/"dev/catalogs.js"), self.old)
            self.assertEqual(read(self.root/"live/catalogs.js"), employee(self.old))
if __name__ == "__main__":
    unittest.main()
