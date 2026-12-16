"""Local data-flow hints from explicit mappings. Never evaluate a script or expression."""
from collections import defaultdict


def bindings(mapping):
    """Keep only bare variable references. Positions are local to the snapshot."""
    if not isinstance(mapping, dict):
        return [], True
    values = [v if isinstance(v, str) and v.isidentifier()
              and v not in ("None", "True", "False", "true", "false", "null")
              else None for v in mapping.values()]
    return values, None in values


def trace(reader, variable, parents, starts, writes, opaque):
    """Find the first definition on each incoming path, including loop back-edges."""
    pending = list(parents[reader])
    seen, sources = set(), set()
    entry = False
    unknown = not pending
    while pending:
        key = pending.pop()
        if key in seen:
            continue
        seen.add(key)
        if key in starts:
            entry = True
        elif key not in writes or key in opaque:
            # Control vertices without metadata, calls and dynamic output
            # assignments may redefine any variable. Never guess across them.
            unknown = True
        elif variable in writes[key]:
            sources.add(key)
        else:
            pending.extend(parents[key])
    if unknown or not (sources or entry):
        status = "unknown"
    elif not sources:
        status = "from_entry"
    elif entry:
        status = "conditional"
    elif len(sources) > 1:
        status = "multiple_writers"
    else:
        status = "single_writer"
    return status, sorted(sources), entry


def chains(eligible, parents, children, consumers, definite):
    """Suggest only linear, directly connected chains with no fan-out or joins."""
    successor = {}
    for writer, reader in definite:
        if (writer != reader and {writer, reader} <= eligible
                and children[writer] == consumers[writer] == {reader}
                and parents[reader] == {writer} and len(parents[writer]) == 1
                and len(children[reader]) <= 1):
            successor[writer] = reader
    groups = []
    covered = set()
    for first in sorted(eligible - set(successor.values())):
        group = [first]
        while group[-1] in successor:
            group.append(successor[group[-1]])
        covered.update(group)
        groups.append(group)
    # A cycle has no natural entry for a single linear operation.
    groups.extend([key] for key in sorted(eligible - covered))
    return groups


def analyze(index, links, starts, visited, report):
    parents = defaultdict(set)
    children = defaultdict(set)
    for source in visited:
        for target in links.get(source, ()):
            parents[target].add(source)
            children[source].add(target)
    verified = {(row["flow"], row["node"]) for row in report["nodes"]
                if row["artifact"] == "verified" and row["kind"] == "code"
                and row["path"] == "reachable"}
    reads, writes = {}, {}
    opaque, review = set(), set()
    for key in sorted(verified):
        node = index[key]
        if (node.get("component") not in ("script_python_execute", "browser_inject_js_code")
                or node.get("parent_block") or "::" in key[0]):
            continue
        inputs, bad_input = bindings(node.get("input_vars"))
        outputs, bad_output = bindings(node.get("output_vars"))
        if bad_output or len(set(outputs)) != len(outputs):
            opaque.add(key)
        if bad_input or key in opaque:
            review.add(key)
        reads[key], writes[key] = inputs, outputs

    consumers = defaultdict(set)
    definite = set()
    inputs = []
    for reader, variables in reads.items():
        for slot, variable in enumerate(variables, 1):
            status, sources, entry = ("unknown", [], False)
            if variable is not None:
                status, sources, entry = trace(
                    reader, variable, parents, starts[reader[0]], writes, opaque)
            for writer in sources:
                consumers[writer].add(reader)
                if status == "single_writer":
                    definite.add((writer, reader))
            if status not in ("single_writer", "from_entry") or reader in sources:
                review.add(reader)
                review.update(sources)
            inputs.append({
                "flow": reader[0], "reader": reader[1], "input_slot": slot,
                "status": status, "entry_possible": entry,
                "writers": [{"node": w[1], "output_slot": writes[w].index(variable) + 1}
                            for w in sources],
            })

    # Reachability gaps block automatic grouping, not diagnostic inspection.
    eligible = set(reads) - review if not report["gaps"] else set()
    candidates = []
    for group in chains(eligible, parents, children, consumers, definite):
        candidates.append({
            "basis": "linear_dependency" if len(group) > 1 else "individual_script",
            "sources": [{"flow": k[0], "node": k[1]} for k in group],
        })
    return {
        "scope": "explicit_script_mappings", "inputs": inputs,
        "candidates": candidates,
        "review": [{"flow": k[0], "node": k[1]}
                   for k in sorted((set(index) & visited) - eligible)],
    }
