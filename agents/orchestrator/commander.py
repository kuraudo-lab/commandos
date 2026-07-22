from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import logging
import time
from typing import Any

from agents.orchestrator.detector import match_configured_alerts
from agents.orchestrator.prometheus import PrometheusAlerts, PrometheusError
from agents.orchestrator.records import RecordClient
from agents.orchestrator.recovery import RecoveryExecutionError, RecoveryExecutor


LOGGER = logging.getLogger(__name__)
APPROVAL_ACTION = "operations-remediation-plan"
RESOLVE_APPROVAL_ACTION = "resolve-incident"
COMMANDER_REVIEW_MARKER = "commander-review"
ALTERNATIVE_REQUEST_MARKER = "operations-alternative-request"
EXECUTION_MARKER = "operations-execution-result"
MONITOR_MARKER = "commander-monitor"
DEFAULT_RESOLVE_STABLE_SECONDS = 300.0


@dataclass(frozen=True)
class CommanderResult:
    incident_id: str | None
    processed: bool
    message: str


class CommanderReviewWorkflow:
    def __init__(self, records: RecordClient) -> None:
        self.records = records

    def run_once(self, now: datetime | None = None) -> list[CommanderResult]:
        timestamp = format_timestamp(now or datetime.now(UTC))
        records = [self.records.get_incident(summary["id"]) for summary in self.records.list_active()]
        results = [self._review(record, timestamp) for record in records]
        processed = [result for result in results if result.processed]
        if processed:
            return processed
        return [
            CommanderResult(
                incident_id=None,
                processed=False,
                message="No operations proposals or rejected approvals need commander review.",
            )
        ]

    def _review(self, record: dict[str, Any], timestamp: str) -> CommanderResult:
        incident_id = str(record["id"])
        metadata = record.get("metadata", {})
        markdown = str(record.get("markdown", ""))
        proposal_count = markdown.count("operations-proposal")
        review_count = markdown.count(COMMANDER_REVIEW_MARKER)
        rejected_count = approval_decision_count(markdown, "rejected")
        alternative_count = markdown.count(ALTERNATIVE_REQUEST_MARKER)
        failed_execution_count = operations_failed_execution_count(markdown)

        if metadata.get("status") == "blocked" and rejected_count > alternative_count:
            self.records.append_decision(
                incident_id,
                {
                    "time": timestamp,
                    "role": "incident_commander",
                    "decision": f"Request alternative operations proposal [{ALTERNATIVE_REQUEST_MARKER}]",
                    "rationale": "The human operator rejected the current remediation proposal.",
                    "outcome": "Operations lead must provide an alternative plan.",
                },
            )
            self.records.append_status_update(
                incident_id,
                {
                    "timestamp": timestamp,
                    "role": "incident_commander",
                    "status": "triaging",
                    "message": "Human rejected the proposal; operations lead must propose an alternative.",
                },
            )
            return CommanderResult(
                incident_id=incident_id,
                processed=True,
                message="Requested an alternative operations proposal after human rejection.",
            )

        if metadata.get("status") == "triaging" and failed_execution_count > alternative_count:
            self.records.append_decision(
                incident_id,
                {
                    "time": timestamp,
                    "role": "incident_commander",
                    "decision": f"Request another operations proposal [{ALTERNATIVE_REQUEST_MARKER}]",
                    "rationale": "The previously approved remediation failed during execution.",
                    "outcome": "Operations lead must provide an alternative plan.",
                },
            )
            self.records.append_status_update(
                incident_id,
                {
                    "timestamp": timestamp,
                    "role": "incident_commander",
                    "status": "triaging",
                    "message": "Approved remediation failed; operations lead must propose another plan.",
                },
            )
            return CommanderResult(
                incident_id=incident_id,
                processed=True,
                message="Requested an alternative operations proposal after remediation failure.",
            )

        if metadata.get("status") == "triaging" and proposal_count > review_count:
            self.records.append_decision(
                incident_id,
                {
                    "time": timestamp,
                    "role": "incident_commander",
                    "decision": f"Review operations proposal [{COMMANDER_REVIEW_MARKER}]",
                    "rationale": "Operations lead provided remediation steps and scripts.",
                    "outcome": "Human approval is required before execution.",
                },
            )
            self.records.append_approval(
                incident_id,
                {
                    "requested_at": timestamp,
                    "requested_by": "incident_commander",
                    "action": APPROVAL_ACTION,
                    "approver": "",
                    "decision_at": None,
                    "decision": "pending",
                    "notes": "Review the operations remediation proposal before execution.",
                },
            )
            self.records.append_status_update(
                incident_id,
                {
                    "timestamp": timestamp,
                    "role": "incident_commander",
                    "status": "awaiting_approval",
                    "message": "Incident commander requested human approval for the operations proposal.",
                },
            )
            return CommanderResult(
                incident_id=incident_id,
                processed=True,
                message="Requested human approval for the operations proposal.",
            )

        return CommanderResult(
            incident_id=incident_id,
            processed=False,
            message="No commander review action required.",
        )


class OperationsExecutionWorkflow:
    def __init__(
        self,
        config: dict[str, Any],
        records: RecordClient,
        prometheus: PrometheusAlerts,
        recovery: RecoveryExecutor,
        scrape_wait_seconds: float = 0.0,
        resolve_stable_seconds: float = DEFAULT_RESOLVE_STABLE_SECONDS,
    ) -> None:
        self.config = config
        self.records = records
        self.prometheus = prometheus
        self.recovery = recovery
        self.scrape_wait_seconds = scrape_wait_seconds
        self.resolve_stable_seconds = resolve_stable_seconds

    def run_once(self, now: datetime | None = None) -> list[CommanderResult]:
        checked_at = now or datetime.now(UTC)
        timestamp = format_timestamp(checked_at)
        records = [self.records.get_incident(summary["id"]) for summary in self.records.list_active()]
        results = [self._operate(record, checked_at, timestamp) for record in records]
        processed = [result for result in results if result.processed]
        if processed:
            return processed
        return [
            CommanderResult(
                incident_id=None,
                processed=False,
                message="No approved operations work is ready to execute or monitor.",
            )
        ]

    def _operate(
        self,
        record: dict[str, Any],
        checked_at: datetime,
        timestamp: str,
    ) -> CommanderResult:
        incident_id = str(record["id"])
        metadata = record.get("metadata", {})
        markdown = str(record.get("markdown", ""))
        approved_count = approval_decision_count(markdown, "approved")
        execution_count = markdown.count(EXECUTION_MARKER)
        monitor_count = markdown.count(MONITOR_MARKER)
        if approved_count == 0:
            return CommanderResult(
                incident_id=incident_id,
                processed=False,
                message="No approved operations proposal is available.",
            )

        if metadata.get("status") == "mitigating" and execution_count < approved_count:
            namespace = metadata.get("ownership", {}).get("namespace", "")
            service = metadata.get("affected_service", "")
            incident_type_id = metadata.get("incident_type_id", "")
            try:
                result = self.recovery.execute(incident_type_id, namespace, service)
            except RecoveryExecutionError as exc:
                self.records.append_action(
                    incident_id,
                    {
                        "time": timestamp,
                        "role": "operations_lead",
                        "action": f"Execute approved remediation [{EXECUTION_MARKER}]",
                        "command": "",
                        "result": f"failed: {exc}",
                    },
                )
                self.records.append_status_update(
                    incident_id,
                    {
                        "timestamp": timestamp,
                        "role": "incident_commander",
                        "status": "triaging",
                        "message": "Approved remediation failed; operations lead must propose another plan.",
                    },
                )
                self.records.append_decision(
                    incident_id,
                    {
                        "time": timestamp,
                        "role": "incident_commander",
                        "decision": f"Request another operations proposal [{ALTERNATIVE_REQUEST_MARKER}]",
                        "rationale": f"Approved remediation failed during execution: {exc}",
                        "outcome": "Repeat the operations proposal and approval loop.",
                    },
                )
                return CommanderResult(
                    incident_id=incident_id,
                    processed=True,
                    message="Recovery execution failed; requested another operations proposal.",
                )

            self.records.append_action(
                incident_id,
                {
                    "time": timestamp,
                    "role": "operations_lead",
                    "action": f"Execute approved remediation [{EXECUTION_MARKER}]",
                    "command": "",
                    "result": f"{result.summary} {result.details}".strip(),
                },
            )
            self.records.append_status_update(
                incident_id,
                {
                    "timestamp": timestamp,
                    "role": "operations_lead",
                    "status": "monitoring",
                    "message": "Operations lead returned execution result; incident commander is monitoring Prometheus.",
                },
            )
            return self._monitor(record, timestamp)

        if metadata.get("status") == "monitoring":
            if monitor_count >= execution_count:
                resolve_result = self._maybe_request_resolve_approval(
                    record,
                    checked_at,
                    timestamp,
                )
                if resolve_result.processed:
                    return resolve_result
                return CommanderResult(
                    incident_id=incident_id,
                    processed=False,
                    message="Latest operations execution has already been monitored.",
                )
            return self._monitor(record, timestamp)

        return CommanderResult(
            incident_id=incident_id,
            processed=False,
            message="Incident is not ready for operations execution.",
        )

    def _maybe_request_resolve_approval(
        self,
        record: dict[str, Any],
        checked_at: datetime,
        timestamp: str,
    ) -> CommanderResult:
        incident_id = str(record["id"])
        markdown = str(record.get("markdown", ""))
        if approval_action_count_for(markdown, RESOLVE_APPROVAL_ACTION) > 0:
            return CommanderResult(
                incident_id=incident_id,
                processed=False,
                message="Resolve approval has already been requested.",
            )
        cleared_at = latest_monitor_marker_time(markdown)
        if cleared_at is None:
            return CommanderResult(
                incident_id=incident_id,
                processed=False,
                message="No cleared alert monitor marker is available.",
            )
        stable_seconds = (normalize_datetime(checked_at) - cleared_at).total_seconds()
        if stable_seconds < self.resolve_stable_seconds:
            return CommanderResult(
                incident_id=incident_id,
                processed=False,
                message="Incident is still within the post-clear monitoring window.",
            )
        self.records.append_decision(
            incident_id,
            {
                "time": timestamp,
                "role": "incident_commander",
                "decision": "Request human approval to resolve incident",
                "rationale": (
                    "Configured Prometheus alert stayed cleared for "
                    f"{int(self.resolve_stable_seconds)} seconds."
                ),
                "outcome": "Human approval is required before marking the incident resolved.",
            },
        )
        self.records.append_approval(
            incident_id,
            {
                "requested_at": timestamp,
                "requested_by": "incident_commander",
                "action": RESOLVE_APPROVAL_ACTION,
                "approver": "",
                "decision_at": None,
                "decision": "pending",
                "notes": "Confirm the incident can be resolved after the post-clear monitoring window.",
            },
        )
        self.records.append_status_update(
            incident_id,
            {
                "timestamp": timestamp,
                "role": "incident_commander",
                "status": "awaiting_approval",
                "message": "Incident commander requested human approval to resolve the incident.",
            },
        )
        return CommanderResult(
            incident_id=incident_id,
            processed=True,
            message="Requested human approval to resolve the incident.",
        )

    def _monitor(self, record: dict[str, Any], timestamp: str) -> CommanderResult:
        incident_id = str(record["id"])
        if self.scrape_wait_seconds > 0:
            time.sleep(self.scrape_wait_seconds)
        try:
            firing_alerts = self.prometheus.firing_alerts()
        except PrometheusError as exc:
            LOGGER.error("commander.prometheus.error incident_id=%s error=%s", incident_id, exc)
            self.records.append_status_update(
                incident_id,
                {
                    "timestamp": timestamp,
                    "role": "incident_commander",
                    "status": "monitoring",
                    "message": f"Could not verify Prometheus alert state: {exc}",
                },
            )
            return CommanderResult(
                incident_id=incident_id,
                processed=True,
                message="Prometheus monitoring failed.",
            )

        metadata = record.get("metadata", {})
        incident_type_id = metadata.get("incident_type_id")
        incident_type = incident_type_for(self.config, incident_type_id)
        matches = match_configured_alerts(self.config, firing_alerts)
        still_firing = any(match.incident_type.get("id") == incident_type["id"] for match in matches)
        if still_firing:
            self.records.append_timeline(
                incident_id,
                {
                    "timestamp": timestamp,
                    "role": "incident_commander",
                    "status": "triaging",
                    "text": f"Prometheus alert is still firing after remediation. marker={MONITOR_MARKER}",
                },
            )
            self.records.append_status_update(
                incident_id,
                {
                    "timestamp": timestamp,
                    "role": "incident_commander",
                    "status": "triaging",
                    "message": "Alert is still firing after the next scrape; operations lead must propose another plan.",
                },
            )
            self.records.append_decision(
                incident_id,
                {
                    "time": timestamp,
                    "role": "incident_commander",
                    "decision": f"Request another operations proposal [{ALTERNATIVE_REQUEST_MARKER}]",
                    "rationale": "Prometheus still reports the configured alert as firing after remediation.",
                    "outcome": "Repeat the operations proposal and approval loop.",
                },
            )
            return CommanderResult(
                incident_id=incident_id,
                processed=True,
                message="Alert is still firing; requested another operations proposal.",
            )

        self.records.append_timeline(
            incident_id,
            {
                "timestamp": timestamp,
                "role": "incident_commander",
                "status": "monitoring",
                "text": f"Prometheus alert cleared after remediation. marker={MONITOR_MARKER}",
            },
        )
        self.records.append_status_update(
            incident_id,
            {
                "timestamp": timestamp,
                "role": "incident_commander",
                "status": "monitoring",
                "message": "Configured Prometheus alert cleared after remediation.",
            },
        )
        return CommanderResult(
            incident_id=incident_id,
            processed=True,
            message="Configured Prometheus alert cleared.",
        )


def approval_action_count(markdown: str) -> int:
    return approval_action_count_for(markdown, APPROVAL_ACTION)


def approval_action_count_for(markdown: str, action: str) -> int:
    return sum(1 for row in parse_table(markdown, "Approvals") if row.get("Action") == action)


def approval_decision_count(markdown: str, decision: str) -> int:
    return sum(
        1
        for row in parse_table(markdown, "Approvals")
        if row.get("Action") == APPROVAL_ACTION
        and row.get("Decision", "").lower() == decision
    )


def operations_failed_execution_count(markdown: str) -> int:
    return sum(
        1
        for row in parse_table(markdown, "Actions")
        if EXECUTION_MARKER in row.get("Action", "")
        and row.get("Result", "").lower().startswith("failed:")
    )


def latest_monitor_marker_time(markdown: str) -> datetime | None:
    timestamps: list[datetime] = []
    for line in markdown_section(markdown, "Timeline").splitlines():
        if MONITOR_MARKER not in line:
            continue
        parts = line.removeprefix("- ").split(" | ")
        if len(parts) < 4:
            continue
        if "alert cleared" not in parts[3].lower():
            continue
        parsed = parse_timestamp(parts[0])
        if parsed is not None:
            timestamps.append(parsed)
    return max(timestamps) if timestamps else None


def parse_table(markdown: str, section_title: str) -> list[dict[str, str]]:
    section = markdown_section(markdown, section_title)
    rows = [
        [cell.strip() for cell in line.split("|")[1:-1]]
        for line in section.splitlines()
        if line.startswith("|")
    ]
    if len(rows) < 2:
        return []
    headers = rows[0]
    return [
        {header: row[index] if index < len(row) else "" for index, header in enumerate(headers)}
        for row in rows[2:]
        if any(row)
    ]


def markdown_section(markdown: str, section_title: str) -> str:
    lines = markdown.splitlines()
    try:
        start = lines.index(f"## {section_title}") + 1
    except ValueError:
        return ""
    end = len(lines)
    for index in range(start, len(lines)):
        if lines[index].startswith("## "):
            end = index
            break
    return "\n".join(lines[start:end]).strip()


def incident_type_for(config: dict[str, Any], incident_type_id: Any) -> dict[str, Any]:
    for incident_type in config.get("incident_types", []):
        if incident_type.get("id") == incident_type_id:
            return incident_type
    raise ValueError(f"unknown incident type: {incident_type_id}")


def format_timestamp(value: datetime) -> str:
    return normalize_datetime(value).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_timestamp(value: str) -> datetime | None:
    try:
        return normalize_datetime(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return None


def normalize_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
