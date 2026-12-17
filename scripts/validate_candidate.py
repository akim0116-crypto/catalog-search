"""Manual maintenance audit. Only aggregate results leave the temporary directory."""
from collections import Counter
import contextlib
import csv
import json
import os
from pathlib import Path
import subprocess
import tempfile

import sync_catalog_dev as sync
from audit_candidates import index, issues, load

BRANCH = "catalog-maintenance-v2"
REQUIRED = {"SYNC_WRITE": "0", "CATALOG_WRITE_MODE": "preview",
            "CATALOG_COMPANY_SEARCH": "1", "CATALOG_COMPANY_GROUPS": "1",
            "CATALOG_TITLE_PREVIEW": "1"}


def check_context():
    if any(os.getenv(k) != v for k, v in REQUIRED.items()):
        raise RuntimeError("Invalid validation settings")
    if os.getenv("GITHUB_ACTIONS") == "true":
        if (os.getenv("GITHUB_EVENT_NAME") != "workflow_dispatch" or
                os.getenv("GITHUB_REF") != "refs/heads/" + BRANCH):
            raise RuntimeError("Manual maintenance run required")
    else:
        branch = subprocess.check_output(["git", "branch", "--show-current"],
                                         cwd=sync.ROOT, text=True).strip()
        if branch != BRANCH:
            raise RuntimeError("Maintenance branch required")


def audit(directory, old, rows, properties):
    previous = index(old, "id")
    current = index(rows, "id")
    if not current:
        raise ValueError("Empty candidate")
    candidate = directory / "candidate.json"
    candidate.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    review = directory / "review.csv"
    with review.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["DriveファイルID", "公開可否", "整理区分"])
        for ident in sorted(current):
            p = properties[ident]
            writer.writerow([ident, sync.select(p, "公開可否"), sync.select(p, "整理区分")])
    with review.open(encoding="utf-8", newline="") as f:
        checks = index(csv.DictReader(f), "DriveファイルID")
    exported = load(candidate)
    if exported != current:
        raise ValueError("Export mismatch")
    legacy = set(json.loads((sync.ROOT / 'scripts/legacy_catalog_ids.json').read_text()))
    if len(legacy) != 615:
        raise ValueError('Invalid legacy allowlist')
    legacy_accepted = {ident for ident in current if ident in legacy and not checks[ident]['公開可否'].strip()}
    findings = [(ident, reason) for ident, reason in issues(exported, checks)
                if not (ident in legacy_accepted and reason == '公開可の確認なし')]
    flagged = {ident for ident, _ in findings}
    reason_counts = dict(sorted(Counter(reason for _, reason in findings).items()))
    summary = dict(count=len(current), baseline=len(previous),
                   added=len(current.keys() - previous.keys()),
                   removed=len(previous.keys() - current.keys()),
                   changed=sum(previous[i] != current[i] for i in previous.keys() & current.keys()),
                   review_required=len(flagged), review_reason_counts=reason_counts,
                   legacy_accepted=len(legacy_accepted),
                   sha256=sync.candidate_digest(rows))
    (directory / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    return summary


def main():
    check_context()
    # Existing sync diagnostics include individual Drive IDs.
    with tempfile.TemporaryDirectory(prefix="catalog-audit-", dir="/tmp") as tmp:
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
            summary = audit(Path(tmp), *sync.main())
        if not summary["review_required"] and os.getenv("CATALOG_CANDIDATE_UI") == "1":
            env = {k: v for k, v in os.environ.items() if not k.startswith("NOTION_")}
            result = subprocess.run(["node", "scripts/test_candidate_browser.cjs", str(Path(tmp) / "candidate.json")], cwd=sync.ROOT, env=env, capture_output=True, text=True)
            if result.returncode:
                raise RuntimeError("Candidate UI validation failed")
            summary["ui"] = json.loads(result.stdout)
    print(json.dumps(summary, sort_keys=True))
    return int(bool(summary["review_required"]))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit("Candidate validation failed. No candidate retained.") from None
