"""Policy-driven text and filename scanning; diagnostics never echo matched data."""
from pathlib import PurePosixPath
import re
import subprocess

from . import files
from .result import Result


def run(root, policy, diff_base=None):
    evidence = {"scanned_text": 0, "skipped_binary": 0, "deleted": 0, "rules": sorted(policy["rules"])}
    messages = []
    try:
        root = files.root_path(root)
        # Validate the complete declared scope even when a diff is requested.
        scope = files.collect(root, policy["paths"])
        names = scope
        if diff_base is not None:
            changed, deleted = files.changed(root, diff_base)
            def in_scope(name):
                return any(p == "." or name == p or name.startswith(p.rstrip("/") + "/") for p in policy["paths"])
            if any(not in_scope(n) for n in changed + deleted):
                return Result("scan", "FAIL", ["diff contains files outside policy scope"], evidence)
            names = sorted(set(changed))
            evidence["deleted"] = len(deleted)
            evidence["diff_base"] = diff_base
            if not names:
                return Result("scan", "NOT_RUN", ["diff contains no readable file evidence; run full scan"], evidence)
        required_paths = {r["path"] for r in policy["rules"].values() if r["type"] == "required_text"}
        names = sorted(set(names) | required_paths)
        for name in names:
            data = files.read(root, name)
            for rule_id, rule in policy["rules"].items():
                if rule["type"] == "forbidden_filename" and re.search(rule["pattern"], PurePosixPath(name).name):
                    messages.append(rule_id + ": forbidden filename")
            if b"\0" in data:
                evidence["skipped_binary"] += 1
                if name in required_paths:
                    messages.append("required text is binary")
                continue
            text = data.decode("utf-8", errors="strict")
            evidence["scanned_text"] += 1
            for rule_id, rule in policy["rules"].items():
                if rule["type"] == "forbidden_filename":
                    continue
                if rule["type"] == "required_text":
                    if name == rule["path"] and not re.search(rule["pattern"], text):
                        messages.append(rule_id + ": required text missing")
                elif re.search(rule["pattern"], text):
                    messages.append(rule_id + ": prohibited content")
        if messages:
            return Result("scan", "FAIL", messages, evidence)
        if not evidence["scanned_text"]:
            return Result("scan", "NOT_RUN", ["no text files scanned"], evidence)
        return Result("scan", "PASS", evidence=evidence)
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError) as exc:
        return Result("scan", "ENV_ERROR", ["file scan unavailable: " + type(exc).__name__], evidence)
