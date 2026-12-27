import copy
import json
from pathlib import Path
import tempfile
import unittest

from quality_gates.policy import validate, load, PolicyError
from support import policy


class PolicyTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate(policy())["version"], 1)

    def test_invalid_schema(self):
        mutations = [
            lambda p: p.update(version=True),
            lambda p: p.update(extra=True),
            lambda p: p.update(required_gates=["unknown"]),
            lambda p: p.update(paths=[""]),
            lambda p: p.update(paths=["/" + "fixture"]),
            lambda p: p.update(paths=["../outside"]),
            lambda p: p.update(paths=["C:\\temp"]),
            lambda p: p.update(required_rules=[]),
            lambda p: p.update(required_rules=["missing"]),
            lambda p: p.update(paths=["   "]),
            lambda p: p["rules"]["notice"].pop("path"),
            lambda p: p["rules"]["secrets"].update(extra=True),
            lambda p: p["rules"]["notice"].update(path="../bad"),
            lambda p: p["rules"]["secrets"].update(type="unknown"),
            lambda p: p["rules"]["secrets"].update(pattern="["),
            lambda p: p["android"]["profiles"].update(staging={}),
            lambda p: p["android"]["profiles"]["test"].update(allow_debuggable=1),
            lambda p: p["android"].update(max_member_bytes=0),
            lambda p: p["android"].update(forbidden_patterns=["["]),
            lambda p: p["android"]["profiles"].pop("production"),
            lambda p: (p.pop("android"), p.update(required_gates=["android"])),
        ]
        for mutate in mutations:
            value = policy()
            mutate(value)
            with self.subTest(value=value), self.assertRaises(PolicyError):
                validate(value)

    def test_duplicate_and_unreadable_json(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "policy.json"
            for data in [b'{"version":1,"version":1}', b'\xff', b'null', b'[]']:
                path.write_bytes(data)
                with self.assertRaises(PolicyError):
                    load(path)
            with self.assertRaises(PolicyError):
                load(Path(d) / "missing")
