"""Pinned #88 release checks. No network, Git operations or deployment."""
import json
from pathlib import Path

from delivery import employee, verify_pair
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


# Set only after separate human approval of BOTH projected files.
APPROVED_DELIVERY = {
    "dev": (595, "5ed16edfcfffca7c871f4118ee43f5d1b575894e4da30dbce2e134617080404e"),
    "live": (457, "c50929b7c62769dc47988d684f6a326bd0139ba5e4c848376b0ecb9416468289"),
}


def check_delivery(dev, live):
    verify_pair(dev, live)
    if APPROVED_DELIVERY is None:
        raise RuntimeError("Split catalog counts and digests await approval")
    for app, rows in (("dev", dev), ("live", live)):
        count, digest = APPROVED_DELIVERY[app]
        if len(rows) != count:
            raise ValueError("Unexpected delivery count")
        verify_candidate(rows, digest)


def verify_baseline(root):
    dev, live = [read(root / app / "catalogs.js") for app in ("dev", "live")]
    if dev == live:
        check(dev)  # Only the immutable #88 snapshot may use the old format.
    else:
        check_delivery(dev, live)


def verify_site(root):
    dev, live = [read(root / app / "catalogs.js") for app in ("dev", "live")]
    check_delivery(dev, live)
    ledger = json.loads((root / "scripts/retired_catalog_ids.json").read_text())
    active = {key(r["id"]) for r in dev}
    if not ledger or any(key(v) != k or k in active for k, v in ledger.items()):
        raise ValueError("Invalid retirement ledger")


def stage(root, rows):
    check_delivery(rows, employee(rows))
    paths = [root / app / "catalogs.js" for app in ("dev", "live")]
    ledger = root / "scripts/retired_catalog_ids.json"
    previous = read(paths[0])
    if ledger.exists():
        if previous == rows and read(paths[1]) == employee(rows):
            raise ValueError("Delivery already staged")
        check(previous)
        check(read(paths[1]))
        retired = json.loads(ledger.read_text())
        if not retired or any(key(v) != k for k,v in retired.items()):
            raise ValueError("Invalid baseline ledger")
    else:
        for path in paths:
            verify_candidate(read(path), BASELINE)
        retired = {}
    active = {key(r["id"]) for r in rows}
    retired.update({key(r["id"]): r["id"] for r in previous if key(r["id"]) not in active})
    retired = {k:v for k,v in retired.items() if k not in active}
    def payload(records):
        return "window.CATALOGS=" + json.dumps(records, ensure_ascii=False, separators=(",", ":")) + ";\n"
    replace_outputs({paths[0]: payload(rows), paths[1]: payload(employee(rows)),
                     ledger: json.dumps(retired, sort_keys=True) + "\n"})
    verify_site(root)


def verify_published_site(root):
    if (root / "scripts/auto_delivery_receipt.json").exists():
        from auto_delivery_receipt import verify
        verify(root)
    else:
        verify_site(root)


if __name__ == "__main__":
    verify_published_site(Path(__file__).resolve().parents[1])
