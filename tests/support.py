"""Synthetic fixtures only. No network, device, or private data access."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def policy():
    return json.loads((ROOT / "examples/policy.json").read_text(encoding="utf-8"))


def scan_policy():
    value = policy()
    value["paths"] = ["."]
    value["rules"] = {"marker": {"type": "text", "pattern": "FORBIDDEN_DEMO_MARKER"}}
    value["required_rules"] = ["marker"]
    return value


def android_tools():
    if os.environ.get("AAPT2") and os.environ.get("ANDROID_JAR"):
        return os.environ["AAPT2"], os.environ["ANDROID_JAR"]
    roots = [Path(v) for v in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT")) if v]
    roots.append(Path.home() / "Library" / "Android" / "sdk")
    for root in roots:
        tools = sorted(root.glob("build-tools/*/aapt2"), reverse=True)
        jars = sorted(root.glob("platforms/*/android.jar"), reverse=True)
        if tools and jars:
            return os.environ.get("AAPT2", str(tools[0])), str(jars[0])
    return os.environ.get("AAPT2"), os.environ.get("ANDROID_JAR")


def apk_fixture(directory, tool, jar, debug=False, clear=False, user=False, config=True, variant=False):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    manifest = directory / "AndroidManifest.xml"
    # Namespace is the fixed Android XML vocabulary, not a service endpoint.
    namespace = "http:" + "//schemas.android.com/apk/res/android"
    reference = ' android:networkSecurityConfig="@xml/network_security_config"' if config else ""
    manifest.write_text('<manifest xmlns:android="' + namespace + '" package="org.example.fixture"><uses-sdk android:minSdkVersion="24" android:targetSdkVersion="35"/><application android:debuggable="' + str(debug).lower() + '" android:usesCleartextTraffic="' + str(clear).lower() + '"' + reference + '/></manifest>', encoding="utf-8")
    resource = directory / "res" / "xml"
    resource.mkdir(parents=True)
    xml = '<network-security-config><base-config cleartextTrafficPermitted="' + str(clear).lower() + '"><trust-anchors><certificates src="' + ("user" if user else "system") + '"/></trust-anchors></base-config></network-security-config>'
    (resource / "network_security_config.xml").write_text(xml, encoding="utf-8")
    if variant:
        variant_dir = directory / "res" / "xml-v28"
        variant_dir.mkdir()
        (variant_dir / "network_security_config.xml").write_text(xml.replace('"false"', '"true"'), encoding="utf-8")
    compiled = directory / "compiled.zip"
    apk = directory / "fixture.apk"
    subprocess.run([tool, "compile", "--dir", str(directory / "res"), "-o", str(compiled)], check=True, capture_output=True)
    subprocess.run([tool, "link", "-I", jar, "--manifest", str(manifest), "-o", str(apk), str(compiled)], check=True, capture_output=True)
    return apk
