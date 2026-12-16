"""Build or compare a deterministic, explicitly listed skill ZIP without executing it."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import stat
import sys
import zipfile


ROOTS = {"scripts", "references", "assets", "agents", "evals", "fixtures"}
EXCLUDED = {"manifest.json", "previous_manifest.json", "globalparams.json",
            "project.json", "project.rpa", "component_usage_counts.json", "__pycache__"}
LIMIT = 32 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_file(root, name):
    require(isinstance(name, str), "file entries must be strings")
    parts = name.split("/")
    require(name == "SKILL.md" or (len(parts) >= 2 and parts[0] in ROOTS),
            "unsupported package location")
    path = root
    for part in parts:
        require(part and not part.startswith(".") and not part.endswith((" ", "."))
                and not re.search(r'[\\:*?"<>|\x00-\x1f]', part)
                and not re.match(r"(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)", part),
                "unsafe file name")
        lower = part.casefold()
        require(lower not in EXCLUDED and not lower.endswith((
            ".private.json", ".heuristic.json", ".log", ".pyc", ".env", ".pem",
            ".key", ".pfx", ".p12", ".bak", ".zip")), "private or generated file")
        path = path / part
        info = path.lstat()
        require(not stat.S_ISLNK(info.st_mode)
                and not getattr(info, "st_file_attributes", 0) & 0x400,
                "links and reparse points are not supported")
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "expected regular file")
    return path


def build(root, names):
    require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", root.name)
            and len(root.name) <= 64, "invalid skill directory name")
    require(isinstance(names, list) and "SKILL.md" in names
            and all(isinstance(n, str) for n in names), "expected a file list with SKILL.md")
    require(len(names) == len({n.casefold() for n in names}), "duplicate file names")
    remaining = LIMIT
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name in sorted(names):
            path = checked_file(root, name)
            with path.open("rb") as handle:
                data = handle.read(remaining + 1)
            remaining -= len(data)
            require(remaining >= 0, "package exceeds 32 MiB")
            if name == "SKILL.md":
                lines = data.decode("utf-8-sig").splitlines()
                require(lines and lines[0] == "---" and "---" in lines[1:],
                        "missing frontmatter")
                fields = [line[5:].strip() for line in lines[1:lines.index("---", 1)]
                          if line.startswith("name:")]
                require(fields == [root.name], "expected one plain name matching the directory")
            # Fixed timestamp, storage and permissions keep builds independent
            # of mtimes, compression libraries and the machine's local timezone.
            entry = zipfile.ZipInfo(root.name + "/" + name)
            entry.create_system = 3
            entry.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(entry, data)
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", type=Path)
    parser.add_argument("files", type=Path, help="reviewed JSON array of relative paths")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--verify", action="store_true", help="compare without extracting")
    args = parser.parse_args()
    stage = "verify" if args.verify else "build"
    try:
        root = args.skill.resolve(strict=True)
        require(args.archive.suffix.lower() == ".zip" and root not in args.archive.resolve().parents,
                "use a ZIP outside the skill directory")
        names = json.loads(args.files.read_text(encoding="utf-8-sig"))
        payload = build(root, names)
        if args.verify:
            with args.archive.open("rb") as f:
                require(f.read(len(payload) + 1) == payload, "archive differs from reviewed inputs")
        else:
            with args.archive.open("xb") as f:
                f.write(payload)
        result = {"ok": True, "files": len(names), "sha256": sha256(payload).hexdigest()}
    except FileExistsError:
        result = {"ok": False, "error": "output already exists"}
    except (OSError, UnicodeError, json.JSONDecodeError, RuntimeError, RecursionError):
        result = {"ok": False, "error": "check input format, files and permissions"}
    except ValueError as exc:
        result = {"ok": False, "error": str(exc)}
    print(json.dumps(dict(result, stage=stage)))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
