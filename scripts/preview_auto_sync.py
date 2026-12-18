"""Read-only recurring sync rehearsal; never writes catalog or Notion."""
import contextlib
import json
import os
from pathlib import Path
import tempfile
import shutil
from auto_sync_stage import stage
from auto_delivery_receipt import write, verify

import sync_catalog_dev as sync
from validate_candidate import audit
from delivery import employee, verify_pair

def main():
    required = {"SYNC_WRITE": "0", "CATALOG_WRITE_MODE": "preview",
                "CATALOG_COMPANY_SEARCH": "1", "CATALOG_COMPANY_GROUPS": "1",
                "CATALOG_TITLE_PREVIEW": "0"}
    if any(os.getenv(k) != v for k, v in required.items()):
        raise RuntimeError("Read-only settings required")
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
            old, rows, props = sync.main()
            summary = audit(Path(tmp), old, rows, props)
            verify_pair(rows, employee(rows))
        if not summary["review_required"]:
            rehearsal = Path(tmp) / "rehearsal"
            for app in ("dev", "live"):
                (rehearsal / app).mkdir(parents=True)
                shutil.copyfile(sync.ROOT / app / "catalogs.js", rehearsal / app / "catalogs.js")
            (rehearsal / "scripts").mkdir()
            shutil.copyfile(sync.ROOT / "scripts/retired_catalog_ids.json",
                            rehearsal / "scripts/retired_catalog_ids.json")
            summary["staged_change"] = stage(rehearsal, rows, summary)
            write(rehearsal, summary)
            verify(rehearsal)
            summary["receipt_verified"] = True
        print(json.dumps(summary, sort_keys=True))
        return int(bool(summary["review_required"]))

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit("Automatic sync preview failed; no publication") from None
