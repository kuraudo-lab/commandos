from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from agents.orchestrator.investigation import InvestigationWorkflow
from agents.orchestrator.llm import (
    InvestigationProposal,
    ScriptProposal,
    parse_investigation_proposal,
)


def make_config() -> dict[str, Any]:
    return {
        "environment": {
            "name": "local",
            "kubernetes": {
                "namespaces": {
                    "applications": "otel-demo",
                },
            },
        },
        "execution_policy": {"write_commands": []},
        "incident_types": [
            {
                "id": "frontend-service-selector-invalid",
                "title": "Frontend proxy Service has no endpoints",
                "severity": "sev2",
                "affected_service": "frontend-proxy",
                "ownership": {
                    "team": "demo-platform",
                    "namespace_ref": "applications",
                },
                "resources": [
                    {
                        "namespace_ref": "applications",
                        "kind": "Service",
                        "name": "frontend-proxy",
                    },
                    {
                        "namespace_ref": "applications",
                        "kind": "Endpoints",
                        "name": "frontend-proxy",
                    },
                ],
                "default_roles": {
                    "commander": "incident_commander",
                    "investigation": "operations_lead",
                    "operations": "operations_lead",
                    "communications": "communications_lead",
                },
            }
        ],
    }


class FakeRecordClient:
    def __init__(
        self,
        records: list[dict[str, Any]],
        runbook_context: dict[str, list[dict[str, Any]]] | None = None,
    ) -> None:
        self.records = {record["id"]: record for record in records}
        self.runbook_context = runbook_context or {}
        self.timeline_appends: list[tuple[str, dict[str, Any]]] = []
        self.status_appends: list[tuple[str, dict[str, Any]]] = []
        self.decision_appends: list[tuple[str, dict[str, Any]]] = []
        self.action_appends: list[tuple[str, dict[str, Any]]] = []
        self.evidence_appends: list[tuple[str, dict[str, Any]]] = []

    def list_active(self) -> list[dict[str, Any]]:
        return [
            {
                "id": record["id"],
                "status": record["metadata"]["status"],
            }
            for record in self.records.values()
            if record["metadata"]["status"] != "closed"
        ]

    def get_incident(self, incident_id: str) -> dict[str, Any]:
        return self.records[incident_id]

    def get_runbook_context(self, incident_id: str) -> dict[str, Any]:
        return {
            "incident_id": incident_id,
            "runbooks": self.runbook_context.get(incident_id, []),
        }

    def create_incident(self, payload: dict[str, Any]) -> dict[str, Any]:
        raise AssertionError("investigation should not create incidents")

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

    def append_evidence(self, incident_id: str, payload: dict[str, Any]) -> None:
        self.evidence_appends.append((incident_id, payload))
        self.records[incident_id]["markdown"] += (
            f"\n| {payload['time']} | {payload['role']} | {payload['type']} | "
            f"{payload['reference']} | {payload['summary']} |"
        )


class FakeKubernetesReader:
    def get_json(self, kind: str, namespace: str, name: str) -> dict[str, Any]:
        if kind == "Service":
            return {
                "kind": "Service",
                "metadata": {"namespace": namespace, "name": name},
                "spec": {"selector": {"app.kubernetes.io/name": "wrong-service"}},
            }
        return {
            "kind": "Endpoints",
            "metadata": {"namespace": namespace, "name": name},
            "subsets": [],
        }


class FakeAdvisor:
    def __init__(self) -> None:
        self.prompt_payloads: list[dict[str, Any]] = []

    def propose(self, prompt_payload: dict[str, Any]) -> InvestigationProposal:
        self.prompt_payloads.append(prompt_payload)
        return InvestigationProposal(
            confidence="high",
            likely_cause="frontend-proxy Service selector does not match frontend pods",
            rationale="The Service selector points at the wrong app label and Endpoints has zero addresses.",
            proposed_fix="Recover the frontend proxy Service selector",
            candidate_command_id=None,
            steps=[
                "Confirm the frontend-proxy Service selector is invalid.",
                "Prepare a Kubernetes Service selector patch for commander review.",
                "Verify the blackbox probe and Endpoints recover.",
            ],
            scripts=[
                ScriptProposal(
                    name="patch-frontend-proxy-selector",
                    description="Draft remediation script for restoring the frontend-proxy selector.",
                    content=(
                        "kubectl patch service frontend-proxy -n otel-demo "
                        "--type merge -p '{\"spec\":{\"selector\":{\"app.kubernetes.io/name\":\"frontend\"}}}'"
                    ),
                    command_id=None,
                )
            ],
            evidence=[
                "Service selector app.kubernetes.io/name=wrong-service",
                "Endpoints address_count=0",
            ],
        )


def triggered_record(markdown: str = "") -> dict[str, Any]:
    return {
        "id": "2026-07-17T04-05-06Z-frontend-service-selector-invalid",
        "metadata": {
            "status": "triggered",
            "incident_type_id": "frontend-service-selector-invalid",
            "affected_service": "frontend-proxy",
        },
        "markdown": markdown,
    }


def test_investigation_dispatches_lead_and_records_llm_proposal() -> None:
    records = FakeRecordClient([triggered_record()])
    advisor = FakeAdvisor()
    workflow = InvestigationWorkflow(
        config=make_config(),
        records=records,
        kubernetes=FakeKubernetesReader(),
        advisor=advisor,
    )

    results = workflow.run_once(datetime(2026, 7, 17, 4, 7, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert records.timeline_appends[0][1]["role"] == "incident_commander"
    assert "assign-operations-lead" in records.timeline_appends[0][1]["text"]
    assert "operations_lead" in records.timeline_appends[0][1]["text"]
    assert records.status_appends[0][1]["status"] == "triaging"
    kubernetes_evidence = [
        payload
        for _, payload in records.evidence_appends
        if payload["type"] == "kubernetes"
    ]
    assert len(kubernetes_evidence) == 2
    assert kubernetes_evidence[0]["role"] == "operations_lead"
    assert "selector" in kubernetes_evidence[0]["summary"]
    assert "address_count=0" in kubernetes_evidence[1]["summary"]
    assert advisor.prompt_payloads[0]["workflow_contract"]["current_actor"] == "operations_lead"
    assert (
        advisor.prompt_payloads[0]["execution_constraints"][
            "preconfigured_recovery_commands_visible_to_agent"
        ]
        == []
    )
    assert "operations-proposal" in records.decision_appends[0][1]["decision"]
    assert records.decision_appends[0][1]["role"] == "operations_lead"
    assert "Awaiting commander decision" in records.decision_appends[0][1]["outcome"]
    assert "Steps: [1. Confirm" in records.decision_appends[0][1]["outcome"]
    assert "Scripts: [patch-frontend-proxy-selector]" in records.decision_appends[0][1]["outcome"]
    assert records.action_appends[0][1]["role"] == "operations_lead"
    assert records.action_appends[0][1]["command"] == ""
    assert "runbook_guidance=none loaded" in records.action_appends[0][1]["result"]
    assert any(
        payload["type"] == "runbook" and "runbook-context-none" in payload["summary"]
        for _, payload in records.evidence_appends
    )
    assert "steps=[1. Confirm" in records.action_appends[0][1]["result"]
    assert "scripts=[patch-frontend-proxy-selector" in records.action_appends[0][1]["result"]
    assert records.action_appends[0][1]["result"] == (
        "Proposed fix candidate only. "
        "runbook_guidance=none loaded "
        "steps=[1. Confirm the frontend-proxy Service selector is invalid.; "
        "2. Prepare a Kubernetes Service selector patch for commander review.; "
        "3. Verify the blackbox probe and Endpoints recover.] "
        "scripts=[patch-frontend-proxy-selector(Draft remediation script for restoring the frontend-proxy selector.): "
        "kubectl patch service frontend-proxy -n otel-demo --type merge -p "
        "'{\"spec\":{\"selector\":{\"app.kubernetes.io/name\":\"frontend\"}}}'] "
        "Awaiting incident commander decision. "
        "Not approved or executed."
    )


def test_investigation_loads_approved_runbook_context_into_prompt() -> None:
    record = triggered_record()
    records = FakeRecordClient(
        [record],
        runbook_context={
            record["id"]: [
                {
                    "runbook_path": "2026-07-13T12-00-00Z-frontend-service-selector-invalid-runbook.md",
                    "source_incident_id": "2026-07-13T12-00-00Z-frontend-service-selector-invalid",
                    "title": "Frontend proxy Service has no endpoints",
                    "affected_service": "frontend-proxy",
                    "incident_type_id": "frontend-service-selector-invalid",
                    "review_state": "approved",
                    "approved_at": "2026-07-13T12:31:00Z",
                    "generated_at": "2026-07-13T12:00:00Z",
                    "relevance_reason": "matched incident type and affected service",
                    "markdown": "# Runbook: Frontend proxy Service has no endpoints\n\n## Recovery Steps\n- Verify first.",
                }
            ],
        },
    )
    advisor = FakeAdvisor()
    workflow = InvestigationWorkflow(
        config=make_config(),
        records=records,
        kubernetes=FakeKubernetesReader(),
        advisor=advisor,
    )

    results = workflow.run_once(datetime(2026, 7, 17, 4, 7, 0, tzinfo=UTC))

    assert results[0].processed is True
    runbook_context = advisor.prompt_payloads[0]["runbook_context"]
    assert runbook_context["usage_contract"]["advisory_only"] is True
    assert runbook_context["items"][0]["runbook_path"].endswith("-runbook.md")
    assert "Verify first" in runbook_context["items"][0]["markdown"]
    runbook_evidence = [
        payload
        for _, payload in records.evidence_appends
        if payload["type"] == "runbook"
    ]
    assert len(runbook_evidence) == 1
    assert "runbook-context-loaded" in runbook_evidence[0]["summary"]
    assert "matched incident type and affected service" in runbook_evidence[0]["summary"]
    assert '"used_by_operations_lead":true' in runbook_evidence[0]["summary"]
    assert "Runbook guidance: used advisory context from" in records.decision_appends[0][1][
        "outcome"
    ]
    assert "runbook_guidance=used advisory context from" in records.action_appends[0][1][
        "result"
    ]
    assert records.action_appends[0][1]["command"] == ""
    assert "Not approved or executed." in records.action_appends[0][1]["result"]

    workflow.run_once(datetime(2026, 7, 17, 4, 8, 0, tzinfo=UTC))
    duplicate_runbook_evidence = [
        payload
        for _, payload in records.evidence_appends
        if payload["type"] == "runbook"
    ]
    assert len(duplicate_runbook_evidence) == 1


def test_investigation_continues_when_runbook_context_fails() -> None:
    class FailingRunbookRecordClient(FakeRecordClient):
        def get_runbook_context(self, incident_id: str) -> dict[str, Any]:
            raise RuntimeError("record service unavailable")

    records = FailingRunbookRecordClient([triggered_record()])
    advisor = FakeAdvisor()
    workflow = InvestigationWorkflow(
        config=make_config(),
        records=records,
        kubernetes=FakeKubernetesReader(),
        advisor=advisor,
    )

    results = workflow.run_once(datetime(2026, 7, 17, 4, 7, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert advisor.prompt_payloads[0]["runbook_context"]["items"] == []
    assert any(
        payload["type"] == "runbook" and "runbook-context-error" in payload["summary"]
        for _, payload in records.evidence_appends
    )


def test_investigation_does_not_duplicate_existing_proposal() -> None:
    records = FakeRecordClient([triggered_record(markdown="existing operations-proposal")])
    workflow = InvestigationWorkflow(
        config=make_config(),
        records=records,
        kubernetes=FakeKubernetesReader(),
        advisor=FakeAdvisor(),
    )

    results = workflow.run_once(datetime(2026, 7, 17, 4, 7, 0, tzinfo=UTC))

    assert results[0].processed is False
    assert records.timeline_appends == []
    assert records.evidence_appends == []
    assert records.decision_appends == []
    assert records.action_appends == []


def test_investigation_allows_alternative_after_commander_request() -> None:
    records = FakeRecordClient(
        [
            triggered_record(
                markdown="existing operations-proposal and operations-alternative-request"
            )
        ]
    )
    workflow = InvestigationWorkflow(
        config=make_config(),
        records=records,
        kubernetes=FakeKubernetesReader(),
        advisor=FakeAdvisor(),
    )

    results = workflow.run_once(datetime(2026, 7, 17, 4, 7, 0, tzinfo=UTC))

    assert results[0].processed is True
    assert records.decision_appends
    assert "operations-proposal" in records.decision_appends[0][1]["decision"]


def test_investigation_skips_when_no_triggered_incident() -> None:
    records = FakeRecordClient([
        {
            **triggered_record(),
            "metadata": {
                "status": "detected",
                "incident_type_id": "frontend-service-selector-invalid",
            },
        }
    ])
    workflow = InvestigationWorkflow(
        config=make_config(),
        records=records,
        kubernetes=FakeKubernetesReader(),
        advisor=FakeAdvisor(),
    )

    results = workflow.run_once(datetime(2026, 7, 17, 4, 7, 0, tzinfo=UTC))

    assert results[0].processed is False
    assert results[0].incident_id is None
    assert records.timeline_appends == []


def test_parse_investigation_proposal() -> None:
    proposal = parse_investigation_proposal(
        """
        {
          "confidence": "high",
          "likely_cause": "selector drift",
          "rationale": "service selector does not match pods",
          "proposed_fix": "recover selector",
          "candidate_command_id": null,
          "steps": ["restore selector", "verify blackbox probe"],
          "scripts": [
            {
              "name": "recover selector",
              "description": "draft selector remediation",
              "content": "kubectl patch service frontend-proxy ...",
              "command_id": null
            }
          ],
          "evidence": ["no endpoints"]
        }
        """
    )

    assert proposal.confidence == "high"
    assert proposal.likely_cause == "selector drift"
    assert proposal.candidate_command_id is None
    assert proposal.proposed_fix == "recover selector"
    assert proposal.steps == ["restore selector", "verify blackbox probe"]
    assert proposal.scripts[0].name == "recover selector"
    assert proposal.scripts[0].command_id is None
    assert proposal.evidence == ["no endpoints"]


def test_parse_investigation_proposal_accepts_legacy_recommended_keys() -> None:
    proposal = parse_investigation_proposal(
        """
        {
          "confidence": "medium",
          "likely_cause": "selector drift",
          "rationale": "service selector does not match pods",
          "recommended_action": "recover selector",
          "recommended_command_id": "frontend-selector-remediation-plan",
          "evidence": []
        }
        """
    )

    assert proposal.proposed_fix == "recover selector"
    assert proposal.candidate_command_id == "frontend-selector-remediation-plan"
