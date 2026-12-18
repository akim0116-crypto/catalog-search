"""Derive employee records without changing approved development records."""


def current(row):
    return not row.get("referenceOnly") and row.get("status") in ("最新", "要確認")


def employee(rows):
    return [r for r in rows if current(r)]


def verify_pair(dev, live):
    if any(r.get("status") not in ("最新", "要確認", "旧版", "参考資料", "旧版・参考資料")
           or not isinstance(r.get("referenceOnly", False), bool) for r in dev):
        raise ValueError("Unknown publication status")
    if not dev or not live or employee(dev) != live:
        raise ValueError("Employee catalog must equal the current development subset")
    ids = [r["id"].replace("\\_", "_") for r in dev]
    if not all(ids) or len(ids) != len(set(ids)):
        raise ValueError("Invalid catalog IDs")
