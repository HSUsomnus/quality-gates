from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from quality_gates.scan import run
from support import scan_policy


class ScanTests(unittest.TestCase):
    def test_empty_scope_and_permission_failure(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(run(root, scan_policy()).status, "NOT_RUN")
            (root / "text").write_text("safe")
            with patch("quality_gates.files.read", side_effect=PermissionError):
                self.assertEqual(run(root, scan_policy()).status, "ENV_ERROR")

    def test_links_fifo_and_disappeared_never_pass(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            item = root / "item"
            for target in ("missing", str(root)):
                item.symlink_to(target)
                self.assertNotEqual(run(root, scan_policy()).code, 0)
                item.unlink()
            os.mkfifo(item)
            self.assertNotEqual(run(root, scan_policy()).code, 0)
            item.unlink()
            item.write_text("safe")
            with patch("quality_gates.files.read", side_effect=FileNotFoundError):
                self.assertNotEqual(run(root, scan_policy()).code, 0)

    def test_clean_violation_binary_and_utf8(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = scan_policy()
            file = root / "data"
            file.write_text("clean", encoding="utf-8")
            self.assertEqual(run(root, p).status, "PASS")
            file.write_text("FORBIDDEN_DEMO_MARKER", encoding="utf-8")
            self.assertEqual(run(root, p).status, "FAIL")
            file.write_bytes(b"\x00binary")
            result = run(root, p)
            self.assertEqual(result.status, "NOT_RUN")
            self.assertEqual(result.evidence["skipped_binary"], 1)
            file.write_bytes(b"\xff")
            self.assertEqual(run(root, p).status, "ENV_ERROR")
            p["paths"] = ["missing"]
            self.assertEqual(run(root, p).status, "ENV_ERROR")

    def test_filename_required_and_sensitive_rules(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = scan_policy()
            p["rules"] = {"name": {"type": "forbidden_filename", "pattern": "private"}, "notice": {"type": "required_text", "pattern": "NOTICE", "path": "notice"}}
            (root / "notice").write_text("NOTICE")
            self.assertEqual(run(root, p).status, "PASS")
            (root / "private").write_text("clean")
            self.assertEqual(run(root, p).status, "FAIL")
            (root / "private").unlink()
            (root / "notice").write_bytes(b"NOTICE\0")
            self.assertEqual(run(root, p).status, "FAIL")
            (root / "notice").unlink()
            self.assertEqual(run(root, p).status, "ENV_ERROR")
            for kind in ("local_path", "sensitive"):
                p = scan_policy()
                p["rules"]["marker"]["type"] = kind
                (root / "text").write_text("FORBIDDEN_DEMO_MARKER")
                self.assertEqual(run(root, p).status, "FAIL")

    def test_diff_deletion_only_and_changes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def git(*args):
                return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
            git("init", "-q")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            (root / "a").write_text("clean")
            git("add", ".")
            git("commit", "-qm", "fixture")
            (root / "a").unlink()
            self.assertEqual(run(root, scan_policy(), "HEAD").status, "NOT_RUN")
            (root / "a").write_text("FORBIDDEN_DEMO_MARKER")
            self.assertEqual(run(root, scan_policy(), "HEAD").status, "FAIL")
            self.assertEqual(run(root, scan_policy(), "missing-ref").status, "ENV_ERROR")
