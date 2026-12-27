import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from quality_gates import android
from support import policy, android_tools, apk_fixture


class AndroidTests(unittest.TestCase):
    def test_unsafe_zip_members(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "test.apk"
            for name in ("../escape", "\\escape", "duplicate", "symlink"):
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr("AndroidManifest.xml", b"fake")
                    if name == "duplicate":
                        import warnings
                        with warnings.catch_warnings():
                            warnings.simplefilter("ignore")
                            archive.writestr("AndroidManifest.xml", b"fake")
                    elif name == "symlink":
                        info = zipfile.ZipInfo("link")
                        info.external_attr = 0o120777 << 16
                        archive.writestr(info, b"target")
                    else:
                        archive.writestr(name, b"fake")
                self.assertEqual(android.run(path, policy(), aapt2="unused").status, "FAIL")

    def test_missing_tool_bad_zip_and_limits(self):
        p = policy()
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(android.run("missing.apk", p).status, "ENV_ERROR")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "test.apk"
            path.write_bytes(b"invalid")
            self.assertEqual(android.run(path, p, aapt2="missing-tool").status, "FAIL")
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("AndroidManifest.xml", b"x" * 2048)
            p["android"]["max_member_bytes"] = 1024
            self.assertEqual(android.run(path, p, aapt2="missing-tool").status, "FAIL")
            p["android"]["max_total_bytes"] = 1
            self.assertEqual(android.run(path, p, aapt2="missing-tool").status, "FAIL")

    def test_decoder_rejects_unknown_output(self):
        for data in ("", "surprise", "A: test=1", "E: first\nE: second"):
            with self.assertRaises(android.DecodeError):
                android.xmltree(data)
        with self.assertRaises(android.DecodeError):
            android.boolean("@0x1234")

    def test_real_aapt2_compiled_apks(self):
        tool, jar = android_tools()
        if not tool or not jar:
            if os.environ.get("QG_REQUIRE_AAPT2") == "1":
                self.fail("official aapt2 and platform android.jar required")
            self.skipTest("set SDK environment to run real aapt2 integration")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = policy()
            clean = apk_fixture(root / "clean", tool, jar)
            result = android.run(clean, p, aapt2=tool)
            self.assertEqual(result.status, "PASS", result.to_dict())
            self.assertEqual(result.evidence["decoded_xml"], 2)
            self.assertEqual(android.run(clean, p, aapt2="missing-tool").status, "ENV_ERROR")
            self.assertEqual(android.run(clean, p, profile="unknown", aapt2=tool).status, "FAIL")
            for case, options in [("debug", {"debug": True}), ("clear", {"clear": True}), ("user", {"user": True}), ("variant", {"variant": True}), ("missing_config", {"config": False})]:
                apk = apk_fixture(root / case, tool, jar, **options)
                result = android.run(apk, p, aapt2=tool)
                self.assertEqual(result.status, "FAIL", (case, result.to_dict()))
                if case != "missing_config":
                    self.assertEqual(android.run(apk, p, profile="test", aapt2=tool).status, "PASS")
            with zipfile.ZipFile(clean, "a") as archive:
                archive.writestr("assets/example.txt", "FORBIDDEN_DEMO_MARKER")
            self.assertEqual(android.run(clean, p, aapt2=tool).status, "FAIL")
            broken = root / "broken.apk"
            with zipfile.ZipFile(broken, "w") as archive:
                archive.writestr("AndroidManifest.xml", "plain XML is not compiled XML")
            self.assertEqual(android.run(broken, p, aapt2=tool).status, "FAIL")
