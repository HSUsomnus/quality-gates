"""Strict versioned policy schema. Unknown keys are errors."""
import json
from pathlib import PurePosixPath, PureWindowsPath
import re


class PolicyError(ValueError):
    pass


def keys(value, required, optional=()):
    if not isinstance(value, dict) or set(value) - set(required) - set(optional) or set(required) - set(value):
        raise PolicyError("missing or unknown policy fields")


def strings(value, name, nonempty=True):
    if not isinstance(value, list) or (nonempty and not value) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise PolicyError("invalid " + name)
    if len(set(value)) != len(value):
        raise PolicyError("duplicate " + name)
    return value


def relative(value):
    if not isinstance(value, str) or not value.strip() or "\\" in value or "\x00" in value:
        raise PolicyError("invalid relative path")
    path = PurePosixPath(value)
    if path.is_absolute() or PureWindowsPath(value).drive or ".." in path.parts:
        raise PolicyError("path must stay inside project root")
    return value


def validate(policy):
    keys(policy, ("version", "required_gates", "paths", "required_rules", "rules"), ("android",))
    if type(policy["version"]) is not int or policy["version"] != 1:
        raise PolicyError("unsupported policy version")
    gates = strings(policy["required_gates"], "required_gates")
    if set(gates) - {"scan", "android", "emulator", "ios"}:
        raise PolicyError("unknown gate")
    for path in strings(policy["paths"], "paths"):
        relative(path)
    required = strings(policy["required_rules"], "required_rules")
    rules = policy["rules"]
    if not isinstance(rules, dict) or not rules or set(required) != set(rules):
        raise PolicyError("required_rules must name every configured rule")
    for name, rule in rules.items():
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*", name):
            raise PolicyError("invalid rule name")
        keys(rule, ("type", "pattern"), ("path",))
        if rule["type"] not in {"text", "sensitive", "forbidden_filename", "local_path", "required_text"}:
            raise PolicyError("unknown rule type")
        if not isinstance(rule["pattern"], str) or not rule["pattern"]:
            raise PolicyError("empty pattern")
        try:
            re.compile(rule["pattern"])
        except re.error as exc:
            raise PolicyError("invalid regex") from exc
        if rule["type"] == "required_text":
            relative(rule.get("path"))
        elif "path" in rule:
            raise PolicyError("path only valid for required_text")
    if "android" in gates and "android" not in policy:
        raise PolicyError("android policy required")
    if "android" in policy:
        android = policy["android"]
        keys(android, ("profiles", "max_member_bytes", "max_total_bytes", "forbidden_patterns"))
        for limit in ("max_member_bytes", "max_total_bytes"):
            if type(android[limit]) is not int or not 0 < android[limit] <= 512 * 1024 * 1024:
                raise PolicyError("invalid ZIP limit")
        patterns = strings(android["forbidden_patterns"], "forbidden_patterns", False)
        for pattern in patterns:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise PolicyError("invalid APK regex") from exc
        keys(android["profiles"], ("production", "test"))
        for profile in android["profiles"].values():
            keys(profile, ("allow_debuggable", "allow_cleartext", "allow_user_ca", "require_network_config"))
            if any(type(v) is not bool for v in profile.values()):
                raise PolicyError("profile values must be boolean")
    return policy


def load(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise PolicyError("duplicate JSON field")
            result[key] = value
        return result
    try:
        with open(path, encoding="utf-8") as stream:
            return validate(json.load(stream, object_pairs_hook=unique))
    except (OSError, UnicodeError, ValueError, TypeError, RecursionError) as exc:
        raise PolicyError("cannot load valid policy: " + str(exc)) from exc
