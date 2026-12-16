"""End-to-end checks using an entirely synthetic project and an isolated skill."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

SKILLS = Path(__file__).resolve().parents[1] / "skills"


def node(identity, kind, field, value):
    return {"id": identity, "component_id": kind, "properties": [
        {"type": "label", "params": [{"value": "sample"}]},
        {"type": "input_params", "params": [{"id": field, "value": value}]},
    ]}


def flow(nodes, edges):
    return {"graphData": {"nodes": nodes, "edges": [
        {"sourceNode": a, "targetNode": b} for a, b in edges]}}


def write(path, obj):
    path.write_text(json.dumps(obj), encoding="utf-8")


class PortableTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "示例 project"
        self.root.mkdir()
        self.pkg = self.root.parent / "ipa-to-skills"
        # Exercise only the files promised by the documented distribution.
        source = SKILLS / "ipa-to-skills"
        doc = (source / "references/packaging.md").read_text(encoding="utf-8")
        self.files = self.root.parent / "files.json"
        write(self.files, json.loads(doc.split("```json")[1].split("```")[0]))
        self.zip = self.root.parent / "skill.zip"
        self.execute(source / "scripts/package_skill.py", source, self.files, self.zip)
        with zipfile.ZipFile(self.zip) as archive:
            archive.extractall(self.root.parent)
        analyzer = self.root.parent / "analyzer"
        shutil.copytree(SKILLS / "rpa-ipa-analyzer" / "scripts", analyzer)
        write(self.root / "project.json", {"process_list": [
            {"process_path": "main.json"}, {"process_path": "sub.json"}]})
        write(self.root / "main.json", flow([
            node("call", "sub_process", "process_path", '"./sub.json"'),
            node("unused", "log_task", "message", "FAKE_INPUT_SENTINEL")],
            [("process_start1", "control"), ("control", "call")]))
        write(self.root / "sub.json", flow([
            node("transform", "script_python_execute", "python_script", "result = label.strip()")],
            [("process_start2", "transform"), ("transform", "transform")]))
        self.execute(analyzer / "extract_nodes.py", "extract", self.root)
        self.path = self.root / ".extracted_nodes" / "manifest.json"
        self.manifest = json.loads(self.path.read_text(encoding="utf-8"))
        self.plan = self.root / "plan.private.json"

    def execute(self, *args, code=0):
        res = subprocess.run([sys.executable, "-B", "-X", "utf8", *map(str, args)],
                             cwd=self.root.parent, capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual(res.returncode, code, res.stdout + res.stderr)
        return res.stdout

    def check(self, *args, code=0):
        out = self.execute(self.pkg / "scripts/plan.py", self.path, "--entry",
                           "main.json", *args, code=code)
        self.assertNotIn("FAKE_INPUT_SENTINEL", out)
        return json.loads(out)

    def test_files_and_paths(self):
        report = self.check()
        self.assertEqual({r["node"]: r["path"] for r in report["nodes"]},
                         {"call": "reachable", "unused": "unreachable", "transform": "reachable"})
        for item in self.manifest["nodes"]:
            file = self.path.parent / item["file"]
            self.assertTrue(file.is_file())
            self.assertNotIn("FAKE_INPUT_SENTINEL", file.read_text(encoding="utf-8"))

    def test_corruption(self):
        first, second, third = self.manifest["nodes"]
        (self.path.parent / first["file"]).unlink()
        (self.path.parent / second["file"]).write_text("modified", encoding="utf-8")
        third["file"] = "../project.json"
        write(self.path, self.manifest)
        self.assertEqual({r["artifact"] for r in self.check(code=2)["nodes"]},
                         {"missing", "changed", "unsafe"})

    def test_unknown(self):
        self.manifest["nodes"][0]["input_vars"]["process_path"] = "unknown.json"
        write(self.path, self.manifest)
        result = self.check(code=2)
        self.assertIn("unresolved_call", result["gaps"])
        self.assertEqual(result["nodes"][-1]["path"], "unknown")
        self.manifest["edges"] = []
        write(self.path, self.manifest)
        self.assertIn("no_entry_edges", self.check(code=2)["gaps"])

    def test_documented_plan(self):
        doc = (self.pkg / "references/contract.md").read_text(encoding="utf-8")
        plan = json.loads(doc.split("```json")[1].split("```")[0])
        plan["manifest_sha256"] = self.check()["manifest_sha256"]
        cap = plan["capabilities"][0]
        write(self.plan, plan)
        self.assertTrue(self.check("--plan", self.plan)["ok"])
        cap.update(placement="connector", effect="remote_write")
        write(self.plan, plan)
        self.assertEqual(len(self.check("--plan", self.plan, code=2)["errors"]), 3)
        cap.update(authorization="per item", idempotency_key="label", reconciliation="check receipt")
        write(self.plan, plan)
        self.assertTrue(self.check("--plan", self.plan)["ok"])
        self.manifest["edges"].pop()
        write(self.path, self.manifest)
        self.assertIn("snapshot or entry mismatch", self.check("--plan", self.plan, code=2)["errors"])

    def test_summary_and_disconnected_sources(self):
        report = self.check()
        cap = {"id": "sample", "inputs": ["label"], "outputs": ["result"],
               "tests": ["empty input"], "parity": "exact", "reason": "sample",
               "effect": "none", "placement": "core",
               "sources": [{"flow": "main.json", "node": "call"}]}
        plan = {"manifest_sha256": report["manifest_sha256"],
                "entry": report["entry"], "capabilities": [cap]}
        write(self.plan, plan)
        self.assertIn("summary", self.check("--plan", self.plan, code=2)["errors"][0])
        cap["sources"][0]["node"] = "unused"
        cap["parity"] = "unmeasured"
        write(self.plan, plan)
        self.assertIn("reachable", self.check("--plan", self.plan, code=2)["errors"][0])

    def test_ambiguous_start_and_legacy(self):
        self.manifest["edges"].append({"sourceNode": "process_start2",
                                       "targetNode": "unused", "flow_file": "main.json"})
        del self.manifest["nodes"][0]["artifact_sha256"]
        write(self.path, self.manifest)
        result = self.check(code=2)
        self.assertIn("ambiguous_start", result["gaps"])
        self.assertEqual(result["nodes"][0]["artifact"], "unverified")

    def test_whole_workflow_is_offline(self):
        doc = (self.pkg / "references/contract.md").read_text(encoding="utf-8")
        plan = json.loads(doc.split("```json")[1].split("```")[0])
        plan["manifest_sha256"] = self.check()["manifest_sha256"]
        cap = dict(plan["capabilities"][0], id="second", placement="connector",
                   effect="remote_read")
        plan["capabilities"].append(cap)
        for label in ("sso", "login", "token", "session", "other", "none", "unknown"):
            with self.subTest(label=label):
                cap["authentication"] = label
                write(self.plan, plan)
                result = self.check("--plan", self.plan)["validation"]
                self.assertEqual(result["scope"], "workflow")
                self.assertEqual(result["production"], "skipped")
                self.assertEqual(result["business_tests_run"], 0)
                if label not in ("none", "unknown"):
                    self.assertEqual(result["reason"], "authentication_required")
        cap["authentication"] = "FAKE_INPUT_SENTINEL"
        write(self.plan, plan)
        self.assertFalse(self.check("--plan", self.plan, code=2)["ok"])
        cap["authentication"] = "login"
        for scope in (cap, plan):
            scope["validation_mode"] = "production"
            write(self.plan, plan)
            self.assertFalse(self.check("--plan", self.plan, code=2)["ok"])
            del scope["validation_mode"]

    def test_reproducible_package_and_drift(self):
        script = self.pkg / "scripts/package_skill.py"
        write(self.pkg / "scripts/extra.json", {"private": "FAKE_INPUT_SENTINEL"})
        target = self.root.parent / "copy.zip"
        args = [script, self.pkg, self.files, target]
        built = json.loads(self.execute(*args))
        self.assertEqual(self.zip.read_bytes(), target.read_bytes())
        self.assertEqual(json.loads(self.execute(*args, "--verify"))["sha256"], built["sha256"])
        self.execute(*args, code=2)
        self.assertEqual(self.zip.read_bytes(), target.read_bytes())
        with target.open("ab") as handle:
            handle.write(b"unexpected")
        self.execute(*args, "--verify", code=2)
        with (self.pkg / "SKILL.md").open("ab") as handle:
            handle.write(b"changed")
        self.execute(script, self.pkg, self.files, self.zip, "--verify", code=2)

    def test_reject_unreviewed_inputs(self):
        script = self.pkg / "scripts/package_skill.py"
        target = self.root.parent / "bad.zip"
        for name in ("scripts/../SKILL.md", "scripts/.env", "scripts/session.private.json",
                     "scripts/manifest.json", "scripts/plan.py", "scripts/PLAN.py",
                     "/outside", "scripts/unknown.py", "scripts/a:b"):
            with self.subTest(name=name):
                write(self.files, ["SKILL.md", "scripts/plan.py", name])
                self.execute(script, self.pkg, self.files, target, code=2)
                self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
