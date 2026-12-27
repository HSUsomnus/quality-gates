"""Version 1 command contract: exactly one JSON result on stdout."""
import argparse
import json
import subprocess

from . import android, emulator, scan
from .policy import load, PolicyError
from .result import Result, aggregate


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def parser():
    p = Parser(description="Fail-closed project quality gates")
    p.add_argument("--policy", default=".quality-gates.json")
    p.add_argument("--root", default=".")
    commands = p.add_subparsers(dest="command", required=True)
    for name in ("scan", "android", "emulator", "install", "ios", "all"):
        cmd = commands.add_parser(name)
        if name in {"scan", "all"}:
            cmd.add_argument("--diff-base")
        if name in {"android", "all"}:
            cmd.add_argument("--profile", choices=("production", "test"), default="production")
            cmd.add_argument("--aapt2")
        if name in {"android", "install", "all"}:
            cmd.add_argument("--apk")
        if name in {"emulator", "install", "all"}:
            cmd.add_argument("--serial")
            cmd.add_argument("--adb")
    return p


def main(argv=None):
    try:
        args = parser().parse_args(argv)
        policy = load(args.policy)
        def execute(name):
            if name == "scan":
                return scan.run(args.root, policy, args.diff_base)
            if name == "android":
                if not args.apk:
                    return Result("android", "NOT_RUN", ["--apk required"])
                return android.run(args.apk, policy, args.profile, args.aapt2)
            if name in {"emulator", "install"}:
                return emulator.run(args.serial, getattr(args, "apk", None), name == "install", args.adb)
            return Result("ios", "NOT_RUN", ["iOS gate unsupported in v0.1"])
        if args.command == "all":
            result = aggregate([execute(name) for name in policy["required_gates"]], policy["required_gates"])
        else:
            result = execute(args.command)
    except (PolicyError, ValueError) as exc:
        result = Result("cli", "FAIL", [str(exc)])
    except (OSError, subprocess.SubprocessError) as exc:
        result = Result("cli", "ENV_ERROR", [type(exc).__name__])
    print(json.dumps(result.to_dict(), ensure_ascii=False, sort_keys=True))
    return result.code
