"""Build two host distributions from one explicitly reviewed source without running it."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

TOOLS = Path(__file__).resolve().parents[1] / "skills" / "ipa-to-skills" / "scripts"
sys.path.insert(0, str(TOOLS))
from package_skill import LIMIT, build, checked_file, require
from plan import inspect, read_json, validate


def label(spec, key, maximum):
    value = spec[key]
    require(isinstance(value, str) and value.strip() == value and 1 <= len(value) <= maximum
            and value.isprintable() and "<" not in value and ">" not in value, key)
    return value


def check_plan(manifest, path, spec):
    """Check local references only. Never serialize the plan into a package."""
    plan = read_json(path.read_bytes())
    inventory = inspect(manifest, plan["entry"])
    require(plan.get("review_status") == "reviewed" and not validate(inventory, plan),
            "plan must be reviewed and valid")
    caps = {item["id"]: item for item in plan["capabilities"]}
    selected = spec["capability_ids"]
    require(isinstance(selected, list) and selected and len(set(selected)) == len(selected),
            "select reviewed capabilities")
    for cid in selected:
        cap = caps[cid]
        # Packaging a connector does not execute it or authorize a remote action.
        require(cap["placement"] != "retain", "retained capability")
        require(cap.get("authentication", "unknown") != "unknown", "unresolved authentication")


def assemble(source, spec):
    name = label(spec, "name", 64)
    require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name), "name")
    title = label(spec, "title", 64)
    summary = label(spec, "summary", 64)
    require(len(summary) >= 25, "summary")
    description = label(spec, "description", 1024)
    files = spec["files"]
    require(isinstance(files, list) and files and all(isinstance(f, str) for f in files),
            "invalid file list")
    require(len(set(f.casefold() for f in files)) == len(files), "duplicate files")
    require("scripts/cli.py" in files, "missing public entry")
    quote = lambda text: json.dumps(text, ensure_ascii=False)
    header = "---\nname: " + name + "\ndescription: " + quote(description) + "\n"
    body = spec["instructions"]
    require(isinstance(body, str) and body.strip() and "scripts/cli.py" in body, "instructions")
    body = "---\n\n# " + title + "\n\n" + body.strip() + "\n"
    interface = ("interface:\n  display_name: " + quote(title)
                 + "\n  short_description: " + quote(summary)
                 + "\n  default_prompt: " + quote("$" + name + " " + summary) + "\n")
    hashes, payloads = {}, {}
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / name
        remaining = LIMIT
        for item in files:
            require(item.split("/")[0] in ("scripts", "assets", "references", "fixtures", "evals"),
                    "reserved location")
            path = checked_file(source, item)
            with path.open("rb") as handle:
                data = handle.read(remaining + 1)
            remaining -= len(data)
            require(remaining >= 0, "size")
            dest = root / item
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as handle:
                handle.write(data)
            hashes[item] = sha256(data).hexdigest()

        for host in ("mobilework", "codex"):
            entries = files + ["SKILL.md"]
            extra = ""
            if host == "codex":
                (root / "agents").mkdir()
                (root / "agents/openai.yaml").write_bytes(interface.encode("utf-8"))
                entries.append("agents/openai.yaml")
            else:
                extra = 'metadata: {"clawdbot":{"emoji":"📋"}}\n'
            (root / "SKILL.md").write_bytes((header + extra + body).encode("utf-8"))
            payloads[host] = build(root, entries)
    return hashes, payloads


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="reviewed directory containing skill.json")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        spec = read_json((args.source / "skill.json").read_bytes())
        require(bool(args.manifest) == bool(args.plan), "provide both inputs")
        if args.plan:
            check_plan(args.manifest, args.plan, spec)
        else:
            require("capability_ids" not in spec, "missing plan")
        hashes, payloads = assemble(args.source, spec)
        report = {"format": 2, "plan_checked": bool(args.plan), "files": hashes,
                  "archives": {host: sha256(data).hexdigest() for host, data in payloads.items()},
                  "production": "not_run", "host_invocation": "not_measured"}
        outputs = {host + ".zip": data for host, data in payloads.items()}
        outputs["build.json"] = json.dumps(report, sort_keys=True, indent=2).encode("utf-8")
        if not args.verify:
            args.destination.mkdir(parents=True, exist_ok=False)
        for filename, data in outputs.items():
            path = args.destination / filename
            if args.verify:
                with path.open("rb") as f:
                    actual = f.read(len(data) + 1)
                    if filename == "build.json" and actual != data:
                        # v3.4.0 used a different status label. Still compare every byte.
                        legacy = dict(report, format=1, production="skipped")
                        data = json.dumps(legacy, sort_keys=True, indent=2).encode("utf-8")
                    require(actual == data, "output mismatch")
            else:
                with path.open("xb") as f:
                    f.write(data)
        print(json.dumps({"ok": True, "verified": args.verify, "archives": report["archives"]}))
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AttributeError):
        print(json.dumps({"ok": False, "error": "Check source, plan, file list and destination."}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
