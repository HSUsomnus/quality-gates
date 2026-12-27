"""Capture actual test output into a portable HTML report; no third-party modules."""
import html
import os
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    environment = dict(os.environ, QG_REQUIRE_AAPT2="1")
    commands = [
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"],
        [sys.executable, "-B", "gate.py", "--policy", "examples/policy.json", "all"],
        ["git", "diff", "--check"],
    ]
    records = []
    passed = True
    for command in commands:
        proc = subprocess.run(command, cwd=ROOT, env=environment, text=True, capture_output=True)
        label = " ".join(["python3" if v == sys.executable else v for v in command])
        records.append((label, proc.returncode, proc.stdout + proc.stderr))
        passed = passed and proc.returncode == 0
    marker = ROOT / "examples/fixture/reject.txt"
    if marker.exists():
        raise RuntimeError("refuse to overwrite existing fixture")
    try:
        marker.write_text("FORBIDDEN_DEMO_MARKER", encoding="utf-8")
        command = [sys.executable, "-B", "gate.py", "--policy", "examples/policy.json", "scan"]
        proc = subprocess.run(command, cwd=ROOT, env=environment, text=True, capture_output=True)
        records.append(("Synthetic violation (expected exit 1)", proc.returncode, proc.stdout + proc.stderr))
        passed = passed and proc.returncode == 1
    finally:
        marker.unlink()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    blocks = "".join("<h2>" + html.escape(label) + "</h2><p>Exit " + str(code) + "</p><pre>" + html.escape(output.replace(str(ROOT), "<checkout>")) + "</pre>" for label, code, output in records)
    page = '<!doctype html><meta charset="utf-8"><title>quality-gates test evidence</title><style>body{max-width:1120px;margin:32px auto;padding:24px;background:#101827;color:#e5edf7;font:16px system-ui}h1{color:#8ce6c1}h2{font-size:18px;margin-top:28px}pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:18px;background:#1b293c;border-radius:8px;font:13px/1.5 monospace}p{color:#b8cce2}</style><h1>quality-gates v0.1 | ' + ("VERIFIED" if passed else "FAILED") + '</h1><p>Code revision: ' + revision + '</p><p>Environment: Python ' + platform.python_version() + ' / ' + platform.system() + ' / ' + platform.machine() + '</p><p>Synthetic data only. Real aapt2 integration. Mock adb only.</p>' + blocks
    output = ROOT / "test-evidence"
    output.mkdir(exist_ok=True)
    (output / "index.html").write_text(page, encoding="utf-8")
    print("test-evidence/index.html")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
