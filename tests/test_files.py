import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from quality_gates import files


class FileTests(unittest.TestCase):
    def test_regular_and_disappeared(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "ok").write_bytes(b"hello")
            self.assertEqual(files.collect(root, ["."]), ["ok"])
            self.assertEqual(files.read(root, "ok"), b"hello")
            (root / "ok").unlink()
            with self.assertRaises(OSError):
                files.read(root, "ok")

    def test_unsafe_types_and_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for kind in ("broken", "directory", "fifo", "permission"):
                path = root / kind
                if kind == "broken":
                    path.symlink_to("absent")
                elif kind == "directory":
                    path.symlink_to(root, target_is_directory=True)
                elif kind == "fifo":
                    os.mkfifo(path)
                else:
                    path.write_text("x")
                    path.chmod(0)
                with self.subTest(kind=kind), self.assertRaises((OSError, ValueError)):
                    files.read(root, kind)
                if kind != "permission":
                    with self.assertRaises((OSError, ValueError)):
                        files.collect(root, [kind])
                path.unlink()

    def test_disappears_after_open_and_size(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "data"
            path.write_bytes(b"hello")
            with self.assertRaises(files.FileError):
                files.read(root, "data", 1)
            original = files.checked
            calls = []
            def checked(*args):
                calls.append(1)
                if len(calls) == 2:
                    path.unlink()
                return original(*args)
            with patch.object(files, "checked", checked), self.assertRaises(OSError):
                files.read(root, "data")
