"""Pinned #88 release checks. No network, Git operations or deployment."""
import json
from pathlib import Path

from sync_catalog_dev import key, replace_outputs, verify_candidate

COUNT = 595
SHA256 = "f26e8176bdbc8e732ae5eaca2247a01daea41e7a727e4918a3c845dcac775cae"
BASELINE = "00a0b26e29e6defcba98c2f552c6ebfbc3a182b80910d54b9e69199a46eaae97"


def check(rows):
    if len(rows) != COUNT or len({key(r["id"]) for r in rows}) != COUNT:
        raise ValueError("Expected 595 unique documents")
    verify_candidate(rows, SHA256)


def read(path):
    text = path.read_text(encoding="utf-8").strip()
    if not text.startswith("window.CATALOGS=") or not text.endswith(";"):
        raise ValueError("Invalid catalog wrapper")
    return json.loads(text[len("window.CATALOGS="):-1])


def verify_site(root):
    for app in ("dev", "live"):
        check(read(root / app / "catalogs.js"))
    ledger = json.loads((root / "scripts/retired_catalog_ids.json").read_text())
    active = {key(r["id"]) for r in read(root / "live/catalogs.js")}
    if not ledger or any(key(v) != k or k in active for k, v in ledger.items()):
        raise ValueError("Invalid retirement ledger")


def stage(root, rows):
    check(rows)
    paths = [root / app / "catalogs.js" for app in ("dev", "live")]
    ledger = root / "scripts/retired_catalog_ids.json"
    if ledger.exists():
        raise ValueError("Expected the original baseline without a ledger")
    for path in paths:
        previous = read(path)
        verify_candidate(previous, BASELINE)
    active = {key(r["id"]) for r in rows}
    retired = {key(r["id"]): r["id"] for r in previous if key(r["id"]) not in active}
    payload = "window.CATALOGS=" + json.dumps(rows, ensure_ascii=False, separators=(",", ":")) + ";\n"
    replace_outputs({paths[0]: payload, paths[1]: payload,
                     ledger: json.dumps(retired, sort_keys=True) + "\n"})
    verify_site(root)


if __name__ == "__main__":
    verify_site(Path(__file__).resolve().parents[1])
