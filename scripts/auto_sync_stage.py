"""Prepare a recurring delivery in an isolated directory, never publish."""
import json
from pathlib import Path
from delivery import employee, verify_pair
from sync_catalog_dev import key, candidate_digest, replace_outputs
from release_gate import read

def stage(root, rows, summary):
    root = Path(root)
    paths = [root / app / "catalogs.js" for app in ("dev", "live")]
    ledger = root / "scripts/retired_catalog_ids.json"
    old, old_live = map(read, paths)
    verify_pair(old, old_live)
    live = employee(rows)
    verify_pair(rows, live)
    if (summary["review_required"] or summary["removed"] or
        summary["baseline"] != len(old) or
        summary["count"] != len(rows) or
        summary["employee_count"] != len(live) or
        summary["sha256"] != candidate_digest(rows) or
        summary["employee_sha256"] != candidate_digest(live)):
        raise ValueError("Candidate requires manual review")
    retired = json.loads(ledger.read_text())
    active = {key(r["id"]) for r in rows}
    if not retired or any(key(v) != k for k, v in retired.items()):
        raise ValueError("Invalid retirement ledger")
    if not {key(r["id"]) for r in old}.issubset(active):
        raise ValueError("Unexpected removal")
    if active.intersection(retired):
        raise ValueError("Retired ID requires manual review")
    if old == rows and old_live == live:
        return False
    def payload(records):
        return "window.CATALOGS=" + json.dumps(records, ensure_ascii=False, separators=(",", ":")) + ";\n"
    replace_outputs({paths[0]: payload(rows), paths[1]: payload(live)})
    if read(paths[0]) != rows or read(paths[1]) != live:
        raise ValueError("Staging verification failed")
    return True
