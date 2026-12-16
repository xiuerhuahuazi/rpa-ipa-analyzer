"""Verify only our synthetic example, never a user-supplied command."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

DELIVERY = Path(__file__).resolve().parents[1] / "delivery"


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name) / "offline 复核"
        self.source = self.work / "source"
        self.output = self.work / "out"
        shutil.copytree(DELIVERY / "example", self.source)

    def execute(self, *args, code=0):
        res = subprocess.run([sys.executable, "-B", "-X", "utf8", *map(str, args)],
                             cwd=self.work, capture_output=True, encoding="utf-8", timeout=25)
        self.assertEqual(res.returncode, code, res.stdout + res.stderr)
        self.assertNotIn("PRIVATE_FIXTURE_SENTINEL", res.stdout + res.stderr)
        return json.loads(res.stdout)

    def build(self, *args, code=0):
        return self.execute(DELIVERY / "build.py", self.source, self.output, *args, code=code)

    def packages(self):
        self.build()
        for host in ("codex", "mobilework"):
            with zipfile.ZipFile(self.output / (host + ".zip")) as z:
                z.extractall(self.work / host)
            yield host, self.work / host / "offline-record-review"

    def test_public_commands_in_two_isolated_packages(self):
        (self.source / "scripts/local.private.json").write_text("PRIVATE_FIXTURE_SENTINEL")
        scripts = []
        for host, root in self.packages():
            cli = root / "scripts/cli.py"
            scripts.append(cli.read_bytes())
            self.assertFalse((root / "scripts/local.private.json").exists())
            self.assertEqual((root / "agents/openai.yaml").exists(), host == "codex")
            instructions = (root / "SKILL.md").read_text(encoding="utf-8")
            self.assertEqual("clawdbot" in instructions, host == "mobilework")
            for action, name, expected in (
                ("reconcile", "compare", {"matched": ["R1"], "different": ["R2"], "review": ["R3"]}),
                ("summary", "progress", {"groups": {"A": {"total": 2, "done": 1},
                                                    "B": {"total": 1, "done": 1}}}),
                ("reminders", "due", {"candidates": ["E1"], "reconcile": ["E2"],
                                      "record_only": ["E4"], "skip": ["E3", "E5", "E6"]}),
            ):
                self.assertIn("scripts/cli.py %s assets/%s.json" % (action, name), instructions)
                fixture = root / "assets" / (name + ".json")
                before = fixture.read_bytes()
                response = self.execute(cli, action, fixture)
                self.assertEqual(response["result"], expected)
                self.assertEqual(before, fixture.read_bytes())
                self.assertEqual(response, self.execute(cli, action, fixture))
        self.assertEqual(scripts[0], scripts[1])

    def test_reject_bad_rows_and_missing_inputs(self):
        for _, root in self.packages():
            cli, path = root / "scripts/cli.py", self.work / "bad.json"
            self.execute(cli, "summary", root / "missing.json", code=2)
            for action, data in [
                ("reconcile", {"rows": [{"id": "a", "actual": 1}, {"id": "a", "actual": True}]}),
                ("summary", {"expected_count": 1, "rows": []}),
                ("summary", {"expected_count": 1, "rows": [{"id": "a", "group": "g", "done": 1}]}),
                ("reminders", {"as_of": "2030-02-30", "rows": []}),
                ("reminders", {"as_of": "2030-01-01", "rows": [{"id": "a", "state": "unexpected"}]}),
            ]:
                path.write_text(json.dumps(data), encoding="utf-8")
                self.assertFalse(self.execute(cli, action, path, code=2)["ok"])

    def test_verification_detects_tampering_without_overwrite(self):
        result = self.build()
        self.assertEqual(result["archives"], self.build("--verify")["archives"])
        self.build(code=2)
        archive = self.output / "codex.zip"
        with archive.open("ab") as handle:
            handle.write(b"unexpected")
        self.build("--verify", code=2)
        self.assertTrue(archive.read_bytes().endswith(b"unexpected"))

    def test_plan_binding_without_copying_private_data(self):
        spec_path = self.source / "skill.json"
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        spec["capability_ids"] = ["PRIVATE_FIXTURE_SENTINEL"]
        spec_path.write_text(json.dumps(spec), encoding="utf-8")
        self.build(code=2)
        manifest = self.work / "manifest.json"
        plan = self.work / "plan.private.json"
        (self.work / "example.py").write_bytes(b"raise RuntimeError")
        manifest.write_text(json.dumps({
            "nodes": [{"flow_file": "main.json", "node_id": "x", "file": "example.py",
                       "artifact_kind": "code", "artifact_sha256": sha256(b"raise RuntimeError").hexdigest()}],
            "edges": [{"flow_file": "main.json", "sourceNode": "process_start1", "targetNode": "x"}],
        }), encoding="utf-8")
        cap = {"id": spec["capability_ids"][0], "placement": "core", "effect": "none",
               "sources": [{"flow": "main.json", "node": "x"}], "authentication": "unknown",
               "inputs": ["rows"], "outputs": ["report"], "tests": ["empty"],
               "parity": "unmeasured", "reason": "synthetic"}
        data = {"entry": "main.json", "review_status": "draft", "capabilities": [cap],
                "manifest_sha256": sha256(manifest.read_bytes()).hexdigest()}
        args = ["--plan", plan, "--manifest", manifest]
        for status, auth in [("draft", "none"), ("reviewed", "unknown"), ("reviewed", "sso")]:
            data["review_status"] = status
            cap["authentication"] = auth
            plan.write_text(json.dumps(data), encoding="utf-8")
            self.build(*args, code=2)
            self.assertFalse(self.output.exists())
        cap["authentication"] = "none"
        plan.write_text(json.dumps(data), encoding="utf-8")
        self.build(*args)
        for artifact in self.output.iterdir():
            self.assertNotIn(b"PRIVATE_FIXTURE_SENTINEL", artifact.read_bytes())


if __name__ == "__main__":
    unittest.main()
