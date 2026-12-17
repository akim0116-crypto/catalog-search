import tempfile
from pathlib import Path
import json
import unittest
from unittest.mock import patch

import delivery
import release_gate as gate
import sync_catalog_dev as sync
from test_catalog_sync import page
import validate_candidate


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{"id": "current", "status": "最新"},
                     {"id": "reviewed", "status": "要確認"},
                     {"id": "older", "status": "旧版"},
                     {"id": "reference", "status": "最新", "referenceOnly": True}]

    def test_only_confirmed_unique_readings(self):
        from test_company_search import company
        source = company()["properties"]
        self.assertEqual(sync.confirmed_readings({"a":source}), {"啓愛義肢材料販売":"けいあい"})
        self.assertFalse(sync.confirmed_readings({"a":source, "b":source}))
        self.assertFalse(sync.confirmed_readings({"a":company(confirmed=False)["properties"]}))

    def test_current_identity(self):
        current = self.rows[:2]
        self.assertEqual(delivery.employee(self.rows), current)
        for mode in ("preview", "release", "promote"):
            self.assertEqual(sync.select_baseline(self.rows, current, mode), self.rows)
        for wrong in (current[:1], current[::-1], self.rows, self.rows[:3],
                      current + [self.rows[-1]], [dict(current[0], title="changed"), current[1]]):
            with self.assertRaises(ValueError):
                delivery.verify_pair(self.rows, wrong)

    def test_archive_and_reference(self):
        legacy = {str(i) for i in range(615)}
        pages = [page(i, "公開可") for i in sorted(legacy)]
        pages[0]["archived"] = True
        pages[1]["in_trash"] = True
        for item, category in zip(pages[2:], ("アーカイブ", "削除候補", "旧版・参考資料")):
            item["properties"]["整理区分"]["select"]["name"] = category
        rows = sync.build([], pages, legacy)
        self.assertEqual(len(rows), 611)
        self.assertTrue(rows[0]["referenceOnly"])
        self.assertEqual(delivery.employee(rows), rows[1:])

    def test_temporary_employee_export(self):
        props = {row["id"]: page(row["id"], "公開可")["properties"] for row in self.rows}
        props["reference"]["整理区分"]["select"]["name"] = "旧版・参考資料"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            summary = validate_candidate.audit(root, self.rows, self.rows, props)
            self.assertEqual(summary["review_required"], 0)
            self.assertEqual(summary["employee_count"], 2)
            self.assertEqual(json.loads((root / "employee.json").read_text()), self.rows[:2])
            self.assertEqual(summary["employee_sha256"], sync.candidate_digest(self.rows[:2]))
            props["reference"]["整理区分"]["select"]["name"] = "継続掲載"
            self.assertEqual(validate_candidate.audit(root, self.rows, self.rows, props)["review_required"], 1)

    def test_unknown_status_rejected(self):
        with self.assertRaises(ValueError):
            delivery.verify_pair(self.rows + [{"id": "extra", "status": "unknown"}], self.rows[:2])

    def test_both_pins_required(self):
        current = self.rows[:2]
        with patch.object(gate, "APPROVED_DELIVERY", None), self.assertRaises(RuntimeError):
            gate.check_delivery(self.rows, current)
        pins = {"dev": (4, sync.candidate_digest(self.rows)), "live": (2, sync.candidate_digest(current))}
        with patch.object(gate, "APPROVED_DELIVERY", pins):
            gate.check_delivery(self.rows, current)
            for app in pins:
                with patch.dict(pins, {app: (pins[app][0], "0"*64)}), self.assertRaises(RuntimeError):
                    gate.check_delivery(self.rows, current)

    def test_split_stage_does_not_retire_history(self):
        pins = {"dev": (4, sync.candidate_digest(self.rows)),
                "live": (2, sync.candidate_digest(self.rows[:2]))}
        with tempfile.TemporaryDirectory() as tmp, patch.object(gate, "APPROVED_DELIVERY", pins), \
                patch.object(gate, "COUNT", 4), patch.object(gate, "SHA256", pins["dev"][1]):
            root = Path(tmp)
            for app in ("dev", "live"):
                (root / app).mkdir()
                (root / app / "catalogs.js").write_text("window.CATALOGS="+json.dumps(self.rows)+";")
            (root / "scripts").mkdir()
            ledger = root / "scripts/retired_catalog_ids.json"
            ledger.write_text('{"removed":"removed"}')
            gate.stage(root, self.rows)
            self.assertEqual(gate.read(root / "live/catalogs.js"), self.rows[:2])
            self.assertEqual(gate.read(root / "dev/catalogs.js"), self.rows)
            self.assertEqual(json.loads(ledger.read_text()), {"removed":"removed"})

    def test_preserved_source_is_not_employee_delivery(self):
        with self.assertRaises(ValueError):
            gate.check_delivery(self.rows, self.rows)
