import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import release_gate as gate
import sync_catalog_dev as sync
import validate_candidate as audit


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.old = [{"status":"最新","id": "id_" + str(i)} for i in range(627)]
        self.rows = self.old[:595]
        for folder in ("scripts", "dev", "live"):
            (self.root / folder).mkdir()
        for app in ("live", "dev"):
            (self.root / app / "catalogs.js").write_text("window.CATALOGS=" + json.dumps(self.old) + ";")
        self.enterContext(patch.object(gate, "BASELINE", sync.candidate_digest(self.old)))
        self.enterContext(patch.object(gate, "SHA256", sync.candidate_digest(self.rows)))

        self.enterContext(patch.object(gate, "APPROVED_DELIVERY", {
            app: (595, sync.candidate_digest(self.rows)) for app in ("dev", "live")
        }))

    def test_rehearsal_and_ledger(self):
        gate.stage(self.root, self.rows)
        gate.verify_site(self.root)
        ledger = json.loads((self.root / "scripts/retired_catalog_ids.json").read_text())
        self.assertEqual(set(ledger), {r["id"] for r in self.old[595:]})
        with self.assertRaises(ValueError):
            gate.stage(self.root, self.rows)

    def test_reject_count_duplicate_and_hash(self):
        for rows in (self.rows[:-1], self.rows + [{"id": "new"}],
                     self.rows[:-1] + [{"id": r"id\_0"}], list(reversed(self.rows))):
            with self.assertRaises((ValueError, RuntimeError)):
                gate.stage(self.root, rows)
            self.assertEqual(gate.read(self.root / "live/catalogs.js"), self.old)
            self.assertEqual(gate.read(self.root / "dev/catalogs.js"), self.old)
            self.assertFalse((self.root / "scripts/retired_catalog_ids.json").exists())

    def test_drift_blocks_stage(self):
        (self.root / "dev/catalogs.js").write_text("window.CATALOGS=[];")
        with self.assertRaises(RuntimeError):
            gate.stage(self.root, self.rows)
        self.assertEqual(gate.read(self.root / "live/catalogs.js"), self.old)

    def test_unpromoted_site_rejected(self):
        with self.assertRaises(ValueError):
            gate.verify_site(self.root)

    def test_ci_never_stages(self):
        settings = dict(audit.REQUIRED, GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="workflow_dispatch",
                        GITHUB_REF="refs/heads/catalog-release-candidate", CATALOG_CANDIDATE_UI="1")
        with patch.object(audit.os, "getenv", settings.get), patch.object(sync, "main") as fetch:
            self.assertEqual(audit.check_context(), audit.RC)
            with self.assertRaises(RuntimeError):
                audit.main(stage_release=True)
            fetch.assert_not_called()

    def test_release_requires_browser(self):
        with patch.object(audit, "check_context", return_value=audit.RC), \
                patch.object(audit.os, "getenv", return_value=None), self.assertRaises(RuntimeError):
            audit.main()

    def test_manual_ci_rehearsal_preserves_checkout(self):
        settings = dict(audit.REQUIRED, GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="workflow_dispatch",
                        GITHUB_REF="refs/heads/catalog-release-candidate", CATALOG_CANDIDATE_UI="1")
        ui = [{"engine": e, "app": a} for e in ("chromium", "webkit") for a in ("live", "dev")]
        with patch.object(audit.os, "getenv", settings.get), patch.object(sync, "ROOT", self.root), \
                patch.object(sync, "main", return_value=(self.old, self.rows, {})), \
                patch.object(audit, "audit", return_value={"review_required": 0}), \
                patch.object(audit.subprocess, "run") as browser, patch("builtins.print"):
            browser.return_value.returncode = 0
            browser.return_value.stdout = json.dumps(ui[:-1])
            with self.assertRaises(RuntimeError):
                audit.main()
            browser.return_value.stdout = json.dumps(ui)
            self.assertEqual(audit.main(), 0)
        self.assertEqual(gate.read(self.root / "live/catalogs.js"), self.old)
        self.assertEqual(gate.read(self.root / "dev/catalogs.js"), self.old)
        self.assertFalse((self.root / "scripts/retired_catalog_ids.json").exists())

    def test_verified_callback_only_after_all_checks(self):
        settings = dict(audit.REQUIRED, GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="workflow_dispatch",
                        GITHUB_REF="refs/heads/catalog-release-candidate", CATALOG_CANDIDATE_UI="1")
        ui = [{"engine": e, "app": a} for e in ("chromium", "webkit") for a in ("live", "dev")]
        accepted = []
        with patch.object(audit.os, "getenv", settings.get), patch.object(sync, "ROOT", self.root), \
                patch.object(sync, "main", return_value=(self.old, self.rows, {})) as fetch, \
                patch.object(audit, "audit") as review, patch("builtins.print"), \
                patch.object(audit.subprocess, "run") as browser:
            review.return_value = {"review_required": 1}
            self.assertEqual(audit.main(on_verified=accepted.append), 1)
            browser.assert_not_called()
            review.return_value = {"review_required": 0}
            browser.return_value.returncode = 1
            with self.assertRaises(RuntimeError):
                audit.main(on_verified=accepted.append)
            browser.return_value.returncode = 0
            browser.return_value.stdout = json.dumps(ui)
            fetch.return_value = (self.old, self.rows[::-1], {})
            with self.assertRaises(RuntimeError):
                audit.main(on_verified=accepted.append)
            self.assertEqual(accepted, [])
            fetch.return_value = (self.old, self.rows, {})
            self.assertEqual(audit.main(on_verified=accepted.append), 0)
            self.assertEqual(accepted, [self.rows])
