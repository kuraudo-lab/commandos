#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

import jsonschema
import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_COMMON = REPO_ROOT / "agents" / "config" / "common.yaml"
DEFAULT_OVERLAY = REPO_ROOT / "agents" / "config" / "local.yaml"
DEFAULT_SCHEMA = REPO_ROOT / "agents" / "config" / "schema.json"


class ConfigError(Exception):
    pass


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as handle:
            loaded = yaml.safe_load(handle) or {}
    except OSError as exc:
        raise ConfigError(f"{path}: {exc.strerror}") from exc
    if not isinstance(loaded, dict):
        raise ConfigError(f"{path}: expected a YAML mapping at document root")
    return loaded


def deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in overlay.items():
        if (
            key in merged
            and isinstance(merged[key], dict)
            and isinstance(value, dict)
        ):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def format_schema_error(error: jsonschema.ValidationError) -> str:
    path = ".".join(str(part) for part in error.absolute_path)
    location = path or "<root>"
    return f"{location}: {error.message}"


def validate_schema(config: dict[str, Any], schema_path: Path) -> list[str]:
    try:
        with schema_path.open("r", encoding="utf-8") as handle:
            schema = json.load(handle)
    except OSError as exc:
        raise ConfigError(f"{schema_path}: {exc.strerror}") from exc

    validator = jsonschema.Draft202012Validator(schema)
    return [
        format_schema_error(error)
        for error in sorted(validator.iter_errors(config), key=str)
    ]


def validate_references(config: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    states = set(config["response_states"]["states"])
    roles = set(config["agent_roles"].keys())
    write_command_ids = {
        command["id"] for command in config["command_allowlists"].get("write", [])
    }

    initial = config["response_states"]["initial"]
    if initial not in states:
        errors.append(f"response_states.initial references unknown state: {initial}")

    for terminal in config["response_states"]["terminal"]:
        if terminal not in states:
            errors.append(
                f"response_states.terminal references unknown state: {terminal}"
            )

    for transition in config["response_states"]["transitions"]:
        if transition["from"] not in states:
            errors.append(
                f"response_states.transitions references unknown from state: {transition['from']}"
            )
        if transition["to"] not in states:
            errors.append(
                f"response_states.transitions references unknown to state: {transition['to']}"
            )

    for action in config["approval_policy"]["protected_actions"]:
        if action not in write_command_ids:
            errors.append(
                f"approval_policy.protected_actions references unknown write command: {action}"
            )

    for action in config["approval_policy"]["preapproved_actions"]:
        if action not in write_command_ids:
            errors.append(
                f"approval_policy.preapproved_actions references unknown write command: {action}"
            )

    for incident in config["incident_types"]:
        recovery_action = incident["recovery_action"]
        if recovery_action not in write_command_ids:
            errors.append(
                f"incident_types[{incident['id']}].recovery_action references unknown write command: {recovery_action}"
            )
        for role_name, role_id in incident["default_roles"].items():
            if role_id not in roles:
                errors.append(
                    f"incident_types[{incident['id']}].default_roles.{role_name} references unknown role: {role_id}"
                )

    return errors


def validate_files(config: dict[str, Any], repo_root: Path) -> list[str]:
    errors: list[str] = []
    scripts = config["data_sources"]["incident_scripts"]

    for key in ("inject", "recover"):
        script_path = repo_root / scripts[key]
        if not script_path.is_file():
            errors.append(
                f"data_sources.incident_scripts.{key} does not exist: {scripts[key]}"
            )

    for incident in config["incident_types"]:
        for runbook in incident["runbooks"]:
            runbook_path = repo_root / runbook
            if not runbook_path.exists():
                errors.append(
                    f"incident_types[{incident['id']}].runbooks entry does not exist: {runbook}"
                )

    return errors


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate agent system config")
    parser.add_argument("--common", type=Path, default=DEFAULT_COMMON)
    parser.add_argument("--overlay", type=Path, default=DEFAULT_OVERLAY)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    parser.add_argument(
        "--skip-file-checks",
        action="store_true",
        help="skip checks that referenced scripts and runbooks exist",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        config = deep_merge(load_yaml(args.common), load_yaml(args.overlay))

        errors = []
        errors.extend(validate_schema(config, args.schema))
        if not errors:
            errors.extend(validate_references(config))
        if not errors and not args.skip_file_checks:
            errors.extend(validate_files(config, REPO_ROOT))
    except ConfigError as exc:
        errors = [str(exc)]

    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1

    print(f"ok: loaded {args.common} with overlay {args.overlay}")
    print(f"ok: validated against {args.schema}")
    print(f"ok: {len(config['incident_types'])} incident type(s) configured")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
