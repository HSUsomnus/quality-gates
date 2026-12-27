import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from quality_gates.emulator import run


class EmulatorTests(unittest.TestCase):
    def fake_adb(self, root, state="device", qemu="1", success=True):
        path = root / "adb-fixture"
        log = root / "calls.jsonl"
        code = "#!" + sys.executable + "\nimport json,sys\nfrom pathlib import Path\nargs=sys.argv[1:]\n"
        code += "with open(" + repr(str(log)) + ",'a') as f: f.write(json.dumps(args)+'\\n')\n"
        code += "tail=args[2:]\n"
        code += "if tail==['get-state']: print(" + repr(state) + ")\n"
        code += "elif tail==['shell','getprop','ro.kernel.qemu']: print(" + repr(qemu) + ")\n"
        code += "elif tail[:2]==['install','-r']: print(" + repr("Success" if success else "Failure") + ")\n"
        code += "else: sys.exit(7)\n"
        path.write_text(code, encoding="utf-8")
        path.chmod(0o700)
        return str(path), log

    def test_check_and_install_only_allowlisted_commands(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            adb, log = self.fake_adb(root)
            apk = root / "fixture.apk"
            apk.write_bytes(b"synthetic")
            self.assertEqual(run("emulator-5554", adb=adb).status, "PASS")
            calls = [json.loads(s) for s in log.read_text().splitlines()]
            self.assertEqual(len(calls), 2)
            self.assertEqual(run("emulator-5554", apk, True, adb).status, "PASS")
            calls = [json.loads(s) for s in log.read_text().splitlines()]
            self.assertEqual(calls[-1], ["-s", "emulator-5554", "install", "-r", str(apk)])
            for args in calls:
                self.assertNotIn("uninstall", args)
                self.assertNotIn("clear", args)
                self.assertNotIn("-d", args)

    def test_physical_offline_missing_serial_and_tool(self):
        for serial in (None, "", "-bad", "a;bad"):
            self.assertEqual(run(serial, adb="unused").status, "FAIL")
        self.assertEqual(run("emulator-5554", adb="missing-tool").status, "ENV_ERROR")
        for state, qemu in [("offline", "1"), ("device", "0"), ("device", "")]:
            with tempfile.TemporaryDirectory() as d:
                adb, log = self.fake_adb(Path(d), state, qemu)
                self.assertEqual(run("fixture-serial", "unused.apk", True, adb).status, "FAIL")
                self.assertNotIn('"install"', log.read_text())

    def test_missing_apk_and_install_failure(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            adb, log = self.fake_adb(root, success=False)
            self.assertEqual(run("emulator-5554", None, True, adb).status, "FAIL")
            apk = root / "test.apk"
            apk.write_bytes(b"synthetic")
            self.assertEqual(run("emulator-5554", apk, True, adb).status, "FAIL")

    def test_identity_changes_before_install(self):
        from subprocess import CompletedProcess
        replies = ["device", "1", "device", "0"]
        calls = []
        def execute(args, **kwargs):
            calls.append(args)
            return CompletedProcess(args, 0, replies.pop(0), "")
        with tempfile.TemporaryDirectory() as d:
            apk = Path(d) / "test.apk"
            apk.write_bytes(b"synthetic")
            with patch("quality_gates.emulator.subprocess.run", execute):
                self.assertEqual(run("fixture", apk, True, "fake-adb").status, "FAIL")
            self.assertFalse(any("install" in args for args in calls))
