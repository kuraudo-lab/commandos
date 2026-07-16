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
    namespaces = set(config["environment"]["kubernetes"]["namespaces"].keys())
    models = set(config["models"]["providers"].keys())
    roles = set(config["agent_roles"].keys())
    write_command_ids = {
        command["id"] for command in config["execution_policy"]["write_commands"]
    }

    default_model = config["models"]["default"]
    if default_model not in models:
        errors.append(f"models.default references unknown model provider: {default_model}")

    for role_id, role in config["agent_roles"].items():
        if role["model"] not in models:
            errors.append(
                f"agent_roles.{role_id}.model references unknown model provider: {role['model']}"
            )

    for action in config["execution_policy"]["protected_write_commands"]:
        if action not in write_command_ids:
            errors.append(
                f"execution_policy.protected_write_commands references unknown write command: {action}"
            )

    for action in config["execution_policy"]["preapproved_write_commands"]:
        if action not in write_command_ids:
            errors.append(
                f"execution_policy.preapproved_write_commands references unknown write command: {action}"
            )

    for incident in config["incident_types"]:
        ownership_namespace = incident["ownership"]["namespace_ref"]
        if ownership_namespace not in namespaces:
            errors.append(
                f"incident_types[{incident['id']}].ownership.namespace_ref references unknown namespace: {ownership_namespace}"
            )
        for resource in incident["resources"]:
            namespace_ref = resource["namespace_ref"]
            if namespace_ref not in namespaces:
                errors.append(
                    f"incident_types[{incident['id']}].resources[{resource['kind']}/{resource['name']}].namespace_ref references unknown namespace: {namespace_ref}"
                )
        for role_name, role_id in incident["default_roles"].items():
            if role_id not in roles:
                errors.append(
                    f"incident_types[{incident['id']}].default_roles.{role_name} references unknown role: {role_id}"
                )

    return errors


def validate_files(config: dict[str, Any], repo_root: Path) -> list[str]:
    errors: list[str] = []
    commands = config["execution_policy"]["write_commands"]

    for command in commands:
        command_path = Path(command["command"])
        if command_path.is_absolute():
            continue
        if command_path.parts and command_path.parts[0] in {".", ".."}:
            continue
        if "/" not in command["command"]:
            continue
        script_path = repo_root / command_path
        if not script_path.is_file():
            errors.append(
                f"execution_policy.write_commands[{command['id']}].command does not exist: {command['command']}"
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
        help="skip checks that referenced repository-local commands exist",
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
