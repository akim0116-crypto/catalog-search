"""Audit in temporary storage. Explicit local staging requires the pinned release."""
from collections import Counter
import contextlib
import csv
import json
import os
from pathlib import Path
import subprocess
import shutil
import tempfile
import argparse
import release_gate
from delivery import employee, verify_pair

import sync_catalog_dev as sync
from audit_candidates import index, issues, load

RC = "catalog-release-candidate"
BRANCHES = ("catalog-maintenance-v2", "catalog-final-usability", RC)
REQUIRED = {"SYNC_WRITE": "0", "CATALOG_WRITE_MODE": "preview",
            "CATALOG_COMPANY_SEARCH": "1", "CATALOG_COMPANY_GROUPS": "1",
            "CATALOG_TITLE_PREVIEW": "1"}


def check_context():
    if any(os.getenv(k) != v for k, v in REQUIRED.items()):
        raise RuntimeError("Invalid validation settings")
    if os.getenv("GITHUB_ACTIONS") == "true":
        if (os.getenv("GITHUB_EVENT_NAME") != "workflow_dispatch" or
                os.getenv("GITHUB_REF") not in {"refs/heads/" + b for b in BRANCHES}):
            raise RuntimeError("Manual maintenance run required")
        branch = os.getenv("GITHUB_REF").split("/")[-1]
    else:
        branch = subprocess.check_output(["git", "branch", "--show-current"],
                                         cwd=sync.ROOT, text=True).strip()
        if branch not in BRANCHES:
            raise RuntimeError("Maintenance branch required")
    return branch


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
    for ident, record in current.items():
        if properties[ident].get('_archived'):
            findings.append((ident, 'アーカイブ'))
        if (checks[ident]['整理区分']=='旧版・参考資料') != bool(record.get('referenceOnly')):
            findings.append((ident, '参考資料区分の不一致'))
    flagged = {ident for ident, _ in findings}
    reason_counts = dict(sorted(Counter(reason for _, reason in findings).items()))
    live = employee(rows)
    verify_pair(rows, live)
    (directory / "employee.json").write_text(json.dumps(live, ensure_ascii=False), encoding="utf-8")
    summary = dict(employee_count=len(live), employee_sha256=sync.candidate_digest(live), count=len(current), baseline=len(previous),
                   added=len(current.keys() - previous.keys()),
                   removed=len(previous.keys() - current.keys()),
                   changed=sum(previous[i] != current[i] for i in previous.keys() & current.keys()),
                   review_required=len(flagged), review_reason_counts=reason_counts,
                   legacy_accepted=len(legacy_accepted),
                   sha256=sync.candidate_digest(rows))
    (directory / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    return summary


def main(stage_release=False, *, on_verified=None):
    branch = check_context()
    if stage_release and (branch != RC or os.getenv("GITHUB_ACTIONS") or
                          subprocess.check_output(["git", "status", "--porcelain"], cwd=sync.ROOT)):
        raise RuntimeError("Staging requires a clean local release candidate")
    if branch in (RC, "catalog-final-usability") and os.getenv("CATALOG_CANDIDATE_UI") != "1":
        raise RuntimeError("Release audit requires both browsers")
    # Existing sync diagnostics include individual Drive IDs.
    with tempfile.TemporaryDirectory(prefix="catalog-audit-", dir="/tmp") as tmp:
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
            snapshot = sync.main()
            summary = audit(Path(tmp), *snapshot)
        if not summary["review_required"] and os.getenv("CATALOG_CANDIDATE_UI") == "1":
            env = {k: v for k, v in os.environ.items() if not k.startswith("NOTION_")}
            result = subprocess.run(["node", "scripts/test_candidate_browser.cjs", str(Path(tmp) / "candidate.json"), str(Path(tmp) / "employee.json")], cwd=sync.ROOT, env=env, capture_output=True, text=True)
            if result.returncode:
                raise RuntimeError("Candidate UI validation failed")
            summary["ui"] = json.loads(result.stdout)
        if branch in (RC, "catalog-final-usability") and not summary["review_required"]:
            coverage = {(item["engine"], item["app"]) for item in summary["ui"]}
            if coverage != {(e, a) for e in ("webkit", "chromium") for a in ("dev", "live")}:
                raise RuntimeError("Incomplete browser validation")
        if branch == RC and not summary["review_required"]:
            rows = snapshot[1]
            release_gate.check_delivery(rows, employee(rows))
            # Rehearse the exact three-file change without modifying the checkout.
            if snapshot[0] == rows and release_gate.read(sync.ROOT / "live/catalogs.js") == employee(rows):
                release_gate.verify_site(sync.ROOT)
            else:
                rehearsal = Path(tmp) / "rehearsal"
                for app in ("dev", "live"):
                    (rehearsal / app).mkdir(parents=True)
                    shutil.copyfile(sync.ROOT / app / "catalogs.js", rehearsal / app / "catalogs.js")
                (rehearsal / "scripts").mkdir()
                ledger = sync.ROOT / "scripts/retired_catalog_ids.json"
                if ledger.exists():
                    shutil.copyfile(ledger, rehearsal / "scripts" / ledger.name)
                release_gate.stage(rehearsal, rows)
                if on_verified is not None:
                    on_verified(rows)
                if stage_release:
                    release_gate.stage(sync.ROOT, rows)
    print(json.dumps(summary, sort_keys=True))
    return int(bool(summary["review_required"]))


if __name__ == "__main__":
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument("--stage-release", action="store_true")
        raise SystemExit(main(parser.parse_args().stage_release))
    except Exception:
        raise SystemExit("Candidate validation failed. Check the working tree before retrying.") from None
