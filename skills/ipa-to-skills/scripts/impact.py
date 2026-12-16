"""Conservative impact analysis of two local IPA snapshots. Never run source code."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan import inspect, normalize, read_json, validate


def snapshot(path, entry):
    report = inspect(path, entry)
    if any(row["artifact"] != "verified" for row in report["nodes"]):
        raise ValueError("incomplete snapshot")
    data = path.read_bytes()
    if sha256(data).hexdigest() != report["manifest_sha256"]:
        raise ValueError("snapshot changed during analysis")
    manifest = read_json(data)
    nodes = {(normalize(n["flow_file"]), n["node_id"]): n for n in manifest["nodes"]}
    edges = {(normalize(e["flow_file"]), e["sourceNode"], e["targetNode"],
              e.get("source", ""), e.get("target", "")) for e in manifest["edges"]}
    return report, manifest, nodes, edges


def compare(before, after, plan, external=False):
    entry = plan["entry"]
    old, a, left, e1 = snapshot(before, entry)
    new, b, right, e2 = snapshot(after, entry)
    if validate(old, plan):
        raise ValueError("invalid baseline plan")
    reasons = set()
    if external:
        reasons.add("external_change")
    if new["gaps"]:
        reasons.add("incomplete_graph")
    changes = defaultdict(set)
    graph = defaultdict(set)
    calls = defaultdict(set)
    entries = defaultdict(set)
    invokes = defaultdict(set)
    for flow, src, dst, _, _ in e1 | e2:
        graph[flow, src].add((flow, dst))
        if src.startswith("process_start"):
            entries[flow].add((flow, src))
    for flow, src, dst, _, _ in e1 ^ e2:
        changes[flow, src].add("edge")
        changes[flow, dst].add("edge")
    for index in (left, right):
        for key, node in index.items():
            if not node.get("properties_sha256"):
                reasons.add("legacy_snapshot")
            if node["component"] == "sub_process":
                target = node.get("input_vars", {}).get("process_path")
                if isinstance(target, str) and target.strip():
                    calls[normalize(target)].add(key)
                    invokes[key].update(entries[normalize(target)])
    defaults = []
    for manifest in (a, b):
        if "flow_defaults_sha256" not in manifest:
            reasons.add("legacy_snapshot")
        defaults.append({normalize(k): v for k, v in manifest.get("flow_defaults_sha256", {}).items()})
    for key in left.keys() | right.keys():
        if key not in left:
            changes[key].add("added")
        elif key not in right:
            changes[key].add("removed")
        else:
            for field in ("properties_sha256", "component", "code_hash", "input_vars", "output_vars"):
                if left[key].get(field) != right[key].get(field):
                    changes[key].add(field)
        flow = key[0].split("::")[0]
        if defaults[0].get(flow) != defaults[1].get(flow):
            changes[key].add("defaults")
    old_paths = {(n["flow"], n["node"]): n["path"] for n in old["nodes"]}
    for row in new["nodes"]:
        key = row["flow"], row["node"]
        if key in old_paths and old_paths[key] != row["path"]:
            changes[key].add("reachability")
    if any("::" in key[0] for key in changes):
        reasons.add("nested_scope")

    # A changed callee affects the continuation of its caller. Returning to
    # the call site must not re-enter the callee and mark its earlier steps.
    seen = set()
    pending = [(key, False) for key in changes]
    while pending:
        key, returning = pending.pop()
        if (key, returning) in seen:
            continue
        seen.add((key, returning))
        pending.extend((n, False) for n in graph.get(key, ()))
        if not returning:
            pending.extend((n, False) for n in invokes.get(key, ()))
        pending.extend((n, True) for n in calls.get(key[0], ()))
    affected = {key for key, _ in seen}

    direct, downstream = [], []
    for position, cap in enumerate(plan["capabilities"], 1):
        refs = {(normalize(r["flow"]), r["node"]) for r in cap["sources"]}
        if refs.intersection(changes):
            direct.append(position)
        elif reasons or refs.intersection(affected):
            downstream.append(position)
    return {
        "ok": True, "stage": "impact", "production": "skipped",
        "snapshot_changed": old["manifest_sha256"] != new["manifest_sha256"],
        "review_required": bool(changes or reasons), "full_review_reasons": sorted(reasons),
        "direct": direct, "downstream": downstream,
        "changes": [{"flow": f, "node": n, "fields": sorted(changes[f, n])}
                    for f, n in sorted(changes)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--external-change", action="store_true")
    args = parser.parse_args()
    try:
        result = compare(args.before, args.after, read_json(args.plan.read_bytes()),
                         args.external_change)
    except (OSError, ValueError, TypeError, AttributeError, KeyError, RuntimeError):
        result = {"ok": False, "stage": "impact", "production": "skipped",
                  "review_required": True, "error": "check both snapshots and baseline plan"}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
