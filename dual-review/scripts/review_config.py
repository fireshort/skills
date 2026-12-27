"""Resolve the external review order once per review, without executing commands."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

DEFAULTS = Path(__file__).resolve().parents[1] / "config.default.json"
HOSTS = ("codex", "claude-code", "antigravity", "kiro")
PRODUCTS = {
    "codex-plugin": "codex", "codex-cli": "codex", "claude-code": "claude-code",
    "kiro-cli": "kiro", "agy": "antigravity",
}
EFFORTS = {
    "kiro-cli": ("low", "medium", "high", "xhigh", "max"),
    "claude-code": ("low", "medium", "high", "xhigh", "max"),
    "codex-cli": ("minimal", "low", "medium", "high", "xhigh"),
}


def unique_pairs(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def parse(text: str):
    return json.loads(text, object_pairs_hook=unique_pairs)


def validate_model(value: str) -> str:
    if (not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value)
            or value.lower() == "auto"):
        raise ValueError("expected an explicit model identifier")
    return value


def validate_route(host: str, route: list) -> list:
    if host not in HOSTS or not isinstance(route, list) or not 1 <= len(route) <= 2:
        raise ValueError("expected a known host and one or two candidates")
    seen = {host}
    for entry in route:
        if not isinstance(entry, dict) or entry.keys() - {"provider", "model", "effort"}:
            raise ValueError(f"{host}: invalid candidate fields")
        provider = entry.get("provider")
        if not isinstance(provider, str) or provider not in PRODUCTS:
            raise ValueError(f"{host}: unknown provider")
        product = PRODUCTS[provider]
        if product in seen or (provider == "codex-plugin" and host != "claude-code"):
            raise ValueError(f"{host}: forbidden or duplicate product {provider}")
        seen.add(product)
        if provider == "codex-plugin" and len(entry) != 1:
            raise ValueError("codex-plugin takes no options")
        if "model" in entry or provider in ("kiro-cli", "agy"):
            validate_model(entry.get("model"))
        if "effort" in entry or provider == "kiro-cli":
            if entry.get("effort") not in EFFORTS.get(provider, ()):
                raise ValueError(f"{provider}: invalid or missing effort")
    return route


def load_config(path: Path, *, personal=False) -> dict:
    try:
        path.lstat()
    except FileNotFoundError:
        if personal:
            return {}
        raise
    data = parse(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.keys() - set(HOSTS):
        raise ValueError(f"{path}: expected an object keyed by host")
    if not personal and set(data) != set(HOSTS):
        raise ValueError("incomplete bundled configuration")
    return {host: validate_route(host, route) for host, route in data.items()}


def resolve(host: str, only: str | None = None, override: str | None = None) -> list:
    if override is not None:
        return validate_route(host, parse(override))
    defaults = load_config(DEFAULTS)
    personal = load_config(Path.home() / ".config/dual-review/config.json", personal=True)
    route = personal.get(host, defaults[host])
    if only is None:
        return route
    # Keep a configured model when selecting that provider for this run only.
    for candidates in [route, defaults[host], *defaults.values()]:
        for entry in candidates:
            if entry["provider"] == only:
                return validate_route(host, [entry])
    return validate_route(host, [{"provider": only}])


def model_args(entry: dict) -> list[str]:
    """Build only model flags, never permissions or a command from user input."""
    args = []
    if "model" in entry:
        args += ["--model", validate_model(entry["model"])]
    if "effort" in entry:
        effort = entry["effort"]
        if effort not in EFFORTS.get(entry["provider"], ()):
            raise ValueError("unsupported effort")
        if entry["provider"] == "codex-cli":
            args += ["-c", f"model_reasoning_effort={json.dumps(effort)}"]
        else:
            args += ["--effort", effort]
    return args


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", choices=HOSTS, required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--only", choices=PRODUCTS)
    group.add_argument("--override-json", help="one-time replacement candidate array")
    args = parser.parse_args()
    try:
        route = resolve(args.host, args.only, args.override_json)
        print(json.dumps([dict(entry, model_args=model_args(entry)) for entry in route]))
        return 0
    except (ValueError, OSError, RecursionError) as exc:
        print(f"invalid review configuration: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
