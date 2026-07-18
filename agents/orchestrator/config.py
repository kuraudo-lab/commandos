from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COMMON_CONFIG = REPO_ROOT / "agents" / "config" / "common.yaml"
DEFAULT_LOCAL_CONFIG = REPO_ROOT / "agents" / "config" / "local.yaml"


class OrchestratorConfigError(Exception):
    pass


def load_orchestrator_config(
    overlay_path: Path,
    common_path: Path = DEFAULT_COMMON_CONFIG,
) -> dict[str, Any]:
    return deep_merge(load_yaml(common_path), load_yaml(overlay_path))


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise OrchestratorConfigError(f"{path}: {exc.strerror}") from exc
    if not isinstance(loaded, dict):
        raise OrchestratorConfigError(f"{path}: expected a YAML mapping")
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


def namespace_for(config: dict[str, Any], namespace_ref: str) -> str:
    namespaces = config["environment"]["kubernetes"]["namespaces"]
    try:
        return namespaces[namespace_ref]
    except KeyError as exc:
        raise OrchestratorConfigError(
            f"unknown Kubernetes namespace reference: {namespace_ref}"
        ) from exc


def storage_path(config: dict[str, Any], key: str) -> Path:
    try:
        raw_path = config["storage"][key]
    except KeyError as exc:
        raise OrchestratorConfigError(f"storage.{key} is required") from exc
    path = Path(raw_path)
    if path.is_absolute():
        return path
    return REPO_ROOT / path


def configured_storage_paths(config: dict[str, Any]) -> dict[str, Path]:
    return {
        "incident_records_path": storage_path(config, "incident_records_path"),
        "postmortem_reports_path": storage_path(config, "postmortem_reports_path"),
        "generated_runbooks_path": storage_path(config, "generated_runbooks_path"),
        "generated_scripts_path": storage_path(config, "generated_scripts_path"),
    }
