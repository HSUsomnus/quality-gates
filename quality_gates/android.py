"""Inspect actual APK ZIP contents and compiled XML using official aapt2."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

from .result import Result


class DecodeError(ValueError):
    pass


def tool_run(tool, args):
    proc = subprocess.run([tool, *args], capture_output=True, timeout=30)
    if proc.returncode or len(proc.stdout) > 8 * 1024 * 1024:
        raise DecodeError("aapt2 decoding failed")
    return proc.stdout.decode("utf-8", errors="strict")


def xmltree(text):
    """Parse aapt2's element/attribute tree, preserving parent relationships."""
    nodes, stack = [], []
    for line in text.splitlines():
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if stripped.startswith("E: "):
            name = stripped[3:].split()[0]
            while stack and stack[-1][0] >= indent:
                stack.pop()
            node = {"tag": name, "attrs": {}, "children": []}
            if stack:
                stack[-1][1]["children"].append(node)
            else:
                nodes.append(node)
            stack.append((indent, node))
        elif stripped.startswith("A: "):
            if not stack:
                raise DecodeError("attribute without element")
            match = re.match(r'A: ([^\s(=]+)(?:\([^)]*\))?\s*=\s*(.*)', stripped)
            if not match:
                raise DecodeError("unrecognized XML attribute")
            key, value = match.groups()
            namespace = "http:" + "//schemas.android.com/apk/res/android:"
            if key.startswith(namespace):
                key = "android:" + key[len(namespace):]
            if key in stack[-1][1]["attrs"]:
                raise DecodeError("duplicate XML attribute")
            stack[-1][1]["attrs"][key] = value
        elif stripped and not stripped.startswith(("N: ", "C: ")):
            raise DecodeError("unrecognized XML output")
    if len(nodes) != 1:
        raise DecodeError("expected exactly one XML root")
    return nodes[0]


def boolean(raw):
    if raw in {"true", "false"}:
        return raw == "true"
    match = re.fullmatch(r"\(type 0x12\)0x([0-9a-fA-F]+)", raw)
    if match and int(match[1], 16) in {0, 1, 0xffffffff}:
        return int(match[1], 16) != 0
    raise DecodeError("unresolved boolean value")


def quoted(raw):
    match = re.match(r'^"([^"\\]*)"(?: \(Raw: "[^"\\]*"\))?$', raw)
    if not match:
        raise DecodeError("unresolved string value")
    return match[1]


def walk(node):
    yield node
    for child in node["children"]:
        yield from walk(child)


def run(apk, policy, profile="production", aapt2=None):
    evidence = {"profile": profile, "members": 0, "decoded_xml": 0, "skipped_binary": 0}
    tool = aapt2 or os.environ.get("AAPT2")
    if not tool:
        return Result("android", "ENV_ERROR", ["set --aapt2 or AAPT2 to official aapt2"], evidence)
    if profile not in {"production", "test"} or "android" not in policy:
        return Result("android", "FAIL", ["unknown profile or missing Android policy"], evidence)
    config = policy["android"]
    limits = config["profiles"][profile]
    errors = []
    try:
        # Snapshot once: every subsequent decode checks the exact bytes hashed here.
        path = Path(apk)
        if path.is_symlink() or not path.is_file():
            raise DecodeError("APK must be a regular file")
        if path.stat().st_size > config["max_total_bytes"]:
            raise DecodeError("APK exceeds total size limit")
        with path.open("rb") as stream:
            data = stream.read(config["max_total_bytes"] + 1)
        if len(data) > config["max_total_bytes"]:
            raise DecodeError("APK exceeds total size limit")
        evidence["sha256"] = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory(prefix="quality-gates-") as directory:
            snapshot = Path(directory) / "input.apk"
            snapshot.write_bytes(data)
            with zipfile.ZipFile(snapshot) as archive:
                infos = archive.infolist()
                if len(infos) > 10000:
                    raise DecodeError("too many ZIP members")
                names = [i.filename for i in infos]
                if len(names) != len(set(names)) or "AndroidManifest.xml" not in names:
                    raise DecodeError("duplicate ZIP member or missing manifest")
                if sum(i.file_size for i in infos) > config["max_total_bytes"]:
                    raise DecodeError("expanded ZIP exceeds total size limit")
                for info in infos:
                    if info.file_size > config["max_member_bytes"] or info.flag_bits & 1:
                        raise DecodeError("oversized or encrypted ZIP member")
                    if (info.external_attr >> 16) & 0o170000 == 0o120000:
                        raise DecodeError("symbolic ZIP member forbidden")
                    if info.filename.startswith("/") or ".." in info.filename.split("/") or "\\" in info.filename:
                        raise DecodeError("unsafe ZIP member name")
                    content = archive.read(info)
                    evidence["members"] += 1
                    # APK byte matching also catches ASCII strings in binary members.
                    searchable = info.filename + "\n" + content.decode("utf-8", errors="replace")
                    for pattern in config["forbidden_patterns"]:
                        if re.search(pattern, searchable):
                            errors.append("prohibited APK content")
                    if b"\0" in content:
                        evidence["skipped_binary"] += 1
                manifest = xmltree(tool_run(tool, ["dump", "xmltree", str(snapshot), "--file", "AndroidManifest.xml"]))
                evidence["decoded_xml"] += 1
                if manifest["tag"] != "manifest":
                    raise DecodeError("invalid manifest root")
                apps = [n for n in manifest["children"] if n["tag"] == "application"]
                if len(apps) != 1:
                    raise DecodeError("expected one application")
                attrs = apps[0]["attrs"]
                if boolean(attrs.get("android:debuggable", "false")) and not limits["allow_debuggable"]:
                    errors.append("debuggable application forbidden")
                cleartext = attrs.get("android:usesCleartextTraffic")
                if cleartext is None and not limits["allow_cleartext"]:
                    errors.append("explicit usesCleartextTraffic=false required")
                elif cleartext is not None and boolean(cleartext) and not limits["allow_cleartext"]:
                    errors.append("cleartext application traffic forbidden")
                reference = attrs.get("android:networkSecurityConfig")
                if reference is None:
                    if limits["require_network_config"]:
                        errors.append("network security config required")
                else:
                    match = re.fullmatch(r"@0x([0-9a-fA-F]+)", reference)
                    if not match:
                        raise DecodeError("unresolved network config reference")
                    resource_id = int(match[1], 16)
                    resources = tool_run(tool, ["dump", "resources", str(snapshot)])
                    active = False
                    targets = []
                    for line in resources.splitlines():
                        resource = re.search(r"\bresource 0x([0-9a-fA-F]+)\b", line)
                        if resource:
                            active = int(resource[1], 16) == resource_id
                        elif active:
                            file_match = re.search(r'\(file\)\s+([^\s]+)', line)
                            if file_match:
                                targets.append(file_match[1])
                            elif line.strip().startswith("("):
                                raise DecodeError("network config variant is not a direct XML file")
                    if not targets:
                        raise DecodeError("network config resource cannot be resolved")
                    for target in sorted(set(targets)):
                        if target not in names:
                            raise DecodeError("network config member missing")
                        network = xmltree(tool_run(tool, ["dump", "xmltree", str(snapshot), "--file", target]))
                        evidence["decoded_xml"] += 1
                        if network["tag"] != "network-security-config":
                            raise DecodeError("invalid network config root")
                        allowed = {"network-security-config", "base-config", "domain-config", "domain", "trust-anchors", "certificates", "debug-overrides", "pin-set", "pin"}
                        for node in walk(network):
                            if node["tag"] not in allowed:
                                raise DecodeError("unknown network config element")
                            raw = node["attrs"].get("cleartextTrafficPermitted")
                            if raw is not None and boolean(raw) and not limits["allow_cleartext"]:
                                errors.append("network config permits cleartext")
                            if node["tag"] == "certificates":
                                source = node["attrs"].get("src")
                                if source is None:
                                    raise DecodeError("certificate source missing")
                                if quoted(source) == "user" and not limits["allow_user_ca"]:
                                    errors.append("user certificate trust forbidden")
                        bases = [n for n in network["children"] if n["tag"] == "base-config"]
                        if not limits["allow_cleartext"] and (len(bases) != 1 or boolean(bases[0]["attrs"].get("cleartextTrafficPermitted", "true"))):
                            errors.append("explicit base-config cleartextTrafficPermitted=false required")
        return Result("android", "FAIL" if errors else "PASS", sorted(set(errors)), evidence)
    except (OSError, subprocess.SubprocessError) as exc:
        return Result("android", "ENV_ERROR", ["aapt2 or APK unavailable: " + type(exc).__name__], evidence)
    except (ValueError, UnicodeError, zipfile.BadZipFile, RuntimeError) as exc:
        return Result("android", "FAIL", ["APK validation failed: " + str(exc)], evidence)
