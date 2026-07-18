from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import logging
from typing import Any

from agents.orchestrator.llm import CommunicationsAdvisor, PublicStatusUpdate
from agents.orchestrator.records import RecordClient


LOGGER = logging.getLogger(__name__)
COMMUNICATIONS_ROLE = "communications_lead"
PUBLIC_STATUS_MARKER_PREFIX = "public-status"


@dataclass(frozen=True)
class CommunicationsResult:
    incident_id: str | None
    processed: bool
    message: str


class CommunicationsWorkflow:
    def __init__(
        self,
        records: RecordClient,
        advisor: CommunicationsAdvisor,
    ) -> None:
        self.records = records
        self.advisor = advisor

    def run_once(self, now: datetime | None = None) -> list[CommunicationsResult]:
        timestamp = format_timestamp(now or datetime.now(UTC))
        records = [self.records.get_incident(summary["id"]) for summary in self.records.list_all()]
        results = [self._draft_update(record, timestamp) for record in records]
        processed = [result for result in results if result.processed]
        if processed:
            return processed
        return [
            CommunicationsResult(
                incident_id=None,
                processed=False,
                message="No public status updates are ready.",
            )
        ]

    def _draft_update(self, record: dict[str, Any], timestamp: str) -> CommunicationsResult:
        incident_id = str(record["id"])
        event = next_public_event(record)
        if event is None:
            return CommunicationsResult(
                incident_id=incident_id,
                processed=False,
                message="Incident is not ready for a public status update.",
            )
        markdown = str(record.get("markdown", ""))
        marker = public_status_marker(event.key)
        if marker in markdown:
            return CommunicationsResult(
                incident_id=incident_id,
                processed=False,
                message=f"Public status update already exists for event {event.key}.",
            )

        update = self.advisor.draft_public_update(
            build_prompt_payload(record=record, event=event)
        )
        self.records.append_communication(
            incident_id,
            {
                "time": timestamp,
                "role": COMMUNICATIONS_ROLE,
                "audience": "public",
                "message": format_public_update(update, marker),
            },
        )
        LOGGER.info(
            "communications.public_update.record incident_id=%s event=%s stage=%s status=%s confidence=%s",
            incident_id,
            event.key,
            event.stage,
            update.status,
            update.confidence,
        )
        return CommunicationsResult(
            incident_id=incident_id,
            processed=True,
            message=f"Drafted public status update for event {event.key}.",
        )


@dataclass(frozen=True)
class PublicStatusEvent:
    key: str
    stage: str
    observed_at: str
    source_status: str
    public_fact: str


def next_public_event(record: dict[str, Any]) -> PublicStatusEvent | None:
    markdown = str(record.get("markdown", ""))
    for event in public_events_for(record):
        if public_status_marker(event.key) not in markdown:
            return event
    return None


def public_events_for(record: dict[str, Any]) -> list[PublicStatusEvent]:
    events: list[PublicStatusEvent] = []
    for item in parse_timeline(str(record.get("markdown", ""))):
        event = public_event_from_timeline(item)
        if event is not None and event.key not in {existing.key for existing in events}:
            events.append(event)
    fallback = current_status_event_for(record)
    if fallback is not None and fallback.key not in {event.key for event in events}:
        events.append(fallback)
    return events


def public_event_from_timeline(item: dict[str, str]) -> PublicStatusEvent | None:
    status = item["status"]
    text = item["text"].lower()
    if status == "triggered":
        return PublicStatusEvent(
            key="triggered",
            stage="investigating",
            observed_at=item["time"],
            source_status=status,
            public_fact="Incident response has been triggered and investigation is underway.",
        )
    if status == "awaiting_approval" and "resolve" not in text:
        return PublicStatusEvent(
            key="remediation-review",
            stage="identified",
            observed_at=item["time"],
            source_status=status,
            public_fact="The issue has been identified and a mitigation is being prepared.",
        )
    if status == "mitigating":
        return PublicStatusEvent(
            key="remediation-approved",
            stage="identified",
            observed_at=item["time"],
            source_status=status,
            public_fact="A mitigation has been approved and work is in progress.",
        )
    if status == "monitoring":
        return PublicStatusEvent(
            key="monitoring",
            stage="monitoring",
            observed_at=item["time"],
            source_status=status,
            public_fact="A mitigation has been applied and recovery is being monitored.",
        )
    if status == "resolved":
        return PublicStatusEvent(
            key="resolved",
            stage="resolved",
            observed_at=item["time"],
            source_status=status,
            public_fact="The incident has been resolved.",
        )
    return None


def current_status_event_for(record: dict[str, Any]) -> PublicStatusEvent | None:
    status = str(record.get("metadata", {}).get("status", ""))
    markdown = str(record.get("markdown", ""))
    observed_at = str(record.get("metadata", {}).get("created_at", ""))
    if status == "triggered":
        return PublicStatusEvent(
            key="triggered",
            stage="investigating",
            observed_at=observed_at,
            source_status=status,
            public_fact="Incident response has been triggered and investigation is underway.",
        )
    if status == "mitigating":
        return PublicStatusEvent(
            key="remediation-approved",
            stage="identified",
            observed_at=observed_at,
            source_status=status,
            public_fact="A mitigation has been approved and work is in progress.",
        )
    if status == "awaiting_approval" and "resolve-incident" not in markdown:
        return PublicStatusEvent(
            key="remediation-review",
            stage="identified",
            observed_at=observed_at,
            source_status=status,
            public_fact="The issue has been identified and a mitigation is being prepared.",
        )
    if status == "monitoring" or "resolve-incident" in markdown:
        return PublicStatusEvent(
            key="monitoring",
            stage="monitoring",
            observed_at=observed_at,
            source_status=status,
            public_fact="A mitigation has been applied and recovery is being monitored.",
        )
    if status == "resolved":
        return PublicStatusEvent(
            key="resolved",
            stage="resolved",
            observed_at=str(record.get("metadata", {}).get("closed_at") or observed_at),
            source_status=status,
            public_fact="The incident has been resolved.",
        )
    return None


def build_prompt_payload(record: dict[str, Any], event: PublicStatusEvent) -> dict[str, Any]:
    metadata = record.get("metadata", {})
    return {
        "workflow_contract": {
            "current_actor": COMMUNICATIONS_ROLE,
            "current_task": "draft_public_safe_status_update",
            "publication_target": "local_public_status_page",
            "must_not_expose_internal_details": True,
            "must_not_send_external_messages": True,
        },
        "public_update_stage": event.stage,
        "public_update_event": {
            "key": event.key,
            "observed_at": event.observed_at,
            "source_status": event.source_status,
            "public_fact": event.public_fact,
        },
        "incident": {
            "id": record["id"],
            "public_metadata": {
                "title": metadata.get("title"),
                "status": metadata.get("status"),
                "severity": metadata.get("severity"),
                "affected_service": metadata.get("affected_service"),
                "environment": metadata.get("environment"),
                "created_at": metadata.get("created_at"),
                "closed_at": metadata.get("closed_at"),
            },
            "markdown": record.get("markdown", ""),
        },
        "public_safety_rules": {
            "allowed_audience": "general users",
            "do_not_include": [
                "Kubernetes object names",
                "internal commands",
                "recovery scripts",
                "approval details",
                "alert names",
                "LLM reasoning",
            ],
        },
    }


def format_public_update(update: PublicStatusUpdate, marker: str) -> str:
    components = ", ".join(update.components) if update.components else "Affected service"
    return (
        f"[{marker}] status={update.status}; components={components}; "
        f"impact={update.impact}; message={update.message}; confidence={update.confidence}"
    )


def public_status_marker(stage: str) -> str:
    return f"{PUBLIC_STATUS_MARKER_PREFIX}:{stage}"


def parse_timeline(markdown: str) -> list[dict[str, str]]:
    section = markdown_section(markdown, "Timeline")
    items: list[dict[str, str]] = []
    for line in section.splitlines():
        if not line.startswith("- "):
            continue
        parts = line[2:].split(" | ")
        if len(parts) < 4:
            continue
        items.append(
            {
                "time": parts[0],
                "role": parts[1],
                "status": parts[2],
                "text": " | ".join(parts[3:]),
            }
        )
    return items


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


def format_timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
