from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from agents.orchestrator.communications import CommunicationsWorkflow
from agents.orchestrator.llm import PublicStatusUpdate, parse_public_status_update


class FakeRecordClient:
    def __init__(self, records: list[dict[str, Any]]) -> None:
        self.records = {record["id"]: record for record in records}
        self.communication_appends: list[tuple[str, dict[str, Any]]] = []

    def list_active(self) -> list[dict[str, Any]]:
        return [
            {"id": record["id"], "status": record["metadata"]["status"]}
            for record in self.records.values()
            if record["metadata"]["status"] not in {"closed", "resolved"}
        ]

    def list_all(self) -> list[dict[str, Any]]:
        return [
            {"id": record["id"], "status": record["metadata"]["status"]}
            for record in self.records.values()
        ]

    def get_incident(self, incident_id: str) -> dict[str, Any]:
        return self.records[incident_id]

    def create_incident(self, payload: dict[str, Any]) -> dict[str, Any]:
        raise AssertionError("communications should not create incidents")

    def append_timeline(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("communications should not append timeline")

    def append_status_update(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("communications should not append status")

    def append_decision(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("communications should not append decisions")

    def append_action(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("communications should not append actions")

    def append_approval(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("communications should not append approvals")

    def append_evidence(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("communications should not append evidence")

    def append_communication(self, incident_id: str, payload: dict[str, Any]) -> None:
        self.communication_appends.append((incident_id, payload))
        self.records[incident_id]["markdown"] += (
            f"\n| {payload['time']} | {payload['role']} | "
            f"{payload['audience']} | {payload['message']} |"
        )


class FakeAdvisor:
    def __init__(self) -> None:
        self.prompt_payloads: list[dict[str, Any]] = []

    def draft_public_update(self, prompt_payload: dict[str, Any]) -> PublicStatusUpdate:
        self.prompt_payloads.append(prompt_payload)
        return PublicStatusUpdate(
            status="investigating",
            impact="Some users may have trouble accessing the frontend.",
            message="We are investigating an issue affecting frontend access.",
            components=["Frontend"],
            confidence="high",
        )


def record(status: str, markdown: str = "") -> dict[str, Any]:
    return {
        "id": "incident-1",
        "metadata": {
            "status": status,
            "title": "Frontend access issue",
            "severity": "sev2",
            "affected_service": "frontend-proxy",
            "environment": "local",
            "created_at": "2026-07-18T01:00:00Z",
            "closed_at": None,
        },
        "markdown": markdown,
    }


def test_communications_lead_drafts_public_safe_update() -> None:
    records = FakeRecordClient([record("triggered")])
    advisor = FakeAdvisor()
    workflow = CommunicationsWorkflow(records=records, advisor=advisor)

    results = workflow.run_once(datetime(2026, 7, 18, 1, 1, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert advisor.prompt_payloads[0]["workflow_contract"]["current_actor"] == "communications_lead"
    assert advisor.prompt_payloads[0]["public_update_stage"] == "investigating"
    append = records.communication_appends[0][1]
    assert append["role"] == "communications_lead"
    assert append["audience"] == "public"
    assert "[public-status:triggered]" in append["message"]
    assert "We are investigating" in append["message"]


def test_communications_lead_does_not_duplicate_event_update() -> None:
    records = FakeRecordClient([record("triggered", markdown="[public-status:triggered]")])
    workflow = CommunicationsWorkflow(records=records, advisor=FakeAdvisor())

    results = workflow.run_once(datetime(2026, 7, 18, 1, 1, 0, tzinfo=UTC))

    assert results[0].processed is False
    assert records.communication_appends == []


def test_communications_lead_treats_operations_approval_pending_as_identified() -> None:
    records = FakeRecordClient(
        [
            record(
                "awaiting_approval",
                markdown="| 2026-07-18T01:01:00Z | incident_commander | operations-remediation-plan |  |  | pending | Review before execution. |",
            )
        ]
    )
    advisor = FakeAdvisor()
    workflow = CommunicationsWorkflow(records=records, advisor=advisor)

    results = workflow.run_once(datetime(2026, 7, 18, 1, 2, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert advisor.prompt_payloads[0]["public_update_stage"] == "identified"
    assert "[public-status:remediation-review]" in records.communication_appends[0][1]["message"]


def test_communications_lead_treats_resolve_approval_pending_as_monitoring() -> None:
    records = FakeRecordClient(
        [
            record(
                "awaiting_approval",
                markdown="| 2026-07-18T01:01:00Z | incident_commander | resolve-incident |  |  | pending | Review before resolve. |",
            )
        ]
    )
    advisor = FakeAdvisor()
    workflow = CommunicationsWorkflow(records=records, advisor=advisor)

    results = workflow.run_once(datetime(2026, 7, 18, 1, 2, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert advisor.prompt_payloads[0]["public_update_stage"] == "monitoring"
    assert "[public-status:monitoring]" in records.communication_appends[0][1]["message"]


def test_communications_lead_publishes_each_major_status_change() -> None:
    records = FakeRecordClient(
        [
            record(
                "monitoring",
                markdown=(
                    "## Timeline\n\n"
                    "- 2026-07-18T01:00:00Z | incident_commander | triggered | Human approved incident response.\n"
                    "- 2026-07-18T01:02:00Z | incident_commander | awaiting_approval | Incident commander requested human approval for the operations proposal.\n"
                    "- 2026-07-18T01:03:00Z | incident_commander | mitigating | Assigned approved remediation to operations_lead for execution.\n"
                    "- 2026-07-18T01:04:00Z | operations_lead | monitoring | Operations lead returned execution result; incident commander is monitoring Prometheus.\n"
                    "[public-status:triggered] [public-status:remediation-review]"
                ),
            )
        ]
    )
    advisor = FakeAdvisor()
    workflow = CommunicationsWorkflow(records=records, advisor=advisor)

    results = workflow.run_once(datetime(2026, 7, 18, 1, 5, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert advisor.prompt_payloads[0]["public_update_event"]["key"] == "remediation-approved"
    assert advisor.prompt_payloads[0]["public_update_stage"] == "identified"
    assert "[public-status:remediation-approved]" in records.communication_appends[0][1]["message"]


def test_communications_lead_publishes_resolved_even_after_incident_leaves_active_list() -> None:
    records = FakeRecordClient(
        [
            record(
                "resolved",
                markdown=(
                    "## Timeline\n\n"
                    "- 2026-07-18T01:10:00Z | incident_commander | resolved | Human approved resolving the incident.\n"
                    "[public-status:triggered] [public-status:remediation-review] "
                    "[public-status:remediation-approved] [public-status:monitoring]"
                ),
            )
        ]
    )
    advisor = FakeAdvisor()
    workflow = CommunicationsWorkflow(records=records, advisor=advisor)

    results = workflow.run_once(datetime(2026, 7, 18, 1, 11, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert advisor.prompt_payloads[0]["public_update_stage"] == "resolved"
    assert "[public-status:resolved]" in records.communication_appends[0][1]["message"]


def test_parse_public_status_update() -> None:
    update = parse_public_status_update(
        """
        {
          "status": "monitoring",
          "impact": "Frontend access is recovering.",
          "message": "A mitigation has been applied and we are monitoring recovery.",
          "components": ["Frontend"],
          "confidence": "medium"
        }
        """
    )

    assert update.status == "monitoring"
    assert update.components == ["Frontend"]
    assert update.confidence == "medium"
