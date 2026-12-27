"""Explicit serial, emulator-only, check-before-install adb interface."""
import hashlib
import os
from pathlib import Path
import re
import subprocess

from .result import Result


def run(serial, apk=None, install=False, adb=None):
    evidence = {"check_only": not install}
    if not serial or not re.fullmatch(r"[A-Za-z0-9_.:-]+", serial) or serial.startswith("-"):
        return Result("emulator", "FAIL", ["explicit valid serial required"], evidence)
    tool = adb or os.environ.get("ADB")
    if not tool:
        return Result("emulator", "ENV_ERROR", ["set --adb or ADB"], evidence)
    def command(args):
        proc = subprocess.run([tool, "-s", serial, *args], capture_output=True, text=True, timeout=120)
        if proc.returncode:
            raise ValueError("adb command failed")
        return proc.stdout.strip()
    try:
        if command(["get-state"]) != "device":
            return Result("emulator", "FAIL", ["device is not online"], evidence)
        if command(["shell", "getprop", "ro.kernel.qemu"]) != "1":
            return Result("emulator", "FAIL", ["target is not a verified emulator"], evidence)
        evidence["emulator_verified"] = True
        if install:
            if not apk:
                raise ValueError("APK required for install")
            path = Path(apk).absolute()
            if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".apk":
                raise ValueError("regular .apk file required")
            evidence["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            # Recheck identity immediately before the sole permitted mutation.
            if command(["get-state"]) != "device" or command(["shell", "getprop", "ro.kernel.qemu"]) != "1":
                raise ValueError("emulator identity changed")
            output = command(["install", "-r", str(path)])
            if "Success" not in output.splitlines():
                raise ValueError("adb did not confirm installation")
            evidence["installed"] = True
        return Result("emulator", "PASS", evidence=evidence)
    except (OSError, subprocess.SubprocessError) as exc:
        return Result("emulator", "ENV_ERROR", ["adb unavailable: " + type(exc).__name__], evidence)
    except ValueError as exc:
        return Result("emulator", "FAIL", [str(exc)], evidence)
