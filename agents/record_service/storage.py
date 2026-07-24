from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from difflib import unified_diff
from pathlib import Path
from typing import Any, Protocol

import yaml
from pydantic import ValidationError

from agents.record_service.models import (
    ActionAppendRequest,
    ApprovalAppendRequest,
    ApproveIncidentRequest,
    CloseIncidentRequest,
    CommunicationAppendRequest,
    CreateIncidentRequest,
    DecisionAppendRequest,
    EvidenceAppendRequest,
    IncidentRecord,
    IncidentSummary,
    PostmortemReportSummary,
    RunbookContextItem,
    RunbookSummary,
    RunbookComment,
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
OPERATIONS_REMEDIATION_APPROVAL_ACTION = "operations-remediation-plan"
RESOLVE_INCIDENT_APPROVAL_ACTION = "resolve-incident"
CLOSED_STATUSES = {"closed", "resolved"}
VALID_INCIDENT_STATUSES = {
    "detected",
    "triggered",
    "triaging",
    "awaiting_approval",
    "mitigating",
    "monitoring",
    "resolved",
    "closed",
    "blocked",
}
ALLOWED_INCIDENT_TRANSITIONS = {
    "detected": {"triggered", "triaging", "mitigating", "blocked", "resolved", "closed"},
    "triggered": {"triaging", "mitigating", "blocked", "resolved", "closed"},
    "triaging": {"awaiting_approval", "mitigating", "monitoring", "blocked", "resolved", "closed"},
    "awaiting_approval": {"triaging", "mitigating", "monitoring", "blocked", "resolved", "closed"},
    "mitigating": {"triaging", "monitoring", "blocked", "resolved", "closed"},
    "monitoring": {"awaiting_approval", "triaging", "resolved", "closed"},
    "blocked": {"triaging", "closed"},
    "resolved": {"closed", "triaging"},
    "closed": {"triaging"},
}
REPORT_EVIDENCE_GROUPS = {
    "metrics": {"metric", "metrics", "prometheus", "grafana"},
    "logs": {"log", "logs", "loki"},
    "traces": {"trace", "traces", "tempo"},
}
RUNBOOK_MATCH_EXACT = 2
RUNBOOK_MATCH_SERVICE = 1


class RecordNotFoundError(Exception):
    pass


class RecordAlreadyExistsError(Exception):
    pass


class InvalidRecordIdError(Exception):
    pass


class InvalidIncidentTransitionError(Exception):
    pass


class UpdateHook(Protocol):
    def after_write(self, record_id: str, path: Path) -> None:
        """Run after a record is durably written."""


class RunbookGenerator(Protocol):
    def synthesize(self, metadata: dict, body: str) -> dict[str, Any]:
        """Return structured runbook content synthesized from an incident record."""


class NoopUpdateHook:
    def after_write(self, record_id: str, path: Path) -> None:
        return None


class DeterministicRunbookGenerator:
    def synthesize(self, metadata: dict, body: str) -> dict[str, Any]:
        decisions = parse_markdown_table(extract_section(body, "Decisions"))
        actions = parse_markdown_table(extract_section(body, "Actions"))
        approvals = parse_markdown_table(extract_section(body, "Approvals"))
        evidence = parse_markdown_table(extract_section(body, "Evidence"))
        timeline = parse_timeline_entries(extract_section(body, "Timeline"))
        approved_verified_actions = filter_approved_verified_actions(actions, approvals)
        return {
            "summary": choose_runbook_summary(metadata, body, decisions, evidence),
            "diagnosis_steps": choose_diagnosis_steps(timeline, evidence),
            "recovery_steps": choose_recovery_steps(approved_verified_actions),
            "verification_steps": choose_verification_steps(approved_verified_actions, evidence),
            "commands": choose_command_examples(approved_verified_actions),
        }


@dataclass(frozen=True)
class SectionAppend:
    section: str
    line: str


@dataclass(frozen=True)
class RunbookPayload:
    runbook_path: str
    markdown: str
    review_state: str
    comments: list[RunbookComment]
    pending_path: str | None
    pending_markdown: str | None
    diff_markdown: str | None
    record: IncidentRecord


class MarkdownRecordStore:
    def __init__(
        self,
        records_dir: Path,
        reports_dir: Path | None = None,
        runbooks_dir: Path | None = None,
        runbook_generator: RunbookGenerator | None = None,
        update_hook: UpdateHook | None = None,
    ) -> None:
        self.records_dir = records_dir
        self.reports_dir = reports_dir or records_dir.parent / "reports"
        self.runbooks_dir = runbooks_dir or records_dir.parent / "runbooks"
        self.runbook_generator = runbook_generator or DeterministicRunbookGenerator()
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
                "generated_runbook": None,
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
        summaries: list[IncidentSummary] = []
        for record in self._records_by_created_at_desc():
            metadata = record.metadata
            if status == "active" and metadata.get("status") in CLOSED_STATUSES:
                continue
            if status == "closed" and metadata.get("status") not in CLOSED_STATUSES:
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

    def list_reports(self) -> list[PostmortemReportSummary]:
        reports: list[PostmortemReportSummary] = []
        for record in self._records_by_created_at_desc():
            metadata = record.metadata
            report_path = metadata.get("post_incident_report")
            if not report_path:
                continue
            reports.append(
                PostmortemReportSummary(
                    incident_id=record.id,
                    title=metadata["title"],
                    report_path=report_path,
                    created_at=metadata["created_at"],
                    closed_at=metadata.get("closed_at"),
                )
            )
        return reports

    def list_runbooks(self) -> list[RunbookSummary]:
        runbooks: list[RunbookSummary] = []
        seen_keys: set[str] = set()
        for record in self._records_by_created_at_desc():
            metadata = record.metadata
            runbook = metadata.get("generated_runbook")
            if not isinstance(runbook, dict) or not runbook.get("path"):
                continue
            key = stable_runbook_path(metadata)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            runbooks.append(
                RunbookSummary(
                    incident_id=record.id,
                    title=runbook_title(metadata),
                    runbook_path=runbook["path"],
                    review_state=runbook.get("review_state") or "candidate",
                    pending_path=runbook.get("pending_path"),
                    created_at=metadata["created_at"],
                    generated_at=runbook.get("generated_at") or metadata["created_at"],
                )
            )
        return runbooks

    def runbook_context_for_incident(
        self,
        incident_id: str,
        limit: int = 3,
    ) -> list[RunbookContextItem]:
        target = self.get(incident_id)
        target_metadata = target.metadata
        target_service = str(target_metadata.get("affected_service") or "")
        target_incident_type = str(target_metadata.get("incident_type_id") or "")
        pending_keys = self._pending_runbook_keys()
        exact_matches: list[tuple[int, str, RunbookContextItem]] = []
        service_matches: list[tuple[int, str, RunbookContextItem]] = []
        for record in self._records_by_created_at_desc():
            if record.id == incident_id:
                continue
            metadata = record.metadata
            runbook = metadata.get("generated_runbook")
            if not isinstance(runbook, dict) or runbook.get("review_state") != "approved":
                continue
            if runbook.get("pending_path"):
                continue
            if stable_runbook_path(metadata) in pending_keys:
                continue
            runbook_path = runbook.get("path")
            if not isinstance(runbook_path, str) or not runbook_path:
                continue
            source_service = str(metadata.get("affected_service") or "")
            source_incident_type = str(metadata.get("incident_type_id") or "")
            rank = runbook_context_rank(
                target_service=target_service,
                target_incident_type=target_incident_type,
                source_service=source_service,
                source_incident_type=source_incident_type,
            )
            if rank is None:
                continue
            try:
                markdown = self.get_runbook(runbook_path)
            except (InvalidRecordIdError, RecordNotFoundError):
                continue
            generated_at = runbook.get("generated_at") or metadata.get("created_at")
            if not isinstance(generated_at, str):
                continue
            try:
                item = RunbookContextItem(
                    runbook_path=runbook_path,
                    source_incident_id=record.id,
                    title=runbook_title(metadata),
                    affected_service=source_service,
                    incident_type_id=source_incident_type,
                    review_state="approved",
                    approved_at=runbook.get("approved_at"),
                    generated_at=generated_at,
                    relevance_reason=runbook_context_reason(rank),
                    markdown=markdown,
                )
            except ValidationError:
                continue
            match = (rank, str(runbook.get("approved_at") or generated_at), item)
            if rank == RUNBOOK_MATCH_EXACT:
                exact_matches.append(match)
            else:
                service_matches.append(match)
        matches = exact_matches or service_matches
        matches.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [item for _, _, item in matches[:limit]]

    def _records_by_created_at_desc(self) -> list[IncidentRecord]:
        self.records_dir.mkdir(parents=True, exist_ok=True)
        records = [self.get(path.stem) for path in sorted(self.records_dir.glob("*.md"))]
        return sorted(records, key=lambda record: record.metadata.get("created_at", ""), reverse=True)

    def update(self, incident_id: str, request: UpdateIncidentRequest) -> IncidentRecord:
        with self._lock_for(incident_id):
            metadata, body = self._read_parts(incident_id)
            patch = request.model_dump(exclude_none=True)
            summary = patch.pop("summary", None)
            current_status = patch.pop("current_status", None)
            if "status" in patch:
                validate_incident_transition(
                    incident_id,
                    str(metadata.get("status") or ""),
                    str(patch["status"]),
                )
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
                body = replace_section_body(body, "Post-Incident Report", render_post_incident_links(metadata))
            body = append_to_section(
                body,
                SectionAppend(
                    "Timeline",
                    f"- {request.closed_at} | {request.role} | closed | {request.message}",
                ),
            )
            self._write_parts(incident_id, metadata, body)
        return self.get(incident_id)

    def approve(self, incident_id: str, request: ApproveIncidentRequest) -> IncidentRecord:
        with self._lock_for(incident_id):
            metadata, body = self._read_parts(incident_id)
            current_status = metadata.get("status")
            if current_status == "triggered":
                return self.get(incident_id)
            if current_status != "detected":
                raise InvalidIncidentTransitionError(
                    f"cannot approve incident {incident_id} from status {current_status}"
                )
            metadata["status"] = "triggered"
            body = replace_section_body(
                body,
                "Current Status",
                "Incident response triggered by human approval.",
            )
            body = append_to_section(
                body,
                SectionAppend(
                    "Approvals",
                    (
                        f"| {request.approved_at} | incident_commander | "
                        f"start-incident-response | {request.approver} | "
                        f"{request.approved_at} | approved | {request.notes} |"
                    ),
                ),
            )
            body = append_to_section(
                body,
                SectionAppend(
                    "Timeline",
                    (
                        f"- {request.approved_at} | incident_commander | triggered | "
                        "Human operator approved and triggered incident response."
                    ),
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
            validate_incident_transition(
                incident_id,
                str(metadata.get("status") or ""),
                request.status,
            )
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
        with self._lock_for(incident_id):
            metadata, body = self._read_parts(incident_id)
            body = append_to_section(
                body,
                SectionAppend(
                    "Approvals",
                    (
                        f"| {request.requested_at} | {request.requested_by} | {request.action} | "
                        f"{request.approver} | {request.decision_at or ''} | "
                        f"{request.decision} | {request.notes} |"
                    ),
                ),
            )
            decision = request.decision.lower()
            decision_time = request.decision_at or request.requested_at
            if is_remediation_approval_action(request.action):
                if decision == "approved":
                    metadata["status"] = "mitigating"
                    message = (
                        "Human approved the operations remediation proposal; "
                        "incident commander assigned execution to operations_lead."
                    )
                    body = replace_section_body(body, "Current Status", message)
                    body = append_to_section(
                        body,
                        SectionAppend(
                            "Timeline",
                            (
                                f"- {decision_time} | incident_commander | mitigating | "
                                "Assigned approved remediation to operations_lead for execution."
                            ),
                        ),
                    )
                elif decision == "rejected":
                    metadata["status"] = "blocked"
                    message = (
                        "Human rejected the operations remediation proposal; "
                        "incident commander must request an alternative."
                    )
                    body = replace_section_body(body, "Current Status", message)
                    body = append_to_section(
                        body,
                        SectionAppend(
                            "Timeline",
                            (
                                f"- {decision_time} | incident_commander | blocked | "
                                "Human rejected the operations remediation proposal."
                            ),
                        ),
                    )
            elif request.action == RESOLVE_INCIDENT_APPROVAL_ACTION:
                if decision == "approved":
                    metadata["status"] = "resolved"
                    metadata["closed_at"] = decision_time
                    message = "Human approved resolution after the post-clear monitoring window."
                    body = replace_section_body(body, "Current Status", message)
                    body = append_to_section(
                        body,
                        SectionAppend(
                            "Timeline",
                            (
                                f"- {decision_time} | incident_commander | resolved | "
                                "Human approved resolving the incident."
                            ),
                        ),
                    )
                elif decision == "rejected":
                    metadata["status"] = "monitoring"
                    message = (
                        "Human rejected incident resolution; incident commander continues monitoring."
                    )
                    body = replace_section_body(body, "Current Status", message)
                    body = append_to_section(
                        body,
                        SectionAppend(
                            "Timeline",
                            (
                                f"- {decision_time} | incident_commander | monitoring | "
                                "Human rejected resolving the incident."
                            ),
                        ),
                    )
            self._write_parts(incident_id, metadata, body)
        return self.get(incident_id)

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

    def get_runbook(self, runbook_path: str) -> str:
        path = self._runbook_path(runbook_path)
        if not path.exists():
            raise RecordNotFoundError(runbook_path)
        return path.read_text(encoding="utf-8")

    def generate_postmortem(self, incident_id: str) -> tuple[str, str, IncidentRecord]:
        with self._lock_for(incident_id):
            metadata, body = self._read_parts(incident_id)
            if metadata.get("status") not in CLOSED_STATUSES:
                raise InvalidIncidentTransitionError(
                    f"cannot generate post-mortem for incident {incident_id} "
                    f"with status {metadata.get('status')}"
                )
            report_path = f"{incident_id}-postmortem.md"
            report_markdown = render_postmortem_report(metadata, body)
            self._write_report(report_path, report_markdown)
            metadata["post_incident_report"] = report_path
            body = replace_section_body(
                body,
                "Post-Incident Report",
                render_post_incident_links(metadata),
            )
            self._write_parts(incident_id, metadata, body)
        return report_path, report_markdown, self.get(incident_id)

    def get_runbook_payload(self, incident_id: str) -> RunbookPayload:
        with self._lock_for(incident_id):
            metadata, _ = self._read_parts(incident_id)
            info = self._require_runbook_info(metadata, incident_id)
            runbook_path = info["path"]
            pending_path = info.get("pending_path")
            markdown = self.get_runbook(runbook_path)
            pending_markdown = self.get_runbook(pending_path) if pending_path else None
            diff_markdown = (
                render_markdown_diff(runbook_path, pending_path, markdown, pending_markdown)
                if pending_path and pending_markdown
                else None
            )
            return RunbookPayload(
                runbook_path=runbook_path,
                markdown=markdown,
                review_state=info.get("review_state") or "candidate",
                comments=self._read_runbook_comments(incident_id),
                pending_path=pending_path,
                pending_markdown=pending_markdown,
                diff_markdown=diff_markdown,
                record=self.get(incident_id),
            )

    def generate_runbook(self, incident_id: str) -> RunbookPayload:
        with self._lock_for(incident_id):
            metadata, body = self._read_parts(incident_id)
            if metadata.get("status") not in CLOSED_STATUSES:
                raise InvalidIncidentTransitionError(
                    f"cannot generate runbook for incident {incident_id} "
                    f"with status {metadata.get('status')}"
                )
            generated_at = runbook_timestamp(metadata)
            existing = metadata.get("generated_runbook") or {}
            if not existing.get("path"):
                existing = self._find_existing_runbook_for_refresh(metadata, incident_id) or {}
            runbook_path = stable_runbook_path(metadata)
            generated_markdown = render_runbook(
                metadata,
                body,
                self._synthesize_runbook(metadata, body),
                generated_at,
            )
            existing_source_path = self._existing_runbook_source_path(existing, runbook_path)
            has_existing_runbook = existing_source_path is not None
            current_state = existing.get("review_state") or "candidate"
            comments = self._read_runbook_comments(incident_id)
            pending_path = None
            pending_markdown = None
            diff_markdown = None
            if has_existing_runbook:
                current_markdown = self.get_runbook(existing_source_path)
                if existing_source_path != runbook_path:
                    self._write_runbook(runbook_path, current_markdown)
                current_markdown = self.get_runbook(runbook_path)
                pending_path = pending_runbook_path(runbook_path)
                pending_markdown = generated_markdown
                diff_markdown = render_markdown_diff(runbook_path, pending_path, current_markdown, pending_markdown)
                self._write_runbook(pending_path, pending_markdown)
                metadata["generated_runbook"] = {
                    **existing,
                    "path": runbook_path,
                    "review_state": current_state,
                    "pending_path": pending_path,
                    "pending_generated_at": generated_at,
                }
                markdown = current_markdown
                review_state = current_state
            else:
                self._write_runbook(runbook_path, generated_markdown)
                metadata["generated_runbook"] = {
                    "path": runbook_path,
                    "generated_at": generated_at,
                    "review_state": "candidate",
                    "approved_at": None,
                    "pending_path": None,
                    "pending_generated_at": None,
                }
                markdown = generated_markdown
                review_state = "candidate"
            body = replace_section_body(body, "Post-Incident Report", render_post_incident_links(metadata))
            self._write_parts(incident_id, metadata, body)
        return RunbookPayload(
            runbook_path=runbook_path,
            markdown=markdown,
            review_state=review_state,
            comments=comments,
            pending_path=pending_path,
            pending_markdown=pending_markdown,
            diff_markdown=diff_markdown,
            record=self.get(incident_id),
        )

    def approve_runbook(
        self, incident_id: str, reviewed_at: str, reviewer: str, notes: str
    ) -> RunbookPayload:
        with self._lock_for(incident_id):
            metadata, body = self._read_parts(incident_id)
            info = self._require_runbook_info(metadata, incident_id)
            runbook_path = info["path"]
            pending_path = info.get("pending_path")
            if pending_path:
                markdown = self.get_runbook(pending_path)
                self._write_runbook(runbook_path, markdown)
                self._delete_runbook_if_exists(pending_path)
            else:
                markdown = self.get_runbook(runbook_path)
            metadata["generated_runbook"] = {
                **info,
                "review_state": "approved",
                "approved_at": reviewed_at,
                "approved_by": reviewer,
                "approval_notes": notes,
                "pending_path": None,
                "pending_generated_at": None,
            }
            body = replace_section_body(body, "Post-Incident Report", render_post_incident_links(metadata))
            self._write_parts(incident_id, metadata, body)
        return RunbookPayload(
            runbook_path=runbook_path,
            markdown=markdown,
            review_state="approved",
            comments=self._read_runbook_comments(incident_id),
            pending_path=None,
            pending_markdown=None,
            diff_markdown=None,
            record=self.get(incident_id),
        )

    def request_runbook_changes(
        self, incident_id: str, reviewed_at: str, reviewer: str, notes: str
    ) -> RunbookPayload:
        with self._lock_for(incident_id):
            metadata, body = self._read_parts(incident_id)
            info = self._require_runbook_info(metadata, incident_id)
            runbook_path = info["path"]
            pending_path = info.get("pending_path")
            pending_markdown = self.get_runbook(pending_path) if pending_path else None
            markdown = self.get_runbook(runbook_path)
            diff_markdown = (
                render_markdown_diff(runbook_path, pending_path, markdown, pending_markdown)
                if pending_path and pending_markdown
                else None
            )
            metadata["generated_runbook"] = {
                **info,
                "review_state": "changes_requested",
                "changes_requested_at": reviewed_at,
                "changes_requested_by": reviewer,
                "changes_requested_notes": notes,
            }
            body = replace_section_body(body, "Post-Incident Report", render_post_incident_links(metadata))
            self._write_parts(incident_id, metadata, body)
        return RunbookPayload(
            runbook_path=runbook_path,
            markdown=markdown,
            review_state="changes_requested",
            comments=self._read_runbook_comments(incident_id),
            pending_path=pending_path,
            pending_markdown=pending_markdown,
            diff_markdown=diff_markdown,
            record=self.get(incident_id),
        )

    def add_runbook_comment(
        self,
        incident_id: str,
        anchor: str,
        text: str,
        author: str,
        created_at: str,
    ) -> RunbookPayload:
        with self._lock_for(incident_id):
            metadata, _ = self._read_parts(incident_id)
            info = self._require_runbook_info(metadata, incident_id)
            comments = self._read_runbook_comments(incident_id)
            comment = RunbookComment(
                id=f"c{len(comments) + 1:03d}",
                anchor=anchor,
                text=text,
                author=author,
                created_at=created_at,
            )
            comments.append(comment)
            self._write_runbook_comments(incident_id, comments)
            runbook_path = info["path"]
            pending_path = info.get("pending_path")
            markdown = self.get_runbook(runbook_path)
            pending_markdown = self.get_runbook(pending_path) if pending_path else None
            diff_markdown = (
                render_markdown_diff(runbook_path, pending_path, markdown, pending_markdown)
                if pending_path and pending_markdown
                else None
            )
        return RunbookPayload(
            runbook_path=runbook_path,
            markdown=markdown,
            review_state=info.get("review_state") or "candidate",
            comments=comments,
            pending_path=pending_path,
            pending_markdown=pending_markdown,
            diff_markdown=diff_markdown,
            record=self.get(incident_id),
        )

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

    def _write_report(self, report_path: str, markdown: str) -> None:
        path = (self.reports_dir / report_path).resolve()
        if not path.is_relative_to(self.reports_dir.resolve()):
            raise InvalidRecordIdError(report_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = path.with_suffix(path.suffix + ".tmp")
        temporary_path.write_text(markdown, encoding="utf-8")
        temporary_path.replace(path)

    def _synthesize_runbook(self, metadata: dict, body: str) -> dict[str, Any]:
        try:
            return self.runbook_generator.synthesize(metadata, body)
        except Exception:
            return DeterministicRunbookGenerator().synthesize(metadata, body)

    def _runbook_path(self, runbook_path: str | None) -> Path:
        if not runbook_path:
            raise InvalidRecordIdError("")
        path = (self.runbooks_dir / runbook_path).resolve()
        if not path.is_relative_to(self.runbooks_dir.resolve()):
            raise InvalidRecordIdError(runbook_path)
        return path

    def _write_runbook(self, runbook_path: str, markdown: str) -> None:
        path = self._runbook_path(runbook_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = path.with_suffix(path.suffix + ".tmp")
        temporary_path.write_text(markdown, encoding="utf-8")
        temporary_path.replace(path)

    def _delete_runbook_if_exists(self, runbook_path: str) -> None:
        path = self._runbook_path(runbook_path)
        if path.exists():
            path.unlink()

    def _comments_path(self, incident_id: str) -> Path:
        self._path_for(incident_id)
        return self.runbooks_dir / f"{incident_id}-runbook.comments.yaml"

    def _read_runbook_comments(self, incident_id: str) -> list[RunbookComment]:
        path = self._comments_path(incident_id)
        if not path.exists():
            return []
        raw_comments = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        return [RunbookComment(**item) for item in raw_comments]

    def _write_runbook_comments(
        self, incident_id: str, comments: list[RunbookComment]
    ) -> None:
        path = self._comments_path(incident_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = path.with_suffix(path.suffix + ".tmp")
        serialized = [comment.model_dump() for comment in comments]
        temporary_path.write_text(
            yaml.safe_dump(serialized, sort_keys=False, allow_unicode=False),
            encoding="utf-8",
        )
        temporary_path.replace(path)

    def _require_runbook_info(self, metadata: dict, incident_id: str) -> dict:
        info = metadata.get("generated_runbook")
        if not isinstance(info, dict) or not info.get("path"):
            raise RecordNotFoundError(f"runbook for {incident_id}")
        return info

    def _existing_runbook_source_path(
        self,
        existing: dict,
        stable_path: str,
    ) -> str | None:
        existing_path = existing.get("path")
        try:
            if isinstance(existing_path, str) and self._runbook_path(existing_path).exists():
                return existing_path
            if self._runbook_path(stable_path).exists():
                return stable_path
        except InvalidRecordIdError:
            return None
        return None

    def _pending_runbook_keys(self) -> set[str]:
        keys: set[str] = set()
        for record in self._records_by_created_at_desc():
            runbook = record.metadata.get("generated_runbook")
            if isinstance(runbook, dict) and runbook.get("pending_path"):
                keys.add(stable_runbook_path(record.metadata))
        return keys

    def _find_existing_runbook_for_refresh(
        self,
        target_metadata: dict,
        target_incident_id: str,
    ) -> dict | None:
        target_service = str(target_metadata.get("affected_service") or "")
        target_incident_type = str(target_metadata.get("incident_type_id") or "")
        matches: list[tuple[str, dict]] = []
        for record in self._records_by_created_at_desc():
            if record.id == target_incident_id:
                continue
            metadata = record.metadata
            if str(metadata.get("affected_service") or "") != target_service:
                continue
            if str(metadata.get("incident_type_id") or "") != target_incident_type:
                continue
            runbook = metadata.get("generated_runbook")
            if not isinstance(runbook, dict) or not runbook.get("path"):
                continue
            if runbook.get("review_state") != "approved":
                continue
            try:
                self.get_runbook(runbook["path"])
            except (InvalidRecordIdError, RecordNotFoundError):
                continue
            matches.append((str(runbook.get("approved_at") or runbook.get("generated_at") or ""), runbook))
        if not matches:
            return None
        matches.sort(key=lambda item: item[0], reverse=True)
        return dict(matches[0][1])


def file_safe_timestamp(timestamp: str) -> str:
    return timestamp.replace(":", "-")


def is_remediation_approval_action(action: str) -> bool:
    return action == OPERATIONS_REMEDIATION_APPROVAL_ACTION or action.endswith(
        "-remediation-plan"
    )


def validate_incident_transition(incident_id: str, current_status: str, next_status: str) -> None:
    if next_status not in VALID_INCIDENT_STATUSES:
        raise InvalidIncidentTransitionError(
            f"unknown incident status {next_status} for incident {incident_id}"
        )
    if current_status == next_status:
        return
    allowed = ALLOWED_INCIDENT_TRANSITIONS.get(current_status, set())
    if next_status not in allowed:
        raise InvalidIncidentTransitionError(
            f"cannot transition incident {incident_id} from status {current_status} to {next_status}"
        )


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
            f"- {metadata['created_at']} | incident_commander | detected | Incident detected from signal and waiting for human approval.",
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


def render_postmortem_report(metadata: dict, body: str) -> str:
    timeline = parse_timeline_entries(extract_section(body, "Timeline"))
    decisions = parse_markdown_table(extract_section(body, "Decisions"))
    actions = parse_markdown_table(extract_section(body, "Actions"))
    approvals = parse_markdown_table(extract_section(body, "Approvals"))
    evidence = parse_markdown_table(extract_section(body, "Evidence"))
    communications = parse_markdown_table(extract_section(body, "Communications"))
    grouped_evidence = group_evidence(evidence)
    title = metadata.get("title") or metadata.get("id") or "Incident"

    sections = [
        f"# Post-Mortem: {title}",
        "",
        "## Incident Summary",
        "",
        f"- Incident ID: `{metadata.get('id', '')}`",
        f"- Incident record: [{metadata.get('id', '')}](/incidents/{metadata.get('id', '')})",
        f"- Severity: {metadata.get('severity', '')}",
        f"- Affected service: {metadata.get('affected_service', '')}",
        f"- Environment: {metadata.get('environment', '')}",
        f"- First signal: {metadata.get('first_signal_at', '')}",
        f"- Closed at: {metadata.get('closed_at') or 'not recorded'}",
        "",
        extract_section(body, "Summary") or "No summary recorded.",
        "",
        "## Timeline",
        "",
        render_bullet_lines(
            f"{item['time']} | {item['role']} | {item['status']} | {item['text']}"
            for item in timeline
        ),
        "",
        "## Root Cause Analysis",
        "",
        render_root_cause_analysis(decisions, actions, evidence),
        "",
        "## Metrics",
        "",
        render_evidence_group(
            grouped_evidence["metrics"],
            "No metric evidence was recorded.",
        ),
        "",
        "## Logs",
        "",
        render_evidence_group(
            grouped_evidence["logs"],
            "No log evidence was recorded. Known limitation: the operations lead "
            "agent does not collect logs during incidents yet.",
        ),
        "",
        "## Traces",
        "",
        render_evidence_group(grouped_evidence["traces"], "No trace evidence was recorded."),
        "",
        "## Other Evidence",
        "",
        render_evidence_group(grouped_evidence["other"], "No other evidence was recorded."),
        "",
        "## Decisions And Actions",
        "",
        render_decisions_and_actions(decisions, actions, approvals),
        "",
        "## Communications",
        "",
        render_table_rows(
            communications,
            ["Time", "Role", "Audience", "Message"],
            "No communications were recorded.",
        ),
        "",
    ]
    return "\n".join(sections).rstrip() + "\n"


def render_runbook(
    metadata: dict,
    body: str,
    synthesized: dict[str, Any],
    generated_at: str,
) -> str:
    evidence = parse_markdown_table(extract_section(body, "Evidence"))
    actions = parse_markdown_table(extract_section(body, "Actions"))
    approvals = parse_markdown_table(extract_section(body, "Approvals"))
    signals = metadata.get("signals") or []
    resources = metadata.get("resources") or []
    commands = allowed_generated_commands(synthesized.get("commands") or [], actions, approvals)
    title = runbook_title(metadata)
    sections = [
        f"# Runbook: {title}",
        "",
        "## Overview",
        "",
        f"- Source incident: [{metadata.get('id', '')}](/incidents/{metadata.get('id', '')})",
        f"- Affected service: {metadata.get('affected_service', '')}",
        f"- Severity: {metadata.get('severity', '')}",
        f"- Owner: {format_owner(metadata.get('ownership'))}",
        f"- Final status: {metadata.get('status', '')}",
        f"- Generated at: {generated_at}",
        f"- Review state: candidate",
        "",
        synthesized.get("summary") or "Generated from incident evidence.",
        "",
        "## Detection Signals",
        "",
        render_detection_signals(signals, evidence),
        "",
        "## Preconditions",
        "",
        render_preconditions(metadata, resources),
        "",
        "## Diagnosis Steps",
        "",
        render_numbered_lines(synthesized.get("diagnosis_steps") or []),
        "",
        "## Recovery Steps",
        "",
        render_numbered_lines(synthesized.get("recovery_steps") or []),
        "",
        "## Executable Commands",
        "",
        render_command_examples(commands),
        "",
        "## Verification Steps",
        "",
        render_numbered_lines(synthesized.get("verification_steps") or []),
        "",
        "## Rollback Or Escalation",
        "",
        "- Stop and request incident commander approval if observed symptoms differ from this source incident.",
        "- Revert any service, deployment, or configuration changes if verification fails after an approved remediation.",
        "- Escalate to the owning service team when command output or resource state does not match the preconditions.",
        "",
        "## Source Incident",
        "",
        f"- Incident record: [{metadata.get('id', '')}](/incidents/{metadata.get('id', '')})",
        "- This runbook was generated from incident evidence and remains advisory until human approval.",
        "- Executable commands are hints for future recovery workflows and must pass normal approval gates before execution.",
        "",
    ]
    if not actions:
        sections.extend(
            [
                "## Known Limitations",
                "",
                "- No action rows were recorded, so recovery guidance may be incomplete.",
                "",
            ]
        )
    return "\n".join(sections).rstrip() + "\n"


def render_post_incident_links(metadata: dict) -> str:
    lines: list[str] = []
    report = metadata.get("post_incident_report")
    if report:
        lines.append(f"- Report: `{report}`")
    runbook = metadata.get("generated_runbook")
    if isinstance(runbook, dict) and runbook.get("path"):
        state = runbook.get("review_state") or "candidate"
        line = f"- Runbook ({state}): `{runbook['path']}`"
        if runbook.get("pending_path"):
            line += f" with pending changes `{runbook['pending_path']}`"
        lines.append(line)
    return "\n".join(lines)


def render_markdown_diff(
    current_path: str,
    pending_path: str | None,
    current_markdown: str,
    pending_markdown: str,
) -> str:
    return "".join(
        unified_diff(
            current_markdown.splitlines(keepends=True),
            pending_markdown.splitlines(keepends=True),
            fromfile=current_path,
            tofile=pending_path or current_path,
        )
    )


def runbook_timestamp(metadata: dict) -> str:
    return metadata.get("closed_at") or metadata.get("created_at") or metadata.get("first_signal_at") or ""


def stable_runbook_path(metadata: dict) -> str:
    key = str(metadata.get("incident_type_id") or metadata.get("affected_service") or "runbook")
    slug = re.sub(r"[^A-Za-z0-9_.:-]+", "-", key).strip("-._:")
    return f"{slug or 'runbook'}-runbook.md"


def runbook_title(metadata: dict) -> str:
    key = str(metadata.get("incident_type_id") or metadata.get("affected_service") or "").strip()
    if key:
        return humanize_slug(key)
    title = str(metadata.get("title") or "").strip()
    if title and not title[:4].isdigit():
        return title
    return "Incident Runbook"


def humanize_slug(value: str) -> str:
    words = [word for word in re.split(r"[-_.:]+", value) if word]
    if not words:
        return "Incident Runbook"
    return " ".join(word[:1].upper() + word[1:] for word in words)


def pending_runbook_path(runbook_path: str) -> str:
    if runbook_path.endswith("-runbook.md"):
        return runbook_path[: -len(".md")] + ".pending.md"
    if runbook_path.endswith(".md"):
        return runbook_path[: -len(".md")] + ".pending.md"
    return f"{runbook_path}.pending.md"


def runbook_context_rank(
    target_service: str,
    target_incident_type: str,
    source_service: str,
    source_incident_type: str,
) -> int | None:
    if target_service and source_service == target_service:
        if target_incident_type and source_incident_type == target_incident_type:
            return RUNBOOK_MATCH_EXACT
        return RUNBOOK_MATCH_SERVICE
    return None


def runbook_context_reason(rank: int) -> str:
    if rank == RUNBOOK_MATCH_EXACT:
        return "matched incident type and affected service"
    return "matched affected service"


def format_owner(ownership: Any) -> str:
    if isinstance(ownership, dict):
        team = ownership.get("team", "")
        namespace = ownership.get("namespace", "")
        if team and namespace:
            return f"{team} / {namespace}"
        return team or namespace
    return str(ownership or "")


def render_detection_signals(signals: list[dict], evidence: list[dict[str, str]]) -> str:
    lines: list[str] = []
    for signal in signals:
        lines.append(
            "- "
            + " | ".join(
                item
                for item in [
                    signal.get("observed_at", ""),
                    signal.get("source", ""),
                    signal.get("name", ""),
                    signal.get("url", ""),
                ]
                if item
            )
        )
    for row in evidence:
        evidence_type = row.get("Type", "")
        if evidence_type.lower() in {"metric", "metrics", "prometheus", "grafana", "log", "logs", "trace", "traces", "kubernetes"}:
            lines.append(
                f"- {row.get('Time', '')} | {evidence_type} | {row.get('Reference', '')} | {row.get('Summary', '')}"
            )
    return "\n".join(lines) if lines else "No detection signals were recorded."


def render_preconditions(metadata: dict, resources: list[dict]) -> str:
    lines = [
        f"- Environment `{metadata.get('environment', '')}` is reachable with read access to incident resources.",
        "- Operators have approval to run write commands before remediation.",
    ]
    for resource in resources:
        lines.append(
            f"- `{resource.get('kind', '')}/{resource.get('name', '')}` exists in namespace `{resource.get('namespace', '')}`."
        )
    return "\n".join(lines)


def render_numbered_lines(lines: list[str]) -> str:
    items = [line for line in lines if str(line).strip()]
    if not items:
        return "1. No steps were recorded in the source incident."
    return "\n".join(f"{index}. {item}" for index, item in enumerate(items, start=1))


def render_command_examples(commands: list[str]) -> str:
    if not commands:
        return "No executable command examples were recorded. Commands must be proposed and approved during future recovery."
    blocks: list[str] = [
        "These commands are advisory hints. Do not execute them without the normal approval gates.",
        "",
    ]
    for command in commands:
        blocks.extend(["```sh", strip_inline_code(command), "```", ""])
    return "\n".join(blocks).rstrip()


def choose_runbook_summary(
    metadata: dict,
    body: str,
    decisions: list[dict[str, str]],
    evidence: list[dict[str, str]],
) -> str:
    for row in reversed(decisions):
        rationale = row.get("Rationale", "").strip()
        if rationale:
            return f"Use this runbook when `{metadata.get('affected_service', '')}` shows similar symptoms. Key diagnosis from the source incident: {rationale}"
    for row in reversed(evidence):
        summary = row.get("Summary", "").strip()
        if summary:
            return f"Use this runbook when `{metadata.get('affected_service', '')}` shows similar symptoms. Key evidence from the source incident: {summary}"
    summary = extract_section(body, "Summary")
    return summary or "Use this runbook when the same affected service and signals recur."


def choose_diagnosis_steps(
    timeline: list[dict[str, str]], evidence: list[dict[str, str]]
) -> list[str]:
    steps: list[str] = []
    for row in evidence:
        reference = row.get("Reference", "").strip()
        summary = row.get("Summary", "").strip()
        if reference:
            steps.append(f"Check `{strip_inline_code(reference)}` and confirm: {summary or 'the observed state matches the source incident.'}")
    if steps:
        return steps
    return [
        f"Review the incident timeline entry: {entry['text']}"
        for entry in timeline
        if entry.get("text")
    ][:5]


def choose_recovery_steps(actions: list[dict[str, str]]) -> list[str]:
    steps: list[str] = []
    for row in actions:
        action = row.get("Action", "").strip()
        result = row.get("Result", "").strip()
        command = strip_inline_code(row.get("Command", "").strip())
        if action and command:
            steps.append(f"After approval, run `{command}` to {action}. Expected result: {result or 'service state improves.'}")
        elif action:
            steps.append(f"After approval, perform: {action}. Expected result: {result or 'service state improves.'}")
    return steps


def filter_approved_verified_actions(
    actions: list[dict[str, str]], approvals: list[dict[str, str]]
) -> list[dict[str, str]]:
    if not has_approved_remediation(approvals):
        return []
    return [row for row in actions if action_is_verified(row)]


def has_approved_remediation(approvals: list[dict[str, str]]) -> bool:
    return any((row.get("Decision", "").strip().lower() == "approved") for row in approvals)


def action_is_verified(row: dict[str, str]) -> bool:
    result = row.get("Result", "").strip().lower()
    if not result:
        return False
    rejected_markers = ["proposed", "pending", "failed", "failure", "rejected", "error"]
    return not any(marker in result for marker in rejected_markers)


def choose_verification_steps(
    actions: list[dict[str, str]], evidence: list[dict[str, str]]
) -> list[str]:
    steps = [
        f"Verify evidence `{row.get('Reference', '')}` shows: {row.get('Summary', '')}"
        for row in evidence
        if row.get("Summary")
    ]
    for row in actions:
        result = row.get("Result", "").strip()
        if result:
            steps.append(f"Confirm remediation result remains true: {result}")
    return steps


def choose_command_examples(actions: list[dict[str, str]]) -> list[str]:
    return [
        strip_inline_code(row.get("Command", "").strip())
        for row in actions
        if strip_inline_code(row.get("Command", "").strip())
    ]


def allowed_generated_commands(
    generated_commands: list[str],
    actions: list[dict[str, str]],
    approvals: list[dict[str, str]],
) -> list[str]:
    allowed = set(choose_command_examples(filter_approved_verified_actions(actions, approvals)))
    return [strip_inline_code(command) for command in generated_commands if strip_inline_code(command) in allowed]


def strip_inline_code(value: str) -> str:
    value = value.strip()
    if value.startswith("`") and value.endswith("`"):
        return value[1:-1]
    return value


def extract_section(body: str, section: str) -> str:
    lines = body.splitlines()
    start, end = section_bounds(lines, section)
    return "\n".join(lines[start + 1 : end]).strip()


def parse_timeline_entries(text: str) -> list[dict[str, str]]:
    entries = []
    for line in text.splitlines():
        if not line.startswith("- "):
            continue
        parts = line[2:].split(" | ")
        entries.append(
            {
                "time": parts[0] if len(parts) > 0 else "",
                "role": parts[1] if len(parts) > 1 else "",
                "status": parts[2] if len(parts) > 2 else "",
                "text": " | ".join(parts[3:]) if len(parts) > 3 else "",
            }
        )
    return entries


def parse_markdown_table(text: str) -> list[dict[str, str]]:
    rows = [
        [cell.strip() for cell in line.split("|")[1:-1]]
        for line in text.splitlines()
        if line.startswith("|")
    ]
    if len(rows) < 2:
        return []
    headers = rows[0]
    return [
        {
            header: row[index] if index < len(row) else ""
            for index, header in enumerate(headers)
        }
        for row in rows[2:]
        if any(row)
    ]


def group_evidence(rows: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = {
        "metrics": [],
        "logs": [],
        "traces": [],
        "other": [],
    }
    for row in rows:
        evidence_type = row.get("Type", "").strip().lower()
        group = "other"
        for candidate, aliases in REPORT_EVIDENCE_GROUPS.items():
            if evidence_type in aliases:
                group = candidate
                break
        grouped[group].append(row)
    return grouped


def render_root_cause_analysis(
    decisions: list[dict[str, str]],
    actions: list[dict[str, str]],
    evidence: list[dict[str, str]],
) -> str:
    lines = [
        "### Probable Root Cause",
        "",
        choose_root_cause_line(decisions, evidence),
        "",
        "### Remediation",
        "",
        choose_remediation_line(actions),
        "",
        "### Follow-Up",
        "",
        "- Confirm the incident owner reviews this report and records any corrective actions outside the incident timeline.",
    ]
    return "\n".join(lines)


def choose_root_cause_line(
    decisions: list[dict[str, str]],
    evidence: list[dict[str, str]],
) -> str:
    for row in reversed(decisions):
        rationale = row.get("Rationale", "").strip()
        if rationale:
            return f"- {rationale}"
    for row in reversed(evidence):
        summary = row.get("Summary", "").strip()
        if summary:
            return f"- {summary}"
    return "- Root cause was not explicitly recorded in the incident record."


def choose_remediation_line(actions: list[dict[str, str]]) -> str:
    for row in reversed(actions):
        action = row.get("Action", "").strip()
        result = row.get("Result", "").strip()
        if action and result:
            return f"- {action}: {result}"
        if action:
            return f"- {action}"
    return "- No remediation action was recorded."


def render_decisions_and_actions(
    decisions: list[dict[str, str]],
    actions: list[dict[str, str]],
    approvals: list[dict[str, str]],
) -> str:
    return "\n\n".join(
        [
            "### Decisions\n\n"
            + render_table_rows(
                decisions,
                ["Time", "Role", "Decision", "Rationale", "Outcome"],
                "No decisions were recorded.",
            ),
            "### Actions\n\n"
            + render_table_rows(
                actions,
                ["Time", "Role", "Action", "Command", "Result"],
                "No actions were recorded.",
            ),
            "### Approvals\n\n"
            + render_table_rows(
                approvals,
                [
                    "Requested At",
                    "Requested By",
                    "Action",
                    "Approver",
                    "Decision At",
                    "Decision",
                    "Notes",
                ],
                "No approvals were recorded.",
            ),
        ]
    )


def render_evidence_group(rows: list[dict[str, str]], empty_text: str) -> str:
    return render_table_rows(rows, ["Time", "Role", "Type", "Reference", "Summary"], empty_text)


def render_table_rows(rows: list[dict[str, str]], headers: list[str], empty_text: str) -> str:
    if not rows:
        return empty_text
    table = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        cells = [escape_table_cell(row.get(header, "")) for header in headers]
        table.append("| " + " | ".join(cells) + " |")
    return "\n".join(table)


def render_bullet_lines(lines) -> str:
    items = [line for line in lines if line.strip()]
    if not items:
        return "No timeline entries were recorded."
    return "\n".join(f"- {item}" for item in items)


def escape_table_cell(value: str) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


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
