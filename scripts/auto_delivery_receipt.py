"""Integrity receipt for a validated recurring delivery, not an approval source."""
import json
from pathlib import Path
from delivery import verify_pair
from release_gate import read
from sync_catalog_dev import candidate_digest, key

def snapshot(root):
    root = Path(root)
    dev, live = [read(root / app / "catalogs.js") for app in ("dev", "live")]
    verify_pair(dev, live)
    ledger = json.loads((root / "scripts/retired_catalog_ids.json").read_text())
    if not ledger or any(key(v) != k for k, v in ledger.items()):
        raise ValueError("Invalid retirement ledger")
    if set(ledger).intersection(key(r["id"]) for r in dev):
        raise ValueError("Active retired ID")
    return {"version": 1, "dev": {"count": len(dev), "sha256": candidate_digest(dev)},
            "live": {"count": len(live), "sha256": candidate_digest(live)}}

def verify(root):
    root = Path(root)
    receipt = json.loads((root / "scripts/auto_delivery_receipt.json").read_text())
    if receipt != snapshot(root):
        raise ValueError("Delivery receipt mismatch")

def write(root, summary):
    root = Path(root)
    result = snapshot(root)
    if (summary["review_required"] or summary["removed"] or
        result["dev"] != {"count": summary["count"], "sha256": summary["sha256"]} or
        result["live"] != {"count": summary["employee_count"], "sha256": summary["employee_sha256"]}):
        raise ValueError("Unvalidated delivery")
    (root / "scripts/auto_delivery_receipt.json").write_text(json.dumps(result, sort_keys=True)+"\n")
    verify(root)
