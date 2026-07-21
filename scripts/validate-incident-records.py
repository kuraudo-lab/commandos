#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RECORDS = [REPO_ROOT / "agents" / "records" / "examples"]

REQUIRED_FRONT_MATTER_FIELDS = {
    "schema_version",
    "id",
    "title",
    "incident_type_id",
    "severity",
    "status",
    "created_at",
    "first_signal_at",
    "closed_at",
    "affected_service",
    "environment",
    "ownership",
    "roles",
    "signals",
    "resources",
    "post_incident_report",
    "generated_runbook",
}
REQUIRED_SECTIONS = {
    "Summary",
    "Current Status",
    "Timeline",
    "Decisions",
    "Actions",
    "Approvals",
    "Evidence",
    "Communications",
    "Post-Incident Report",
}
LIFECYCLE = [
    "detected",
    "triggered",
    "triaging",
    "awaiting_approval",
    "mitigating",
    "monitoring",
    "resolved",
    "closed",
]
TIMESTAMP_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
TIMELINE_RE = re.compile(
    r"^- (?P<timestamp>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z) "
    r"\| (?P<role>[a-z0-9_]+) "
    r"\| (?P<status>[a-z0-9_-]+) "
    r"\| (?P<text>.+)$"
)


class RecordError(Exception):
    pass


def split_front_matter(text: str, path: Path) -> tuple[dict[str, Any], str]:
    if not text.startswith("---\n"):
        raise RecordError(f"{path}: missing YAML front matter")
    parts = text.split("---\n", 2)
    if len(parts) != 3:
        raise RecordError(f"{path}: front matter is not closed")
    loaded = yaml.safe_load(parts[1]) or {}
    if not isinstance(loaded, dict):
        raise RecordError(f"{path}: front matter must be a mapping")
    return loaded, parts[2]


def collect_record_paths(paths: list[Path]) -> list[Path]:
    records: list[Path] = []
    for path in paths:
        if path.is_dir():
            records.extend(sorted(path.glob("*.md")))
        else:
            records.append(path)
    return records


def heading_lines(body: str) -> list[str]:
    return [line.strip() for line in body.splitlines() if line.startswith("#")]


def section_names(body: str) -> set[str]:
    names: set[str] = set()
    for line in body.splitlines():
        if line.startswith("## "):
            names.add(line.removeprefix("## ").strip())
    return names


def timeline_lines(body: str) -> list[str]:
    in_timeline = False
    lines: list[str] = []
    for line in body.splitlines():
        if line == "## Timeline":
            in_timeline = True
            continue
        if in_timeline and line.startswith("## "):
            break
        if in_timeline and line.startswith("- "):
            lines.append(line)
    return lines


def file_safe_timestamp(timestamp: str) -> str:
    return timestamp.replace(":", "-")


def require_timestamp(
    front_matter: dict[str, Any], field: str, path: Path, errors: list[str]
) -> str | None:
    value = front_matter[field]
    if not isinstance(value, str) or not TIMESTAMP_RE.fullmatch(value):
        errors.append(
            f"{path}: {field} must be a quoted UTC ISO-8601 string ending in Z"
        )
        return None
    return value


def validate_record(path: Path, require_full_lifecycle: bool) -> list[str]:
    errors: list[str] = []
    try:
        front_matter, body = split_front_matter(path.read_text(encoding="utf-8"), path)
    except (OSError, RecordError) as exc:
        return [str(exc)]

    missing = REQUIRED_FRONT_MATTER_FIELDS - set(front_matter.keys())
    for field in sorted(missing):
        errors.append(f"{path}: front matter missing required field: {field}")

    if missing:
        return errors

    created_at = require_timestamp(front_matter, "created_at", path, errors)
    first_signal_at = require_timestamp(front_matter, "first_signal_at", path, errors)
    closed_at = front_matter["closed_at"]
    if closed_at is not None and (
        not isinstance(closed_at, str) or not TIMESTAMP_RE.fullmatch(closed_at)
    ):
        errors.append(
            f"{path}: closed_at must be null or a quoted UTC ISO-8601 string ending in Z"
        )

    if not created_at or not first_signal_at:
        return errors

    expected_id = (
        f"{file_safe_timestamp(first_signal_at)}-"
        f"{front_matter['incident_type_id']}"
    )
    if front_matter["id"] != expected_id:
        errors.append(f"{path}: id must be {expected_id}")
    if path.stem != front_matter["id"]:
        errors.append(f"{path}: filename must match front matter id")

    expected_title_prefix = f"{first_signal_at}-{front_matter['incident_type_id']}"
    if not str(front_matter["title"]).startswith(expected_title_prefix):
        errors.append(f"{path}: title must start with {expected_title_prefix}")

    headings = heading_lines(body)
    if not headings or headings[0] != f"# {front_matter['title']}":
        errors.append(f"{path}: first heading must match front matter title")

    found_sections = section_names(body)
    for section in sorted(REQUIRED_SECTIONS - found_sections):
        errors.append(f"{path}: missing required section: {section}")

    statuses: list[str] = []
    for line in timeline_lines(body):
        match = TIMELINE_RE.fullmatch(line)
        if not match:
            errors.append(
                f"{path}: timeline entry must start with timestamp, role, and status: {line}"
            )
            continue
        statuses.append(match.group("status"))

    if require_full_lifecycle:
        cursor = 0
        for status in statuses:
            if cursor < len(LIFECYCLE) and status == LIFECYCLE[cursor]:
                cursor += 1
        if cursor != len(LIFECYCLE):
            errors.append(
                f"{path}: timeline must walk through lifecycle: {', '.join(LIFECYCLE)}"
            )

    return errors


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate incident record Markdown files")
    parser.add_argument("paths", nargs="*", type=Path, default=DEFAULT_RECORDS)
    parser.add_argument(
        "--no-full-lifecycle",
        action="store_true",
        help="do not require every lifecycle status to appear in order",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    paths = collect_record_paths(args.paths)
    if not paths:
        print("error: no incident record files found", file=sys.stderr)
        return 1

    errors: list[str] = []
    for path in paths:
        errors.extend(validate_record(path, not args.no_full_lifecycle))

    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1

    print(f"ok: validated {len(paths)} incident record(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
