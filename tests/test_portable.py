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


def script(identity, reads=None, writes=None, js=False):
    item = node(identity, "browser_inject_js_code" if js else "script_python_execute",
                "js_code" if js else "python_script",
                "throw new Error('offline');" if js else "raise RuntimeError('offline')")
    item["properties"][1]["params"].append({
        "id": "js_input_variables" if js else "python_input_variables",
        "value": reads or {}})
    item["properties"].append({"type": "output_params", "params": [
        {"id": "_script_execute_result", "value": writes or {}}]})
    return item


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

    def graph(self, nodes, edges):
        write(self.root / "sub.json", flow(nodes, edges))
        self.execute(self.root.parent / "analyzer/extract_nodes.py", "extract", self.root, "--force")
        return self.check("--dependencies")

    def test_reassignment_and_plan_boundaries(self):
        variable = "FAKE_INPUT_SENTINEL"
        result = self.graph([
            script("read", {"local": variable}, js=True),
            script("first", writes={"a": variable}),
            script("last", writes={"b": variable}),
            script("orphan", writes={"c": variable})],
            [("process_start1", "first"), ("first", "last"),
             ("last", "read"), ("orphan", "read")])
        self.assertNotIn("dependencies", self.check())
        deps = result["dependencies"]
        self.assertEqual(deps["inputs"][0]["writers"], [{"node": "last", "output_slot": 1}])
        groups = [[s["node"] for s in c["sources"]] for c in deps["candidates"]]
        self.assertEqual(groups, [["first"], ["last", "read"]])
        caps = [{"id": key, "inputs": ["in"], "outputs": ["out"], "tests": ["sample"],
                 "placement": "core", "effect": "none", "parity": "unmeasured",
                 "reason": "example", "sources": [{"flow": "sub.json", "node": key}]}
                for key in ("last", "read")]
        write(self.plan, {"capabilities": caps, "entry": result["entry"],
                          "manifest_sha256": result["manifest_sha256"]})
        bounds = self.check("--dependencies", "--plan", self.plan)["boundaries"]
        self.assertEqual([(b["from"], b["to"]) for b in bounds["links"]], [(1, 2)])
        self.assertEqual(bounds["unassigned"], [{"flow": "sub.json", "node": "first"}])

    def test_draft_review_and_source_coverage(self):
        self.graph([script("clean", writes={"out": "FAKE_INPUT_SENTINEL"}),
                    script("format", {"in": "FAKE_INPUT_SENTINEL"}),
                    script("uncertain", {"other": "dynamic + 1"}),
                    script("orphan")],
                   [("process_start1", "clean"), ("clean", "format"), ("format", "uncertain")])
        result = self.check("--draft", self.plan)
        self.assertEqual(result["review_status"], "draft")
        self.assertEqual(result["capabilities"], 2)
        text = self.plan.read_text(encoding="utf-8")
        for value in ("FAKE_INPUT_SENTINEL", "dynamic + 1", "orphan", "RuntimeError"):
            self.assertNotIn(value, text)
        plan = json.loads(text)
        self.assertEqual(plan["review_sources"][0]["node"], "call")
        self.assertEqual(plan["coverage"], "reachable_code")
        self.assertEqual(plan["validation_mode"], "unspecified")
        self.assertEqual([cap["basis"] for cap in plan["capabilities"]],
                         ["linear_dependency", "manual_review"])
        self.assertEqual([s["node"] for s in plan["capabilities"][0]["sources"]],
                         ["clean", "format"])
        self.check("--draft", self.plan, code=2)
        self.assertEqual(self.plan.read_text(encoding="utf-8"), text)
        for cap in plan["capabilities"]:
            self.assertIsNone(cap["effect"])
            self.assertIsNone(cap["placement"])
            cap.update(inputs=["text"], outputs=["label"], reason="sample",
                       tests=["empty input"], placement="core", effect="none")
        write(self.plan, plan)
        self.assertEqual(self.check("--plan", self.plan, code=2)["errors"], ["draft requires review"])
        plan["review_status"] = "reviewed"
        write(self.plan, plan)
        self.assertEqual(self.check("--plan", self.plan)["validation"]["production"], "not_run")
        plan["capabilities"].pop()
        write(self.plan, plan)
        self.assertIn("unassigned reachable scripts: 1", self.check("--plan", self.plan, code=2)["errors"])
        plan["coverage"] = "selected"
        write(self.plan, plan)
        bounds = self.check("--plan", self.plan, "--dependencies")["boundaries"]
        self.assertEqual(bounds["unassigned"], [{"flow": "sub.json", "node": "uncertain"}])

    def test_draft_refuses_unsafe_destinations_and_bad_evidence(self):
        public = self.root / "plan.json"
        self.check("--draft", public, code=2)
        self.assertFalse(public.exists())
        self.manifest["missing_flows"] = ["unknown.json"]
        write(self.path, self.manifest)
        self.check("--draft", self.plan, code=2)
        self.assertFalse(self.plan.exists())
        self.manifest["missing_flows"] = []
        write(self.path, self.manifest)
        (self.path.parent / self.manifest["nodes"][0]["file"]).write_text("changed", encoding="utf-8")
        self.check("--draft", self.plan, code=2)
        self.assertFalse(self.plan.exists())

    def impact_fixture(self):
        nodes = [script("rule", writes={"out": "value"}),
                 script("show", reads={"v": "value"})]
        edges = [("process_start2", "rule"), ("rule", "show")]
        result = self.graph(nodes, edges)
        before = self.root.parent / "before"
        shutil.copytree(self.path.parent, before)
        caps = [{"id": key, "inputs": ["text"], "outputs": ["label"], "tests": ["empty"],
                 "placement": "core", "effect": "none", "parity": "unmeasured",
                 "reason": "sample", "sources": [{"flow": "sub.json", "node": key}]}
                for key in ("rule", "show")]
        write(self.plan, {"manifest_sha256": result["manifest_sha256"],
                          "entry": result["entry"], "capabilities": caps})
        return nodes, edges

    def impact(self, *args, code=0):
        res = self.execute(self.pkg / "scripts/impact.py", self.root.parent / "before/manifest.json",
                           self.path, "--plan", self.plan, *args, code=code)
        self.assertNotIn("FAKE_INPUT_SENTINEL", res)
        return json.loads(res)

    def test_impact_distinguishes_reordering_and_rule_changes(self):
        nodes, edges = self.impact_fixture()
        self.graph(nodes[::-1], edges)
        result = self.impact()
        self.assertTrue(result["snapshot_changed"])
        self.assertFalse(result["review_required"])
        self.assertEqual(self.impact("--external-change")["downstream"], [1, 2])
        nodes[0]["properties"][1]["params"][0]["value"] = "result = 'FAKE_INPUT_SENTINEL'"
        self.graph(nodes, edges)
        result = self.impact()
        self.assertEqual(result["direct"], [1])
        self.assertEqual(result["downstream"], [2])
        self.assertEqual(result["production"], "not_run")
        nodes[0] = script("rule", writes={"out": "value"})
        nodes[1]["properties"][1]["params"][0]["value"] = "result = 'updated'"
        self.graph(nodes, edges)
        result = self.impact()
        self.assertEqual(result["direct"], [2])
        self.assertEqual(result["downstream"], [])

    def test_impact_checks_links_defaults_and_missing_files(self):
        nodes, edges = self.impact_fixture()
        self.graph(nodes, edges[:1])
        self.assertEqual(self.impact()["direct"], [1, 2])
        updated = flow(nodes, edges)
        updated["global_vars"] = {"example": "FAKE_INPUT_SENTINEL"}
        write(self.root / "sub.json", updated)
        self.execute(self.root.parent / "analyzer/extract_nodes.py", "extract", self.root, "--force")
        self.assertEqual(self.impact()["changes"][0]["fields"], ["defaults"])
        self.plan.write_text("{}", encoding="utf-8")
        self.assertTrue(self.impact(code=2)["review_required"])

    def test_impact_handles_legacy_snapshots_and_corrupt_artifacts(self):
        self.impact_fixture()
        current = json.loads(self.path.read_text(encoding="utf-8"))
        del current["nodes"][0]["properties_sha256"]
        write(self.path, current)
        self.assertIn("legacy_snapshot", self.impact()["full_review_reasons"])
        (self.path.parent / current["nodes"][0]["file"]).unlink()
        self.assertFalse(self.impact(code=2)["ok"])

    def test_alternative_and_optional_writers(self):
        nodes = [script("left", writes={"a": "shared", "b": "optional"}),
                 script("right", writes={"a": "shared"}),
                 script("read", {"one": "shared", "two": "optional", "three": "initial"})]
        result = self.graph(nodes, [("process_start1", "left"), ("process_start1", "right"),
                                    ("left", "read"), ("right", "read")])["dependencies"]
        shared, optional, initial = result["inputs"]
        self.assertEqual(shared["status"], "multiple_writers")
        self.assertEqual([w["node"] for w in shared["writers"]], ["left", "right"])
        self.assertEqual(optional["status"], "conditional")
        self.assertEqual(optional["writers"][0]["output_slot"], 2)
        self.assertTrue(optional["entry_possible"])
        self.assertEqual(initial["status"], "from_entry")
        self.assertFalse(result["candidates"])

    def test_loop_dynamic_expression_and_opaque_node(self):
        result = self.graph([
            script("a", {"counter": "i"}, {"next": "i"}),
            node("middle", "log_task", "message", "FAKE_INPUT_SENTINEL"),
            script("z", {"counter": "i", "other": "FAKE_INPUT_SENTINEL + 1"})],
            [("process_start1", "a"), ("a", "a"), ("a", "middle"), ("middle", "z")])
        loop, hidden, expr = result["dependencies"]["inputs"]
        self.assertEqual(loop["status"], "conditional")
        self.assertEqual(loop["writers"][0]["node"], "a")
        for item in (hidden, expr):
            self.assertEqual(item["status"], "unknown")
            self.assertEqual(item["writers"], [])

    def test_scope_and_unverified_source(self):
        write(self.root / "main.json", flow([
            script("same", writes={"out": "shared"}),
            node("call", "sub_process", "process_path", "sub.json")],
            [("process_start1", "same"), ("same", "call")]))
        result = self.graph([
            script("same", {"in": "shared"}, {"out": "local"}),
            script("tail", {"in": "local"})],
            [("process_start2", "same"), ("same", "tail")])
        self.assertEqual(result["dependencies"]["inputs"][0]["status"], "from_entry")
        data = json.loads(self.path.read_text(encoding="utf-8"))
        source = next(n for n in data["nodes"]
                      if n["flow_file"] == "sub.json" and n["node_id"] == "same")
        (self.path.parent / source["file"]).write_text("changed", encoding="utf-8")
        deps = self.check("--dependencies", code=2)["dependencies"]
        self.assertEqual(deps["inputs"][0]["status"], "unknown")
        self.assertEqual(deps["inputs"][0]["writers"], [])
        self.assertIn({"flow": "sub.json", "node": "same"}, deps["review"])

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

    def test_authentication_does_not_override_validation_targets(self):
        doc = (self.pkg / "references/contract.md").read_text(encoding="utf-8")
        plan = json.loads(doc.split("```json")[1].split("```")[0])
        plan["manifest_sha256"] = self.check()["manifest_sha256"]
        cap = dict(plan["capabilities"][0], id="second", placement="connector",
                   effect="remote_read")
        plan["capabilities"].append(cap)
        plan["validation_mode"] = "production"
        plan["capabilities"][0]["validation_mode"] = "offline"
        for label in ("sso", "login", "token", "session", "other", "none", "unknown"):
            with self.subTest(label=label):
                cap["authentication"] = label
                write(self.plan, plan)
                result = self.check("--plan", self.plan)["validation"]
                self.assertEqual(result["scope"], "plan")
                self.assertEqual(result["mode"], "production")
                self.assertEqual(result["capability_modes"], ["offline", "production"])
                self.assertEqual(result["production"], "not_run")
                self.assertEqual(result["business_tests_run"], 0)
        cap["validation_mode"] = "staging"
        write(self.plan, plan)
        result = self.check("--plan", self.plan)["validation"]
        self.assertEqual(result["capability_modes"], ["offline", "staging"])
        cap["authentication"] = "FAKE_INPUT_SENTINEL"
        write(self.plan, plan)
        self.assertFalse(self.check("--plan", self.plan, code=2)["ok"])
        cap["authentication"] = "login"
        for scope in (cap, plan):
            scope["validation_mode"] = "invalid"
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
