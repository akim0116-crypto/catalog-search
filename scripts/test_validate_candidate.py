import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from audit_candidates import load as load_export
import validate_candidate as audit
import sync_catalog_dev as sync
from test_catalog_sync import page


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.settings = dict(audit.REQUIRED, GITHUB_ACTIONS="true",
                             GITHUB_REF="refs/heads/catalog-maintenance-v2",
                             GITHUB_EVENT_NAME="workflow_dispatch")

    def test_invalid_context_stops_before_fetch(self):
        for change in ({"SYNC_WRITE": "1"}, {"GITHUB_REF": "refs/heads/main"},
                       {"GITHUB_EVENT_NAME": "push"}, {"GITHUB_EVENT_NAME": "schedule"},
                       {"CATALOG_WRITE_MODE": "release"}, {"CATALOG_COMPANY_GROUPS": "0"}):
            with self.subTest(change=change), patch.object(audit.os, "getenv", (self.settings | change).get), \
                    patch.object(sync, "main") as fetch:
                with self.assertRaises(RuntimeError):
                    audit.main()
                fetch.assert_not_called()

    def test_temporary_export_and_cleanup(self):
        for category, expected in [("継続掲載", 0), ("不明", 1), ("削除候補", 1)]:
            p = page("private_id", "公開可")["properties"]
            p["整理区分"]["select"]["name"] = category
            rows = [{"id": "private_id", "status": "最新", "title": "private_title"}]
            paths = []
            def load(path):
                paths.append(path.parent)
                self.assertEqual(path.parent.stat().st_mode & 0o077, 0)
                return load_export(path)
            output = io.StringIO()
            with patch.object(audit.os, "getenv", self.settings.get), \
                    patch.object(sync, "main", return_value=([], rows, {"private_id": p})), \
                    patch.object(audit, "load", side_effect=load), contextlib.redirect_stdout(output):
                self.assertEqual(audit.main(), expected)
            self.assertNotIn("private_", output.getvalue())
            self.assertEqual(json.loads(output.getvalue())["review_required"], expected)
            self.assertFalse(paths[0].exists())

    def test_legacy_approval_exception_is_narrow(self):
        legacy = set(json.loads((sync.ROOT / "scripts/legacy_catalog_ids.json").read_text()))
        ident = sorted(legacy)[0]
        for name, approval, category, expected in [
            (ident, None, "継続掲載", 0),
            (ident, "承認待ち", "継続掲載", 1),
            (ident, None, "削除候補", 1),
            (ident, None, "不明", 1),
            ("not_in_legacy_test", None, "継続掲載", 1),
        ]:
            p = page(name, "公開可")["properties"]
            p["公開可否"]["select"] = {"name": approval} if approval else None
            p["整理区分"]["select"]["name"] = category
            with self.subTest(name=name, approval=approval, category=category), tempfile.TemporaryDirectory() as tmp:
                result = audit.audit(Path(tmp), [], [{"id": name, "status": "最新"}], {name: p})
                self.assertEqual(result["review_required"], expected)

    def test_cleanup_on_failure(self):
        paths = []
        def fail(directory, *args):
            paths.append(directory)
            (directory / "candidate.json").write_text("partial")
            raise OSError("disk error")
        with patch.object(audit.os, "getenv", self.settings.get), \
                patch.object(sync, "main", return_value=()), patch.object(audit, "audit", side_effect=fail):
            with self.assertRaises(OSError):
                audit.main()
        self.assertFalse(paths[0].exists())

    def test_full_dry_run(self):
        legacy = {"id_" + str(i) for i in range(615)}
        pages = [page(i, "公開可") for i in sorted(legacy)]
        for item in pages:
            props = item["properties"]
            for role in ("製造元マスター", "発行元・取扱元マスター"):
                props[role] = {"relation": []}
            props["資料記載ブランド"] = {"rich_text": []}
        old = sync.build([], pages, legacy)
        for item in pages[:19]:
            item["properties"]["整理区分"]["select"]["name"] = "削除候補"
        response = io.BytesIO(json.dumps(dict(results=pages, has_more=False)).encode())
        settings = dict(self.settings, NOTION_DATA_SOURCE_ID="0"*36,
                        NOTION_COMPANY_DATA_SOURCE_ID="1"*36, NOTION_TOKEN="mock")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("dev", "live", "scripts"):
                (root / name).mkdir()
            for name in ("dev", "live"):
                (root / name / "catalogs.js").write_text(json.dumps(old))
            (root / "scripts/legacy_catalog_ids.json").write_text(json.dumps(sorted(legacy)))
            log = io.StringIO()
            with patch.object(sync, "ROOT", root), patch.object(sync, "PATH", root/"dev/catalogs.js"), \
                    patch.object(sync.os, "environ", settings), \
                    patch.object(sync.urllib.request, "urlopen", return_value=response), \
                    patch("backfill_catalog_distributors.query", return_value=[]), \
                    patch.object(sync, "replace_outputs") as write, contextlib.redirect_stdout(log):
                self.assertEqual(audit.main(), 0)
                write.assert_not_called()
            summary = json.loads(log.getvalue())
            self.assertEqual((summary["count"], summary["removed"]), (596, 19))
            self.assertNotIn("id_", log.getvalue())
