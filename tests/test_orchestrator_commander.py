from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from agents.orchestrator.commander import (
    APPROVAL_ACTION,
    RESOLVE_APPROVAL_ACTION,
    CommanderReviewWorkflow,
    OperationsExecutionWorkflow,
)
from agents.orchestrator.recovery import RecoveryResult
from agents.orchestrator.recovery import RecoveryExecutionError


def make_config() -> dict[str, Any]:
    return {
        "environment": {
            "name": "local",
            "kubernetes": {"namespaces": {"applications": "otel-demo"}},
        },
        "incident_types": [
            {
                "id": "frontend-service-selector-invalid",
                "signals": [{"source": "prometheus", "name": "FrontendProxyUnreachable"}],
                "resources": [],
                "ownership": {"namespace_ref": "applications", "team": "demo-platform"},
            }
        ],
    }


class FakeRecordClient:
    def __init__(self, records: list[dict[str, Any]]) -> None:
        self.records = {record["id"]: record for record in records}
        self.timeline_appends: list[tuple[str, dict[str, Any]]] = []
        self.status_appends: list[tuple[str, dict[str, Any]]] = []
        self.decision_appends: list[tuple[str, dict[str, Any]]] = []
        self.action_appends: list[tuple[str, dict[str, Any]]] = []
        self.approval_appends: list[tuple[str, dict[str, Any]]] = []

    def list_active(self) -> list[dict[str, Any]]:
        return [
            {"id": record["id"], "status": record["metadata"]["status"]}
            for record in self.records.values()
            if record["metadata"]["status"] != "closed"
        ]

    def get_incident(self, incident_id: str) -> dict[str, Any]:
        return self.records[incident_id]

    def create_incident(self, payload: dict[str, Any]) -> dict[str, Any]:
        raise AssertionError("commander should not create incidents")

    def append_timeline(self, incident_id: str, payload: dict[str, Any]) -> None:
        self.timeline_appends.append((incident_id, payload))
        self.records[incident_id]["markdown"] += (
            f"\n- {payload['timestamp']} | {payload['role']} | "
            f"{payload['status']} | {payload['text']}"
        )

    def append_status_update(self, incident_id: str, payload: dict[str, Any]) -> None:
        self.status_appends.append((incident_id, payload))
        self.records[incident_id]["metadata"]["status"] = payload["status"]
        self.records[incident_id]["markdown"] += (
            f"\n- {payload['timestamp']} | {payload['role']} | "
            f"{payload['status']} | {payload['message']}"
        )

    def append_decision(self, incident_id: str, payload: dict[str, Any]) -> None:
        self.decision_appends.append((incident_id, payload))
        self.records[incident_id]["markdown"] += (
            f"\n| {payload['time']} | {payload['role']} | {payload['decision']} | "
            f"{payload['rationale']} | {payload['outcome']} |"
        )

    def append_action(self, incident_id: str, payload: dict[str, Any]) -> None:
        self.action_appends.append((incident_id, payload))
        self.records[incident_id]["markdown"] += (
            f"\n| {payload['time']} | {payload['role']} | {payload['action']} | "
            f"{payload['command']} | {payload['result']} |"
        )

    def append_approval(self, incident_id: str, payload: dict[str, Any]) -> None:
        self.approval_appends.append((incident_id, payload))
        decision_at = payload["decision_at"] or ""
        self.records[incident_id]["markdown"] += (
            f"\n| {payload['requested_at']} | {payload['requested_by']} | "
            f"{payload['action']} | {payload['approver']} | {decision_at} | "
            f"{payload['decision']} | {payload['notes']} |"
        )

    def append_evidence(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("commander test does not expect evidence writes")


class FakePrometheus:
    def __init__(self, alerts: list[dict[str, Any]]) -> None:
        self.alerts = alerts

    def firing_alerts(self) -> list[dict[str, Any]]:
        return self.alerts


class FakeRecovery:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []

    def execute(self, incident_type_id: str, namespace: str, service: str) -> RecoveryResult:
        self.calls.append((incident_type_id, namespace, service))
        return RecoveryResult(
            success=True,
            summary="Internal recovery adapter restored the selector.",
            details="service/frontend-proxy patched",
        )


class FailingRecovery:
    def execute(self, incident_type_id: str, namespace: str, service: str) -> RecoveryResult:
        raise RecoveryExecutionError("no recovery adapter is configured for test-incident")


def record(status: str, markdown: str) -> dict[str, Any]:
    return {
        "id": "incident-1",
        "metadata": {
            "status": status,
            "incident_type_id": "frontend-service-selector-invalid",
            "ownership": {"namespace": "otel-demo"},
            "affected_service": "frontend-proxy",
        },
        "markdown": markdown,
    }


def proposal_markdown() -> str:
    return """
## Decisions

| Time | Role | Decision | Rationale | Outcome |
| --- | --- | --- | --- | --- |
| 2026-07-18T01:00:00Z | operations_lead | Propose structured fix plan to incident commander [operations-proposal] | selector drift | Awaiting commander decision. |

## Approvals

| Requested At | Requested By | Action | Approver | Decision At | Decision | Notes |
| --- | --- | --- | --- | --- | --- | --- |
"""


def approval_markdown(decision: str) -> str:
    return (
        proposal_markdown()
        + f"| 2026-07-18T01:01:00Z | incident_commander | {APPROVAL_ACTION} | human_operator | 2026-07-18T01:02:00Z | {decision} | UI decision. |\n"
    )


def pending_and_rejected_markdown() -> str:
    return (
        proposal_markdown()
        + f"| 2026-07-18T01:01:00Z | incident_commander | {APPROVAL_ACTION} |  |  | pending | Review before execution. |\n"
        + f"| 2026-07-18T01:02:00Z | incident_commander | {APPROVAL_ACTION} | human_operator | 2026-07-18T01:03:00Z | rejected | UI decision. |\n"
    )


def second_proposal_after_rejection_markdown() -> str:
    return (
        pending_and_rejected_markdown()
        + "| 2026-07-18T01:04:00Z | incident_commander | Request alternative operations proposal [operations-alternative-request] | rejected | retry |\n"
        + "| 2026-07-18T01:05:00Z | operations_lead | Propose structured fix plan to incident commander [operations-proposal] | alternative selector patch | Awaiting commander decision. |\n"
    )


def failed_execution_markdown() -> str:
    return (
        approval_markdown("approved")
        + "\n## Actions\n\n"
        + "| Time | Role | Action | Command | Result |\n"
        + "| --- | --- | --- | --- | --- |\n"
        + "| 2026-07-18T01:03:00Z | operations_lead | Execute approved remediation [operations-execution-result] |  | failed: no recovery adapter is configured for feature-flag-config-invalid |\n"
    )


def executed_and_monitored_markdown() -> str:
    return (
        approval_markdown("approved")
        + "| 2026-07-18T01:03:00Z | operations_lead | Execute approved remediation [operations-execution-result] |  | patched |\n"
        + "\n## Timeline\n\n"
        + "- 2026-07-18T01:04:00Z | incident_commander | monitoring | Prometheus alert cleared after remediation. marker=commander-monitor\n"
    )


def frontend_alert() -> dict[str, Any]:
    return {
        "state": "firing",
        "labels": {"alertname": "FrontendProxyUnreachable"},
        "annotations": {},
    }


def test_commander_review_requests_human_approval_for_operations_proposal() -> None:
    records = FakeRecordClient([record("triaging", proposal_markdown())])
    workflow = CommanderReviewWorkflow(records)

    results = workflow.run_once(datetime(2026, 7, 18, 1, 3, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert records.decision_appends[0][1]["role"] == "incident_commander"
    assert "commander-review" in records.decision_appends[0][1]["decision"]
    assert records.approval_appends[0][1]["action"] == APPROVAL_ACTION
    assert records.approval_appends[0][1]["decision"] == "pending"
    assert records.status_appends[0][1]["status"] == "awaiting_approval"


def test_commander_review_reject_path_requests_alternative_proposal() -> None:
    records = FakeRecordClient([record("blocked", approval_markdown("rejected"))])
    workflow = CommanderReviewWorkflow(records)

    results = workflow.run_once(datetime(2026, 7, 18, 1, 3, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert "operations-alternative-request" in records.decision_appends[0][1]["decision"]
    assert records.status_appends[0][1]["status"] == "triaging"


def test_commander_review_requests_approval_for_alternative_proposal_after_rejection() -> None:
    records = FakeRecordClient([record("triaging", second_proposal_after_rejection_markdown())])
    workflow = CommanderReviewWorkflow(records)

    results = workflow.run_once(datetime(2026, 7, 18, 1, 6, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert "commander-review" in records.decision_appends[0][1]["decision"]
    assert records.approval_appends[0][1]["decision"] == "pending"
    assert records.status_appends[0][1]["status"] == "awaiting_approval"


def test_commander_review_requests_alternative_proposal_for_existing_failed_execution() -> None:
    records = FakeRecordClient([record("triaging", failed_execution_markdown())])
    workflow = CommanderReviewWorkflow(records)

    results = workflow.run_once(datetime(2026, 7, 18, 1, 4, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert "operations-alternative-request" in records.decision_appends[0][1]["decision"]
    assert records.status_appends[0][1]["status"] == "triaging"


def test_operations_executes_approved_plan_and_marks_alert_cleared() -> None:
    records = FakeRecordClient([record("mitigating", approval_markdown("approved"))])
    recovery = FakeRecovery()
    workflow = OperationsExecutionWorkflow(
        config=make_config(),
        records=records,
        prometheus=FakePrometheus([]),
        recovery=recovery,
    )

    results = workflow.run_once(datetime(2026, 7, 18, 1, 3, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert recovery.calls == [
        ("frontend-service-selector-invalid", "otel-demo", "frontend-proxy")
    ]
    assert "operations-execution-result" in records.action_appends[0][1]["action"]
    assert records.action_appends[0][1]["command"] == ""
    assert "Internal recovery adapter restored" in records.action_appends[0][1]["result"]
    assert records.status_appends[-1][1]["status"] == "monitoring"
    assert "alert cleared" in records.status_appends[-1][1]["message"].lower()


def test_operations_repeats_loop_when_alert_still_firing() -> None:
    records = FakeRecordClient([record("mitigating", approval_markdown("approved"))])
    workflow = OperationsExecutionWorkflow(
        config=make_config(),
        records=records,
        prometheus=FakePrometheus([frontend_alert()]),
        recovery=FakeRecovery(),
    )

    results = workflow.run_once(datetime(2026, 7, 18, 1, 3, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert records.status_appends[-1][1]["status"] == "triaging"
    assert "operations-alternative-request" in records.decision_appends[-1][1]["decision"]


def test_operations_requests_alternative_proposal_when_recovery_execution_fails() -> None:
    records = FakeRecordClient([record("mitigating", approval_markdown("approved"))])
    workflow = OperationsExecutionWorkflow(
        config=make_config(),
        records=records,
        prometheus=FakePrometheus([]),
        recovery=FailingRecovery(),
    )

    results = workflow.run_once(datetime(2026, 7, 18, 1, 3, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert records.status_appends[-1][1]["status"] == "triaging"
    assert "operations-alternative-request" in records.decision_appends[-1][1]["decision"]
    assert "Approved remediation failed" in records.status_appends[-1][1]["message"]


def test_operations_does_not_duplicate_monitoring_result() -> None:
    records = FakeRecordClient([record("monitoring", executed_and_monitored_markdown())])
    workflow = OperationsExecutionWorkflow(
        config=make_config(),
        records=records,
        prometheus=FakePrometheus([]),
        recovery=FakeRecovery(),
    )

    results = workflow.run_once(datetime(2026, 7, 18, 1, 5, 0, tzinfo=UTC))

    assert results[0].processed is False
    assert records.timeline_appends == []
    assert records.status_appends == []


def test_operations_waits_before_requesting_resolve_approval() -> None:
    records = FakeRecordClient([record("monitoring", executed_and_monitored_markdown())])
    workflow = OperationsExecutionWorkflow(
        config=make_config(),
        records=records,
        prometheus=FakePrometheus([]),
        recovery=FakeRecovery(),
    )

    results = workflow.run_once(datetime(2026, 7, 18, 1, 8, 59, tzinfo=UTC))

    assert results[0].processed is False
    assert records.approval_appends == []
    assert records.status_appends == []


def test_operations_requests_resolve_approval_after_monitoring_window() -> None:
    records = FakeRecordClient([record("monitoring", executed_and_monitored_markdown())])
    workflow = OperationsExecutionWorkflow(
        config=make_config(),
        records=records,
        prometheus=FakePrometheus([]),
        recovery=FakeRecovery(),
    )

    results = workflow.run_once(datetime(2026, 7, 18, 1, 9, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert records.approval_appends[0][1]["action"] == RESOLVE_APPROVAL_ACTION
    assert records.approval_appends[0][1]["decision"] == "pending"
    assert records.status_appends[0][1]["status"] == "awaiting_approval"
