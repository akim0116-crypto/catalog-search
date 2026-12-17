"""Read-only comparison of two catalogs.js exports and a UTF-8 review CSV.

CSV columns: DriveファイルID,公開可否,整理区分. No Notion access or writes.
"""
import argparse
import csv
import json
from pathlib import Path
from sync_catalog_dev import key


def index(rows, field):
    result = {}
    for row in rows:
        ident = key(row[field].strip())
        if not ident or ident in result:
            raise ValueError("Missing or duplicate ID: " + ident)
        result[ident] = row
    return result


def load(path):
    text = path.read_text(encoding="utf-8-sig").strip()
    return index(json.loads(text.removeprefix("window.CATALOGS=").removesuffix(";")), "id")


KNOWN_CATEGORIES = {"継続掲載", "修正必要", "旧版・参考資料", "判断待ち"}


def issues(current, review):
    for ident in sorted(current):
        row = review.get(ident)
        if not row or not (row.get("整理区分") or "").strip():
            yield ident, "整理区分未確認"
        elif row["整理区分"].strip() == "削除候補":
            yield ident, "削除候補"
        elif row["整理区分"].strip() not in KNOWN_CATEGORIES:
            yield ident, "想定外の整理区分"
        if not row or (row.get("公開可否") or "").strip() != "公開可":
            yield ident, "公開可の確認なし"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "current", "review"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    old, new = load(args.previous), load(args.current)
    if not old or not new:
        raise ValueError("Empty candidate")
    print(len(old), "->", len(new))
    for ident in sorted(old.keys() | new.keys()):
        if ident not in old:
            print("追加", ident)
        elif ident not in new:
            print("除外", ident)
        elif old[ident] != new[ident]:
            fields = old[ident].keys() | new[ident].keys()
            print("変更", ident, sorted(k for k in fields if k not in old[ident] or k not in new[ident] or old[ident][k] != new[ident][k]))
    with args.review.open(encoding="utf-8-sig", newline="") as f:
        review = index(csv.DictReader(f), "DriveファイルID")
    findings = list(issues(new, review))
    for ident, reason in findings:
        print(reason, ident)
    print("要確認ID数", len({i for i, _ in findings}))
    return int(bool(findings))


if __name__ == "__main__":
    raise SystemExit(main())
