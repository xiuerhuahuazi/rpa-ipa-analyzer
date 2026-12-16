"""Inspect an IPA snapshot and validate a user-reviewed capability plan offline."""
import argparse
from collections import defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
import posixpath
import sys


def normalize(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid flow reference")
    return posixpath.normpath(value.strip().strip('"').replace("\\", "/"))


def read_json(data):
    obj = json.loads(data.decode("utf-8-sig"))
    if not isinstance(obj, dict):
        raise ValueError("expected a JSON object")
    return obj


def artifact(root, node):
    name = node.get("file")
    if not isinstance(name, str) or not name:
        return "missing"
    path = root / name
    if ("/" in name or "\\" in name or ":" in name or path.is_symlink()
            or path.resolve().parent != root.resolve()):
        return "unsafe"
    if not path.is_file():
        return "missing"
    expected = node.get("artifact_sha256")
    if not expected:
        return "unverified"
    return "verified" if sha256(path.read_bytes()).hexdigest() == expected else "changed"


def inspect(path, entry, dependencies=False):
    data = path.read_bytes()
    manifest = read_json(data)
    nodes = manifest["nodes"]
    edges = manifest["edges"]
    if not isinstance(nodes, list) or not nodes or not isinstance(edges, list):
        raise ValueError("expected nodes and edges")
    if manifest.get("total_nodes", len(nodes)) != len(nodes):
        raise ValueError("node count mismatch")
    index = {}
    for node in nodes:
        key = normalize(node["flow_file"]), node["node_id"]
        if not isinstance(key[1], str) or not key[1] or key in index:
            raise ValueError("missing or ambiguous node identity")
        index[key] = node

    # Edges include control nodes omitted by code extraction. Keep those
    # vertices when walking the graph. Never infer entry from list order.
    links = defaultdict(set)
    starts = defaultdict(set)
    for edge in edges:
        flow = normalize(edge["flow_file"])
        source, target = edge["sourceNode"], edge["targetNode"]
        if not all(isinstance(x, str) and x for x in (source, target)):
            raise ValueError("invalid edge")
        links[flow, source].add((flow, target))
        if source.startswith("process_start"):
            starts[flow].add((flow, source))

    entry = normalize(entry)
    known_flows = {k[0] for k in index} | set(starts)
    if entry not in known_flows:
        raise ValueError("unknown entry flow")
    gaps = set()
    if manifest.get("missing_flows"):
        gaps.add("missing_flow_file")
    if not manifest.get("edges_collected", True) or not starts[entry]:
        gaps.add("no_entry_edges")
    if len(starts[entry]) > 1:
        gaps.add("ambiguous_start")
    queue = deque(starts[entry])
    visited = set()
    while queue:
        key = queue.popleft()
        if key in visited:
            continue
        visited.add(key)
        queue.extend(links[key])
        node = index.get(key, {})
        if node.get("component") == "sub_process":
            raw = node.get("input_vars", {}).get("process_path")
            if not isinstance(raw, str) or not raw.strip() or len(starts[normalize(raw)]) != 1:
                gaps.add("unresolved_call")
            else:
                queue.extend(starts[normalize(raw)])

    rows = []
    for (flow, node_id), node in sorted(index.items()):
        state = "reachable" if (flow, node_id) in visited else "unreachable"
        # Block edges have their own scope. No implicit jump into a block.
        if node.get("parent_block") or "::" in flow or not starts[flow] or gaps:
            state = "unknown" if state != "reachable" else state
        rows.append({
            "flow": flow, "node": node_id, "path": state,
            "artifact": artifact(path.parent, node),
            "kind": node.get("artifact_kind") or node.get("extraction_method", "unknown"),
        })
    report = {"entry": entry, "manifest_sha256": sha256(data).hexdigest(),
              "gaps": sorted(gaps), "nodes": rows}
    if dependencies:
        # Embedded Python distributions may omit the script directory.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        try:
            from dataflow import analyze
        finally:
            sys.path.pop(0)
        report["dependencies"] = analyze(index, links, starts, visited, report)
    return report


def boundaries(report, plan):
    """Use one-based positions to avoid copying plan text into the result."""
    owners = defaultdict(set)
    for position, capability in enumerate(plan["capabilities"], 1):
        for ref in capability["sources"]:
            owners[normalize(ref["flow"]), ref["node"]].add(position)
    links = []
    for binding in report["dependencies"]["inputs"]:
        flow = binding["flow"]
        readers = owners[flow, binding["reader"]]
        for source in binding["writers"]:
            writers = owners[flow, source["node"]]
            for writer in sorted(writers):
                for reader in sorted(readers - {writer}):
                    links.append({"from": writer, "to": reader, "flow": flow,
                                  "writer": source["node"], "output_slot": source["output_slot"],
                                  "reader": binding["reader"], "input_slot": binding["input_slot"],
                                  "status": binding["status"]})
    unassigned = [{"flow": r["flow"], "node": r["node"]} for r in report["nodes"]
                  if r["path"] == "reachable" and r["kind"] == "code"
                  and not owners.get((r["flow"], r["node"]))]
    return {"links": links, "unassigned": unassigned}


def strings(values):
    return isinstance(values, list) and values and all(
        isinstance(v, str) and v.strip() for v in values)


def write_draft(report, destination):
    """Seed a private plan without inferring intent, permissions or equivalence."""
    if not destination.name.endswith(".private.json"):
        return {"stage": "draft", "ok": False, "errors": ["use a .private.json destination"]}
    if report["gaps"] or any(row["artifact"] != "verified" for row in report["nodes"]):
        return {"stage": "draft", "ok": False,
                "errors": ["resolve inventory gaps and verify artifacts before drafting"]}

    groups = list(report["dependencies"]["candidates"])
    covered = {(ref["flow"], ref["node"]) for group in groups for ref in group["sources"]}
    review = []
    for row in report["nodes"]:
        key = row["flow"], row["node"]
        if key in covered or row["path"] == "unreachable":
            continue
        ref = {"flow": key[0], "node": key[1]}
        if row["kind"] == "code" and row["path"] == "reachable":
            # Branches and opaque mappings still need a deliberate decision.
            groups.append({"basis": "manual_review", "sources": [ref]})
        else:
            review.append(dict(ref, path=row["path"], kind=row["kind"]))

    capabilities = []
    for group in groups:
        identity = json.dumps(group["sources"], sort_keys=True).encode("utf-8")
        capabilities.append({
            "id": "candidate-" + sha256(identity).hexdigest()[:16],
            "basis": group["basis"], "sources": group["sources"],
            "inputs": [], "outputs": [], "tests": [], "reason": "",
            "placement": None, "effect": None, "authentication": "unknown",
            "parity": "unmeasured",
        })
    plan = {"entry": report["entry"], "manifest_sha256": report["manifest_sha256"],
            "validation_mode": "offline", "review_status": "draft",
            "coverage": "reachable_code", "capabilities": capabilities,
            "review_sources": review}
    try:
        with destination.open("x", encoding="utf-8") as stream:
            json.dump(plan, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except FileExistsError:
        return {"stage": "draft", "ok": False, "errors": ["destination already exists"]}
    return {"stage": "draft", "ok": True, "review_status": "draft",
            "capabilities": len(capabilities), "review_sources": len(review)}


def validate(report, plan):
    errors = []
    if (plan.get("review_status", "reviewed") != "reviewed"
            or ("review_sources" in plan and "review_status" not in plan)):
        errors.append("draft requires review")
    if plan.get("coverage", "selected") not in ("selected", "reachable_code"):
        errors.append("invalid coverage")
    if plan.get("validation_mode", "offline") != "offline":
        errors.append("only offline validation is supported")
    if plan.get("manifest_sha256") != report["manifest_sha256"] or plan.get("entry") != report["entry"]:
        errors.append("snapshot or entry mismatch")
    if report["gaps"]:
        errors.append("unresolved graph gaps")
    index = {(r["flow"], r["node"]): r for r in report["nodes"]}
    uncovered = {key for key, row in index.items()
                 if row["path"] == "reachable" and row["kind"] == "code"}
    ids = set()
    caps = plan.get("capabilities")
    if not isinstance(caps, list) or not caps:
        return errors + ["missing capabilities"]
    for number, cap in enumerate(caps, 1):
        prefix = "capability %d: " % number
        if cap.get("validation_mode", "offline") != "offline":
            errors.append(prefix + "only offline validation is supported")
        if cap.get("authentication", "unknown") not in (
                "none", "unknown", "sso", "login", "token", "session", "other"):
            errors.append(prefix + "invalid authentication category")
        cid = cap.get("id")
        if not strings([cid]) or cid in ids:
            errors.append(prefix + "missing or duplicate id")
        ids.add(cid)
        for field in ("inputs", "outputs", "tests"):
            if not strings(cap.get(field)):
                errors.append(prefix + "invalid " + field)
        if cap.get("placement") not in ("core", "connector", "host", "retain"):
            errors.append(prefix + "invalid placement")
        effect = cap.get("effect")
        if effect not in ("none", "file_read", "file_write", "remote_read", "remote_write"):
            errors.append(prefix + "invalid effect")
        if cap.get("placement") == "core" and effect != "none":
            errors.append(prefix + "isolate side effects from the core")
        if effect == "remote_write":
            for field in ("authorization", "idempotency_key", "reconciliation"):
                if not strings([cap.get(field)]):
                    errors.append(prefix + "missing " + field)
        if cap.get("parity") not in ("exact", "invariants", "changed", "unmeasured"):
            errors.append(prefix + "invalid parity")
        if not strings([cap.get("reason")]):
            errors.append(prefix + "missing decision rationale")
        refs = cap.get("sources")
        if not isinstance(refs, list) or not refs:
            errors.append(prefix + "missing sources")
            continue
        for ref in refs:
            key = normalize(ref["flow"]), ref["node"]
            row = index.get(key)
            uncovered.discard(key)
            if not row:
                errors.append(prefix + "unknown source")
            elif cap.get("placement") != "retain":
                if row["path"] != "reachable" or row["artifact"] != "verified":
                    errors.append(prefix + "source not reachable and verified")
                if cap.get("parity") == "exact" and row["kind"] != "code":
                    errors.append(prefix + "summary cannot establish exact behavior")
    if plan.get("coverage") == "reachable_code" and uncovered:
        errors.append("unassigned reachable scripts: %d" % len(uncovered))
    return errors


def validation_scope(plan):
    # A single authenticated step affects the whole workflow. Only category
    # labels are accepted; do not echo input values, consult a host or run code.
    modes = {c.get("authentication", "unknown") for c in plan["capabilities"]}
    if modes - {"none", "unknown"}:
        reason = "authentication_required"
    elif "unknown" in modes:
        reason = "authentication_unspecified"
    else:
        reason = "offline_only"
    return {"mode": "offline", "scope": "workflow", "production": "skipped",
            "reason": reason, "business_tests_run": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--entry", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", type=Path)
    mode.add_argument("--draft", type=Path, metavar="PLAN.private.json",
                      help="create a new local plan for human review without overwriting")
    parser.add_argument("--dependencies", action="store_true",
                        help="trace mapped inputs and suggest capability boundaries")
    args = parser.parse_args()
    try:
        report = inspect(args.manifest, args.entry, args.dependencies or args.draft is not None)
        if args.draft:
            result = write_draft(report, args.draft)
        elif args.plan:
            plan = read_json(args.plan.read_bytes())
            errors = validate(report, plan)
            result = {"stage": "plan", "ok": not errors, "errors": errors}
            if not errors:
                result["validation"] = validation_scope(plan)
                if args.dependencies:
                    result["boundaries"] = boundaries(report, plan)
                    result["dependencies"] = report["dependencies"]
        else:
            clean = not report["gaps"] and all(
                r["artifact"] == "verified" for r in report["nodes"])
            result = dict(report, stage="inventory", ok=clean)
    except ImportError:
        result = {"stage": "package", "ok": False,
                  "errors": ["check that the full scripts directory is installed"]}
    except (OSError, ValueError, TypeError, AttributeError, KeyError, RuntimeError):
        result = {"stage": "input", "ok": False,
                  "errors": ["check JSON structure, flow selection and file access"]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
