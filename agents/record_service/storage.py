from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import yaml

from agents.record_service.models import (
    ActionAppendRequest,
    ApprovalAppendRequest,
    CloseIncidentRequest,
    CommunicationAppendRequest,
    CreateIncidentRequest,
    DecisionAppendRequest,
    EvidenceAppendRequest,
    IncidentRecord,
    IncidentSummary,
    StatusUpdateAppendRequest,
    TimelineAppendRequest,
    UpdateIncidentRequest,
)


REQUIRED_SECTIONS = [
    "Summary",
    "Current Status",
    "Timeline",
    "Decisions",
    "Actions",
    "Approvals",
    "Evidence",
    "Communications",
    "Post-Incident Report",
]
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]+$")


class RecordNotFoundError(Exception):
    pass


class RecordAlreadyExistsError(Exception):
    pass


class InvalidRecordIdError(Exception):
    pass


class UpdateHook(Protocol):
    def after_write(self, record_id: str, path: Path) -> None:
        """Run after a record is durably written."""


class NoopUpdateHook:
    def after_write(self, record_id: str, path: Path) -> None:
        return None


@dataclass(frozen=True)
class SectionAppend:
    section: str
    line: str


class MarkdownRecordStore:
    def __init__(
        self,
        records_dir: Path,
        reports_dir: Path | None = None,
        update_hook: UpdateHook | None = None,
    ) -> None:
        self.records_dir = records_dir
        self.reports_dir = reports_dir or records_dir.parent / "reports"
        self.update_hook = update_hook or NoopUpdateHook()
        self._locks_guard = threading.Lock()
        self._locks: dict[str, threading.RLock] = {}

    def create(self, request: CreateIncidentRequest) -> IncidentRecord:
        first_signal_at = request.signals[0].observed_at
        incident_id = f"{file_safe_timestamp(first_signal_at)}-{request.incident_type_id}"
        path = self._path_for(incident_id)
        with self._lock_for(incident_id):
            if path.exists():
                raise RecordAlreadyExistsError(incident_id)
            metadata = {
                "schema_version": 1,
                "id": incident_id,
                "title": f"{first_signal_at}-{request.incident_type_id}",
                "incident_type_id": request.incident_type_id,
                "severity": request.severity,
                "status": "detected",
                "created_at": first_signal_at,
                "first_signal_at": first_signal_at,
                "closed_at": None,
                "affected_service": request.affected_service,
                "environment": request.environment,
                "ownership": request.ownership.model_dump(),
                "roles": request.roles,
                "signals": [signal.model_dump(exclude_none=True) for signal in request.signals],
                "resources": [resource.model_dump() for resource in request.resources],
                "post_incident_report": None,
            }
            markdown = render_new_record(metadata, request.summary, request.current_status)
            self._write(path, markdown, incident_id)
        return self.get(incident_id)

    def get(self, incident_id: str) -> IncidentRecord:
        path = self._path_for(incident_id)
        if not path.exists():
            raise RecordNotFoundError(incident_id)
        markdown = path.read_text(encoding="utf-8")
        metadata, _ = split_front_matter(markdown)
        return IncidentRecord(
            id=incident_id,
            path=str(path),
            metadata=metadata,
            markdown=markdown,
        )

    def list(self, status: str = "active") -> list[IncidentSummary]:
        self.records_dir.mkdir(parents=True, exist_ok=True)
        summaries: list[IncidentSummary] = []
        for path in sorted(self.records_dir.glob("*.md")):
            record = self.get(path.stem)
            metadata = record.metadata
            if status == "active" and metadata.get("status") == "closed":
                continue
            if status == "closed" and metadata.get("status") != "closed":
                continue
            summaries.append(
                IncidentSummary(
                    id=record.id,
                    title=metadata["title"],
                    status=metadata["status"],
                    severity=metadata["severity"],
                    affected_service=metadata["affected_service"],
                    created_at=metadata["created_at"],
                    closed_at=metadata.get("closed_at"),
                )
            )
        return summaries

    def update(self, incident_id: str, request: UpdateIncidentRequest) -> IncidentRecord:
        with self._lock_for(incident_id):
            metadata, body = self._read_parts(incident_id)
            patch = request.model_dump(exclude_none=True)
            summary = patch.pop("summary", None)
            current_status = patch.pop("current_status", None)
            metadata.update(patch)
            if summary is not None:
                body = replace_section_body(body, "Summary", summary)
            if current_status is not None:
                body = replace_section_body(body, "Current Status", current_status)
            self._write_parts(incident_id, metadata, body)
        return self.get(incident_id)

    def close(self, incident_id: str, request: CloseIncidentRequest) -> IncidentRecord:
        with self._lock_for(incident_id):
            metadata, body = self._read_parts(incident_id)
            metadata["status"] = "closed"
            metadata["closed_at"] = request.closed_at
            if request.post_incident_report is not None:
                metadata["post_incident_report"] = request.post_incident_report
                body = replace_section_body(
                    body,
                    "Post-Incident Report",
                    f"- Report: `{request.post_incident_report}`",
                )
            body = append_to_section(
                body,
                SectionAppend(
                    "Timeline",
                    f"- {request.closed_at} | {request.role} | closed | {request.message}",
                ),
            )
            self._write_parts(incident_id, metadata, body)
        return self.get(incident_id)

    def append_timeline(
        self, incident_id: str, request: TimelineAppendRequest
    ) -> IncidentRecord:
        line = f"- {request.timestamp} | {request.role} | {request.status} | {request.text}"
        return self._append(incident_id, SectionAppend("Timeline", line))

    def append_status_update(
        self, incident_id: str, request: StatusUpdateAppendRequest
    ) -> IncidentRecord:
        with self._lock_for(incident_id):
            metadata, body = self._read_parts(incident_id)
            metadata["status"] = request.status
            body = append_to_section(
                body,
                SectionAppend(
                    "Timeline",
                    f"- {request.timestamp} | {request.role} | {request.status} | {request.message}",
                ),
            )
            body = replace_section_body(body, "Current Status", request.message)
            self._write_parts(incident_id, metadata, body)
        return self.get(incident_id)

    def append_decision(
        self, incident_id: str, request: DecisionAppendRequest
    ) -> IncidentRecord:
        line = (
            f"| {request.time} | {request.role} | {request.decision} | "
            f"{request.rationale} | {request.outcome} |"
        )
        return self._append(incident_id, SectionAppend("Decisions", line))

    def append_action(self, incident_id: str, request: ActionAppendRequest) -> IncidentRecord:
        command = f"`{request.command}`" if request.command else ""
        line = (
            f"| {request.time} | {request.role} | {request.action} | "
            f"{command} | {request.result} |"
        )
        return self._append(incident_id, SectionAppend("Actions", line))

    def append_approval(
        self, incident_id: str, request: ApprovalAppendRequest
    ) -> IncidentRecord:
        line = (
            f"| {request.requested_at} | {request.requested_by} | {request.action} | "
            f"{request.approver} | {request.decision_at or ''} | "
            f"{request.decision} | {request.notes} |"
        )
        return self._append(incident_id, SectionAppend("Approvals", line))

    def append_evidence(
        self, incident_id: str, request: EvidenceAppendRequest
    ) -> IncidentRecord:
        line = (
            f"| {request.time} | {request.role} | {request.type} | "
            f"{request.reference} | {request.summary} |"
        )
        return self._append(incident_id, SectionAppend("Evidence", line))

    def append_communication(
        self, incident_id: str, request: CommunicationAppendRequest
    ) -> IncidentRecord:
        line = f"| {request.time} | {request.role} | {request.audience} | {request.message} |"
        return self._append(incident_id, SectionAppend("Communications", line))

    def get_report(self, report_path: str) -> str:
        path = (self.reports_dir / report_path).resolve()
        if not path.is_relative_to(self.reports_dir.resolve()):
            raise InvalidRecordIdError(report_path)
        if not path.exists():
            raise RecordNotFoundError(report_path)
        return path.read_text(encoding="utf-8")

    def _append(self, incident_id: str, append: SectionAppend) -> IncidentRecord:
        with self._lock_for(incident_id):
            metadata, body = self._read_parts(incident_id)
            body = append_to_section(body, append)
            self._write_parts(incident_id, metadata, body)
        return self.get(incident_id)

    def _read_parts(self, incident_id: str) -> tuple[dict, str]:
        path = self._path_for(incident_id)
        if not path.exists():
            raise RecordNotFoundError(incident_id)
        return split_front_matter(path.read_text(encoding="utf-8"))

    def _write_parts(self, incident_id: str, metadata: dict, body: str) -> None:
        self._write(self._path_for(incident_id), join_front_matter(metadata, body), incident_id)

    def _path_for(self, incident_id: str) -> Path:
        if not SAFE_ID_RE.fullmatch(incident_id) or "/" in incident_id:
            raise InvalidRecordIdError(incident_id)
        return self.records_dir / f"{incident_id}.md"

    def _lock_for(self, incident_id: str) -> threading.RLock:
        with self._locks_guard:
            if incident_id not in self._locks:
                self._locks[incident_id] = threading.RLock()
            return self._locks[incident_id]

    def _write(self, path: Path, markdown: str, incident_id: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = path.with_suffix(".md.tmp")
        temporary_path.write_text(markdown, encoding="utf-8")
        temporary_path.replace(path)
        self.update_hook.after_write(incident_id, path)


def file_safe_timestamp(timestamp: str) -> str:
    return timestamp.replace(":", "-")


def split_front_matter(markdown: str) -> tuple[dict, str]:
    if not markdown.startswith("---\n"):
        raise ValueError("record is missing front matter")
    parts = markdown.split("---\n", 2)
    if len(parts) != 3:
        raise ValueError("record front matter is not closed")
    metadata = yaml.safe_load(parts[1]) or {}
    return metadata, parts[2]


def join_front_matter(metadata: dict, body: str) -> str:
    front_matter = yaml.safe_dump(metadata, sort_keys=False, allow_unicode=False)
    return f"---\n{front_matter}---\n{body.lstrip()}"


def render_new_record(metadata: dict, summary: str, current_status: str) -> str:
    body = "\n".join(
        [
            f"# {metadata['title']}",
            "",
            "## Summary",
            "",
            summary,
            "",
            "## Current Status",
            "",
            current_status,
            "",
            "## Timeline",
            "",
            f"- {metadata['created_at']} | incident_commander | detected | Incident record created.",
            "",
            "## Decisions",
            "",
            "| Time | Role | Decision | Rationale | Outcome |",
            "| --- | --- | --- | --- | --- |",
            "",
            "## Actions",
            "",
            "| Time | Role | Action | Command | Result |",
            "| --- | --- | --- | --- | --- |",
            "",
            "## Approvals",
            "",
            "| Requested At | Requested By | Action | Approver | Decision At | Decision | Notes |",
            "| --- | --- | --- | --- | --- | --- | --- |",
            "",
            "## Evidence",
            "",
            "| Time | Role | Type | Reference | Summary |",
            "| --- | --- | --- | --- | --- |",
            "",
            "## Communications",
            "",
            "| Time | Role | Audience | Message |",
            "| --- | --- | --- | --- |",
            "",
            "## Post-Incident Report",
            "",
        ]
    )
    return join_front_matter(metadata, body)


def replace_section_body(body: str, section: str, content: str) -> str:
    lines = body.splitlines()
    start, end = section_bounds(lines, section)
    replacement = [f"## {section}", "", content.strip(), ""]
    return "\n".join(lines[:start] + replacement + lines[end:]).rstrip() + "\n"


def append_to_section(body: str, append: SectionAppend) -> str:
    lines = body.splitlines()
    start, end = section_bounds(lines, append.section)
    insert_at = end
    while insert_at > start and not lines[insert_at - 1].strip():
        insert_at -= 1
    new_lines = lines[:insert_at] + [append.line] + lines[insert_at:]
    return "\n".join(new_lines).rstrip() + "\n"


def section_bounds(lines: list[str], section: str) -> tuple[int, int]:
    heading = f"## {section}"
    try:
        start = lines.index(heading)
    except ValueError as exc:
        raise ValueError(f"missing section: {section}") from exc
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if lines[index].startswith("## "):
            end = index
            break
    return start, end
