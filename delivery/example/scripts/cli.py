"""Synthetic offline example. Reads one JSON file, emits one JSON result."""
import argparse
from datetime import date
import json
from pathlib import Path
import sys


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError
    return value.strip()


def day(value):
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError
    return parsed


def unique(rows):
    if not isinstance(rows, list):
        raise ValueError
    items = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError
        key = text(row["id"])
        if key in items and json.dumps(row, sort_keys=True) != json.dumps(items[key], sort_keys=True):
            raise ValueError
        items[key] = row
    return sorted(items.items())


def reconcile(data, items):
    result = {"matched": [], "different": [], "review": []}
    for key, row in items:
        values = [row.get("expected"), row.get("actual")]
        if row.get("confident", True) is not True or not all(
                isinstance(v, str) and v.strip() for v in values):
            result["review"].append(key)
        else:
            result["matched" if values[0] == values[1] else "different"].append(key)
    return result


def summary(data, items):
    if type(data["expected_count"]) is not int or len(items) != data["expected_count"]:
        raise ValueError
    groups = {}
    for _, row in items:
        if type(row["done"]) is not bool:
            raise ValueError
        bucket = groups.setdefault(text(row["group"]), {"total": 0, "done": 0})
        bucket["total"] += 1
        bucket["done"] += int(row["done"])
    return {"groups": groups}


def reminders(data, items):
    today = day(data["as_of"])
    buckets = {"pending": "candidates", "unknown": "reconcile", "unrecorded": "record_only",
               "sent": "skip", "cancelled": "skip"}
    result = {name: [] for name in buckets.values()}
    for key, row in items:
        bucket = buckets[row["state"]]
        if day(row["due"]) > today and bucket == "candidates":
            bucket = "skip"
        result[bucket].append(key)
    return result


def main():
    handlers = {"reconcile": reconcile, "summary": summary, "reminders": reminders}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=handlers)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8-sig"))
        items = unique(data["rows"])
        result = handlers[args.action](data, items)
        output = {"ok": True, "count": len(items), "result": result}
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        output = {"ok": False, "error": "invalid_or_incomplete_input"}
    print(json.dumps(output, ensure_ascii=False, sort_keys=True))
    return 0 if output["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
