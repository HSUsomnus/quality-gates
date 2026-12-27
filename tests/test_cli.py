import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from quality_gates.cli import main
from support import ROOT, policy


class CliTests(unittest.TestCase):
    def invoke(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(list(args))
        result = json.loads(output.getvalue())
        self.assertEqual(code, result["exit_code"])
        return result

    def test_example_all_pass(self):
        result = self.invoke("--policy", str(ROOT / "examples/policy.json"), "--root", str(ROOT), "all")
        self.assertEqual(result["status"], "PASS")

    def test_unsupported_and_bad_arguments(self):
        p = str(ROOT / "examples/policy.json")
        for args in [("ios",), ("android",), ("android", "--profile", "typo"), ("uninstall",), ("install", "--serial", "-bad"), ("scan", "--unexpected")]:
            self.assertNotEqual(self.invoke("--policy", p, *args)["exit_code"], 0)
        self.assertNotEqual(self.invoke("--policy", "missing.json", "scan")["exit_code"], 0)

    def test_required_gate_missing_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = policy()
            p["required_gates"] = ["ios"]
            path = root / "policy.json"
            path.write_text(json.dumps(p))
            self.assertEqual(self.invoke("--policy", str(path), "all")["status"], "NOT_RUN")
