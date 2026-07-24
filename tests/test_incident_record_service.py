from __future__ import annotations

import importlib.util
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from agents.orchestrator.config import configured_storage_paths, load_orchestrator_config
from agents.record_service.app import create_app
from agents.record_service.models import TimelineAppendRequest
from agents.record_service.storage import MarkdownRecordStore


def make_client(tmp_path: Path) -> TestClient:
    store = MarkdownRecordStore(
        records_dir=tmp_path / "incidents",
        reports_dir=tmp_path / "reports",
        runbooks_dir=tmp_path / "runbooks",
    )
    return TestClient(create_app(store))


def validate_record(path: Path, require_full_lifecycle: bool) -> list[str]:
    script_path = Path(__file__).parents[1] / "scripts" / "validate-incident-records.py"
    spec = importlib.util.spec_from_file_location("validate_incident_records", script_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.validate_record(path, require_full_lifecycle)


def seed_records(records_dir: Path, reports_dir: Path) -> None:
    seed_records_with_reset(records_dir, reports_dir, reset=True)


def seed_records_with_reset(records_dir: Path, reports_dir: Path, reset: bool) -> None:
    script_path = Path(__file__).parents[1] / "scripts" / "seed-incident-records.py"
    spec = importlib.util.spec_from_file_location("seed_incident_records", script_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.seed(records_dir, reports_dir, reset=reset)


def create_payload() -> dict:
    return {
        "incident_type_id": "frontend-service-selector-invalid",
        "severity": "sev2",
        "affected_service": "frontend-proxy",
        "environment": "local",
        "ownership": {"team": "demo-platform", "namespace": "otel-demo"},
        "roles": {
            "commander": "incident_commander",
            "investigation": "operations_lead",
            "operations": "operations_lead",
            "communications": "communications_lead",
        },
        "signals": [
            {
                "source": "prometheus",
                "name": "FrontendProxyNoEndpoints",
                "observed_at": "2026-07-13T12:00:00Z",
            }
        ],
        "resources": [
            {
                "api_version": "v1",
                "kind": "Service",
                "namespace": "otel-demo",
                "name": "frontend-proxy",
            }
        ],
        "summary": "Frontend proxy has no endpoints.",
        "current_status": "Detected from alert.",
    }


def create_incident(client: TestClient) -> str:
    response = client.post("/incidents", json=create_payload())
    assert response.status_code == 201
    return response.json()["id"]


def test_create_read_update_close_and_list_incident(tmp_path: Path) -> None:
    client = make_client(tmp_path)

    incident_id = create_incident(client)
    assert incident_id == "2026-07-13T12-00-00Z-frontend-service-selector-invalid"

    read_response = client.get(f"/incidents/{incident_id}")
    assert read_response.status_code == 200
    record = read_response.json()
    assert record["metadata"]["status"] == "detected"
    assert "## Timeline" in record["markdown"]
    assert "incident_commander | detected | Incident detected from signal" in record["markdown"]
    assert validate_record(Path(record["path"]), require_full_lifecycle=False) == []

    approve_response = client.post(
        f"/incidents/{incident_id}/approve",
        json={
            "approved_at": "2026-07-13T12:00:30Z",
            "approver": "human_operator",
            "notes": "Confirmed this alert should start an incident response.",
        },
    )
    assert approve_response.status_code == 200
    assert approve_response.json()["metadata"]["status"] == "triggered"
    assert "start-incident-response" in approve_response.json()["markdown"]
    assert "Human operator approved and triggered incident response." in approve_response.json()["markdown"]
    assert approve_response.json()["markdown"].count("start-incident-response") == 1

    duplicate_approve_response = client.post(
        f"/incidents/{incident_id}/approve",
        json={
            "approved_at": "2026-07-13T12:00:45Z",
            "approver": "human_operator",
            "notes": "Duplicate approval click.",
        },
    )
    assert duplicate_approve_response.status_code == 200
    assert duplicate_approve_response.json()["metadata"]["status"] == "triggered"
    assert duplicate_approve_response.json()["markdown"].count("start-incident-response") == 1

    update_response = client.patch(
        f"/incidents/{incident_id}",
        json={
            "status": "triaging",
            "current_status": "Investigation in progress.",
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["metadata"]["status"] == "triaging"
    assert "Investigation in progress." in update_response.json()["markdown"]

    active_response = client.get("/incidents?status=active")
    assert active_response.status_code == 200
    assert [item["id"] for item in active_response.json()["incidents"]] == [incident_id]

    close_response = client.post(
        f"/incidents/{incident_id}/close",
        json={
            "closed_at": "2026-07-13T12:18:00Z",
            "message": "Closed after healthy checks.",
            "post_incident_report": "frontend-report.md",
        },
    )
    assert close_response.status_code == 200
    assert close_response.json()["metadata"]["status"] == "closed"
    assert "Closed after healthy checks." in close_response.json()["markdown"]

    closed_response = client.get("/incidents?status=closed")
    assert closed_response.status_code == 200
    assert [item["id"] for item in closed_response.json()["incidents"]] == [incident_id]
    assert client.get("/incidents?status=active").json()["incidents"] == []

    approve_closed_response = client.post(
        f"/incidents/{incident_id}/approve",
        json={
            "approved_at": "2026-07-13T12:19:00Z",
            "approver": "human_operator",
            "notes": "Should not reopen.",
        },
    )
    assert approve_closed_response.status_code == 409


def test_append_endpoints_add_rows_without_rewriting_record(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    incident_id = create_incident(client)

    timeline_response = client.post(
        f"/incidents/{incident_id}/timeline",
        json={
            "timestamp": "2026-07-13T12:01:00Z",
            "role": "operations_lead",
            "status": "triaging",
            "text": "Confirmed no endpoints.",
        },
    )
    assert timeline_response.status_code == 200
    assert "Confirmed no endpoints." in timeline_response.json()["markdown"]

    status_response = client.post(
        f"/incidents/{incident_id}/status-updates",
        json={
            "timestamp": "2026-07-13T12:02:00Z",
            "role": "incident_commander",
            "status": "mitigating",
            "message": "Recovery approval requested.",
        },
    )
    assert status_response.status_code == 200
    assert "Recovery approval requested." in status_response.json()["markdown"]
    assert client.get(f"/incidents/{incident_id}").json()["metadata"]["status"] == "mitigating"

    decision_response = client.post(
        f"/incidents/{incident_id}/decisions",
        json={
            "time": "2026-07-13T12:03:00Z",
            "role": "incident_commander",
            "decision": "Request approval",
            "rationale": "Selector drift requires a write action.",
            "outcome": "Requested",
        },
    )
    assert decision_response.status_code == 200
    assert "Request approval" in decision_response.json()["markdown"]

    for endpoint, payload, expected in [
        (
            "actions",
            {
                "time": "2026-07-13T12:05:00Z",
                "role": "operations_lead",
                "action": "Recover selector",
                "command": "",
                "result": "Proposed remediation steps recorded.",
            },
            "Recover selector",
        ),
        (
            "approvals",
            {
                "requested_at": "2026-07-13T12:03:00Z",
                "requested_by": "incident_commander",
                "action": "frontend-selector-remediation-plan",
                "approver": "human_operator",
                "decision_at": "2026-07-13T12:04:00Z",
                "decision": "approved",
                "notes": "Demo approval.",
            },
            "Demo approval.",
        ),
        (
            "evidence",
            {
                "time": "2026-07-13T12:07:00Z",
                "role": "operations_lead",
                "type": "kubernetes",
                "reference": "kubectl get endpoints",
                "summary": "Endpoints restored.",
            },
            "Endpoints restored.",
        ),
        (
            "communications",
            {
                "time": "2026-07-13T12:12:00Z",
                "role": "communications_lead",
                "audience": "internal",
                "message": "Frontend recovered.",
            },
            "Frontend recovered.",
        ),
    ]:
        response = client.post(f"/incidents/{incident_id}/{endpoint}", json=payload)
        assert response.status_code == 200
        assert expected in response.json()["markdown"]


def test_operations_approval_auto_dispatches_or_blocks(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    approved_id = create_incident(client)

    approved_response = client.post(
        f"/incidents/{approved_id}/approvals",
        json={
            "requested_at": "2026-07-13T12:03:00Z",
            "requested_by": "incident_commander",
            "action": "operations-remediation-plan",
            "approver": "human_operator",
            "decision_at": "2026-07-13T12:04:00Z",
            "decision": "approved",
            "notes": "Approved from test.",
        },
    )

    assert approved_response.status_code == 200
    approved_record = client.get(f"/incidents/{approved_id}").json()
    assert approved_record["metadata"]["status"] == "mitigating"
    assert "Assigned approved remediation to operations_lead for execution." in approved_record["markdown"]

    rejected_payload = create_payload()
    rejected_payload["incident_type_id"] = "frontend-service-selector-invalid-rejected"
    rejected_response = client.post("/incidents", json=rejected_payload)
    rejected_id = rejected_response.json()["id"]

    rejection_response = client.post(
        f"/incidents/{rejected_id}/approvals",
        json={
            "requested_at": "2026-07-13T12:03:00Z",
            "requested_by": "incident_commander",
            "action": "operations-remediation-plan",
            "approver": "human_operator",
            "decision_at": "2026-07-13T12:04:00Z",
            "decision": "rejected",
            "notes": "Rejected from test.",
        },
    )

    assert rejection_response.status_code == 200
    rejected_record = client.get(f"/incidents/{rejected_id}").json()
    assert rejected_record["metadata"]["status"] == "blocked"
    assert "Human rejected the operations remediation proposal." in rejected_record["markdown"]


def test_specific_remediation_approval_preserves_and_extends_timeline(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    incident_id = create_incident(client)
    client.post(
        f"/incidents/{incident_id}/timeline",
        json={
            "timestamp": "2026-07-13T12:01:00Z",
            "role": "operations_lead",
            "status": "triaging",
            "text": "Confirmed no endpoints before remediation approval.",
        },
    )
    before = client.get(f"/incidents/{incident_id}").json()["markdown"]
    assert "Confirmed no endpoints before remediation approval." in before

    response = client.post(
        f"/incidents/{incident_id}/approvals",
        json={
            "requested_at": "2026-07-13T12:03:00Z",
            "requested_by": "incident_commander",
            "action": "frontend-selector-remediation-plan",
            "approver": "human_operator",
            "decision_at": "2026-07-13T12:04:00Z",
            "decision": "approved",
            "notes": "Approved from test.",
        },
    )

    assert response.status_code == 200
    record = client.get(f"/incidents/{incident_id}").json()
    assert record["metadata"]["status"] == "mitigating"
    assert "Confirmed no endpoints before remediation approval." in record["markdown"]
    assert "Assigned approved remediation to operations_lead for execution." in record["markdown"]
    assert record["markdown"].count("## Timeline") == 1


def test_resolve_approval_marks_incident_resolved_and_closed(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    incident_id = create_incident(client)

    response = client.post(
        f"/incidents/{incident_id}/approvals",
        json={
            "requested_at": "2026-07-13T12:20:00Z",
            "requested_by": "incident_commander",
            "action": "resolve-incident",
            "approver": "human_operator",
            "decision_at": "2026-07-13T12:21:00Z",
            "decision": "approved",
            "notes": "Stable after monitoring.",
        },
    )

    assert response.status_code == 200
    resolved_record = client.get(f"/incidents/{incident_id}").json()
    assert resolved_record["metadata"]["status"] == "resolved"
    assert resolved_record["metadata"]["closed_at"] == "2026-07-13T12:21:00Z"
    assert "Human approved resolving the incident." in resolved_record["markdown"]
    assert client.get("/incidents?status=active").json()["incidents"] == []
    assert [item["id"] for item in client.get("/incidents?status=closed").json()["incidents"]] == [
        incident_id
    ]


def test_invalid_status_transitions_are_rejected(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    incident_id = create_incident(client)

    invalid_patch = client.patch(
        f"/incidents/{incident_id}",
        json={"status": "monitoring", "current_status": "Skipped investigation and remediation."},
    )
    assert invalid_patch.status_code == 409
    assert "cannot transition incident" in invalid_patch.json()["detail"]
    assert client.get(f"/incidents/{incident_id}").json()["metadata"]["status"] == "detected"

    assert (
        client.post(
            f"/incidents/{incident_id}/approve",
            json={
                "approved_at": "2026-07-13T12:00:30Z",
                "approver": "human_operator",
                "notes": "Confirmed incident response should start.",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/incidents/{incident_id}/status-updates",
            json={
                "timestamp": "2026-07-13T12:01:00Z",
                "role": "incident_commander",
                "status": "triaging",
                "message": "Investigation is underway.",
            },
        ).status_code
        == 200
    )

    invalid_status_update = client.post(
        f"/incidents/{incident_id}/status-updates",
        json={
            "timestamp": "2026-07-13T12:02:00Z",
            "role": "incident_commander",
            "status": "detected",
            "message": "Attempted to move backward.",
        },
    )
    assert invalid_status_update.status_code == 409
    record = client.get(f"/incidents/{incident_id}").json()
    assert record["metadata"]["status"] == "triaging"
    assert "Attempted to move backward." not in record["markdown"]


def test_multiple_active_incidents_progress_independently_under_concurrent_writes(
    tmp_path: Path,
) -> None:
    client = make_client(tmp_path)
    first_id = create_incident(client)
    second_payload = create_payload()
    second_payload["signals"][0]["observed_at"] = "2026-07-13T12:00:01Z"
    second_payload["incident_type_id"] = "checkout-service-delete"
    second_payload["affected_service"] = "checkout"
    second_payload["resources"][0]["name"] = "checkout"
    second_id = client.post("/incidents", json=second_payload).json()["id"]

    def advance(incident_id: str, offset: int) -> str:
        response = client.post(
            f"/incidents/{incident_id}/status-updates",
            json={
                "timestamp": f"2026-07-13T12:{offset:02d}:00Z",
                "role": "incident_commander",
                "status": "triaging",
                "message": f"{incident_id} moved to triaging.",
            },
        )
        assert response.status_code == 200
        response = client.post(
            f"/incidents/{incident_id}/status-updates",
            json={
                "timestamp": f"2026-07-13T12:{offset + 1:02d}:00Z",
                "role": "incident_commander",
                "status": "awaiting_approval",
                "message": f"{incident_id} moved to awaiting approval.",
            },
        )
        assert response.status_code == 200
        return incident_id

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda args: advance(*args), [(first_id, 1), (second_id, 3)]))

    assert sorted(results) == sorted([first_id, second_id])
    first_record = client.get(f"/incidents/{first_id}").json()
    second_record = client.get(f"/incidents/{second_id}").json()
    assert first_record["metadata"]["status"] == "awaiting_approval"
    assert second_record["metadata"]["status"] == "awaiting_approval"
    assert second_id not in first_record["markdown"]
    assert first_id not in second_record["markdown"]
    assert {item["id"] for item in client.get("/incidents?status=active").json()["incidents"]} == {
        first_id,
        second_id,
    }


def test_generate_postmortem_requires_resolved_or_closed_incident(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    incident_id = create_incident(client)

    response = client.post(f"/incidents/{incident_id}/postmortem")

    assert response.status_code == 409
    assert "cannot generate post-mortem" in response.json()["detail"]


def test_generate_postmortem_writes_report_and_links_record(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    incident_id = create_incident(client)
    client.post(
        f"/incidents/{incident_id}/decisions",
        json={
            "time": "2026-07-13T12:03:00Z",
            "role": "incident_commander",
            "decision": "Request selector fix",
            "rationale": "The frontend Service selector no longer matched ready pods.",
            "outcome": "Approved",
        },
    )
    client.post(
        f"/incidents/{incident_id}/actions",
        json={
            "time": "2026-07-13T12:05:00Z",
            "role": "operations_lead",
            "action": "Recover frontend Service selector",
            "command": "kubectl patch service frontend-proxy",
            "result": "Endpoints restored.",
        },
    )
    client.post(
        f"/incidents/{incident_id}/actions",
        json={
            "time": "2026-07-13T12:05:30Z",
            "role": "operations_lead",
            "action": "Draft risky cleanup",
            "command": "kubectl delete pod frontend -n otel-demo",
            "result": "Proposed remediation steps recorded.",
        },
    )
    client.post(
        f"/incidents/{incident_id}/evidence",
        json={
            "time": "2026-07-13T12:07:00Z",
            "role": "operations_lead",
            "type": "prometheus",
            "reference": "http://localhost:9090/graph",
            "summary": "Blackbox success returned to 1.",
        },
    )
    client.post(
        f"/incidents/{incident_id}/approvals",
        json={
            "requested_at": "2026-07-13T12:20:00Z",
            "requested_by": "incident_commander",
            "action": "resolve-incident",
            "approver": "human_operator",
            "decision_at": "2026-07-13T12:21:00Z",
            "decision": "approved",
            "notes": "Stable after monitoring.",
        },
    )

    response = client.post(f"/incidents/{incident_id}/postmortem")

    assert response.status_code == 200
    payload = response.json()
    assert payload["report_path"] == f"{incident_id}-postmortem.md"
    assert "# Post-Mortem:" in payload["markdown"]
    assert f"- Incident record: [{incident_id}](/incidents/{incident_id})" in payload["markdown"]
    assert "## Root Cause Analysis" in payload["markdown"]
    assert "The frontend Service selector no longer matched ready pods." in payload["markdown"]
    assert "Blackbox success returned to 1." in payload["markdown"]
    assert "Known limitation" in payload["markdown"]
    assert payload["record"]["metadata"]["post_incident_report"] == payload["report_path"]
    assert f"- Report: `{payload['report_path']}`" in payload["record"]["markdown"]

    report_response = client.get(f"/reports/{payload['report_path']}")
    assert report_response.status_code == 200
    assert report_response.text == payload["markdown"]


def test_report_and_runbook_lists_return_generated_entities_by_time(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    first_payload = create_payload()
    first_response = client.post("/incidents", json=first_payload)
    assert first_response.status_code == 201
    first_id = first_response.json()["id"]

    second_payload = create_payload()
    second_payload["signals"][0]["observed_at"] = "2026-07-14T12:00:00Z"
    second_payload["incident_type_id"] = "frontend-service-selector-invalid-repeat"
    second_response = client.post("/incidents", json=second_payload)
    assert second_response.status_code == 201
    second_id = second_response.json()["id"]

    for incident_id, closed_at in [
        (first_id, "2026-07-13T12:30:00Z"),
        (second_id, "2026-07-14T12:30:00Z"),
    ]:
        close_response = client.post(
            f"/incidents/{incident_id}/close",
            json={
                "closed_at": closed_at,
                "role": "incident_commander",
                "message": "Closed for generated entity list coverage.",
            },
        )
        assert close_response.status_code == 200
        assert client.post(f"/incidents/{incident_id}/postmortem").status_code == 200
        assert client.post(f"/incidents/{incident_id}/runbook").status_code == 200

    reports_response = client.get("/reports")
    assert reports_response.status_code == 200
    assert [item["incident_id"] for item in reports_response.json()["reports"]] == [
        second_id,
        first_id,
    ]
    assert reports_response.json()["reports"][0]["report_path"] == f"{second_id}-postmortem.md"

    runbooks_response = client.get("/runbooks")
    assert runbooks_response.status_code == 200
    assert [item["incident_id"] for item in runbooks_response.json()["runbooks"]] == [
        second_id,
        first_id,
    ]
    assert runbooks_response.json()["runbooks"][0]["runbook_path"] == (
        "frontend-service-selector-invalid-repeat-runbook.md"
    )
    assert runbooks_response.json()["runbooks"][0]["title"] == (
        "Frontend Service Selector Invalid Repeat"
    )


def test_generate_runbook_requires_resolved_or_closed_incident(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    incident_id = create_incident(client)

    response = client.post(f"/incidents/{incident_id}/runbook")

    assert response.status_code == 409
    assert "cannot generate runbook" in response.json()["detail"]


def test_generate_runbook_reviews_comments_refresh_diff_and_download(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    incident_id = create_incident(client)
    client.post(
        f"/incidents/{incident_id}/decisions",
        json={
            "time": "2026-07-13T12:03:00Z",
            "role": "incident_commander",
            "decision": "Request selector fix",
            "rationale": "The frontend Service selector no longer matched ready pods.",
            "outcome": "Approved",
        },
    )
    client.post(
        f"/incidents/{incident_id}/actions",
        json={
            "time": "2026-07-13T12:05:00Z",
            "role": "operations_lead",
            "action": "Recover frontend Service selector",
            "command": "kubectl patch service frontend-proxy -n otel-demo",
            "result": "Endpoints restored.",
        },
    )
    client.post(
        f"/incidents/{incident_id}/evidence",
        json={
            "time": "2026-07-13T12:07:00Z",
            "role": "operations_lead",
            "type": "prometheus",
            "reference": "probe_success",
            "summary": "Blackbox success returned to 1.",
        },
    )
    client.post(
        f"/incidents/{incident_id}/approvals",
        json={
            "requested_at": "2026-07-13T12:20:00Z",
            "requested_by": "incident_commander",
            "action": "resolve-incident",
            "approver": "human_operator",
            "decision_at": "2026-07-13T12:21:00Z",
            "decision": "approved",
            "notes": "Stable after monitoring.",
        },
    )

    generate_response = client.post(f"/incidents/{incident_id}/runbook")

    assert generate_response.status_code == 200
    generated = generate_response.json()
    assert generated["runbook_path"] == "frontend-service-selector-invalid-runbook.md"
    assert not generated["runbook_path"][:4].isdigit()
    assert generated["review_state"] == "candidate"
    assert generated["pending_path"] is None
    assert "# Runbook: Frontend Service Selector Invalid" in generated["markdown"]
    assert "# Runbook: 2026-" not in generated["markdown"]
    assert "## Executable Commands" in generated["markdown"]
    assert "kubectl patch service frontend-proxy -n otel-demo" in generated["markdown"]
    assert "kubectl delete pod frontend -n otel-demo" not in generated["markdown"]
    assert "must pass normal approval gates" in generated["markdown"]
    assert f"- Source incident: [{incident_id}](/incidents/{incident_id})" in generated["markdown"]
    assert f"- Incident record: [{incident_id}](/incidents/{incident_id})" in generated["markdown"]
    assert generated["record"]["metadata"]["generated_runbook"]["path"] == generated["runbook_path"]
    assert generated["record"]["metadata"]["generated_runbook"]["review_state"] == "candidate"
    assert f"- Runbook (candidate): `{generated['runbook_path']}`" in generated["record"]["markdown"]

    comment_response = client.post(
        f"/incidents/{incident_id}/runbook/comments",
        json={
            "anchor": "Recovery Steps",
            "text": "Confirm namespace before approving.",
            "author": "reviewer",
            "created_at": "2026-07-13T12:30:00Z",
        },
    )
    assert comment_response.status_code == 200
    assert comment_response.json()["comments"] == [
        {
            "id": "c001",
            "anchor": "Recovery Steps",
            "text": "Confirm namespace before approving.",
            "author": "reviewer",
            "created_at": "2026-07-13T12:30:00Z",
        }
    ]

    candidate_refresh_response = client.post(f"/incidents/{incident_id}/runbook")
    assert candidate_refresh_response.status_code == 200
    candidate_refreshed = candidate_refresh_response.json()
    assert candidate_refreshed["review_state"] == "candidate"
    assert candidate_refreshed["pending_path"] == "frontend-service-selector-invalid-runbook.pending.md"
    assert candidate_refreshed["pending_markdown"] == generated["markdown"]
    assert candidate_refreshed["comments"][0]["text"] == "Confirm namespace before approving."

    reload_response = client.get(f"/incidents/{incident_id}/runbook")
    assert reload_response.status_code == 200
    reloaded = reload_response.json()
    assert reloaded["comments"][0]["anchor"] == "Recovery Steps"
    assert reloaded["pending_path"] == candidate_refreshed["pending_path"]
    assert reloaded["pending_markdown"] == candidate_refreshed["pending_markdown"]
    assert reloaded["diff_markdown"] == candidate_refreshed["diff_markdown"]

    approve_response = client.post(
        f"/incidents/{incident_id}/runbook/approve",
        json={
            "reviewed_at": "2026-07-13T12:31:00Z",
            "reviewer": "human_operator",
            "notes": "Approved for future advisory use.",
        },
    )
    assert approve_response.status_code == 200
    assert approve_response.json()["review_state"] == "approved"
    assert approve_response.json()["record"]["metadata"]["generated_runbook"][
        "approved_at"
    ] == "2026-07-13T12:31:00Z"
    assert approve_response.json()["record"]["metadata"]["generated_runbook"][
        "approved_by"
    ] == "human_operator"
    assert approve_response.json()["record"]["metadata"]["generated_runbook"][
        "approval_notes"
    ] == "Approved for future advisory use."

    client.post(
        f"/incidents/{incident_id}/actions",
        json={
            "time": "2026-07-13T12:32:00Z",
            "role": "operations_lead",
            "action": "Verify frontend endpoint",
            "command": "kubectl get endpoints frontend-proxy -n otel-demo",
            "result": "Endpoint subsets remained populated.",
        },
    )

    refresh_response = client.post(f"/incidents/{incident_id}/runbook")

    assert refresh_response.status_code == 200
    refreshed = refresh_response.json()
    assert refreshed["review_state"] == "approved"
    assert refreshed["pending_path"] == "frontend-service-selector-invalid-runbook.pending.md"
    assert "kubectl get endpoints frontend-proxy -n otel-demo" in refreshed["pending_markdown"]
    assert "--- " + generated["runbook_path"] in refreshed["diff_markdown"]
    assert "+++ " + refreshed["pending_path"] in refreshed["diff_markdown"]
    assert "pending changes" in refreshed["record"]["markdown"]

    request_changes_response = client.post(
        f"/incidents/{incident_id}/runbook/request-changes",
        json={
            "reviewed_at": "2026-07-13T12:33:00Z",
            "reviewer": "human_operator",
            "notes": "Needs command wording updates.",
        },
    )
    assert request_changes_response.status_code == 200
    assert request_changes_response.json()["review_state"] == "changes_requested"
    assert request_changes_response.json()["pending_path"] == refreshed["pending_path"]
    assert request_changes_response.json()["record"]["metadata"]["generated_runbook"][
        "changes_requested_by"
    ] == "human_operator"

    changes_requested_refresh_response = client.post(f"/incidents/{incident_id}/runbook")
    assert changes_requested_refresh_response.status_code == 200
    assert changes_requested_refresh_response.json()["review_state"] == "changes_requested"
    assert changes_requested_refresh_response.json()["pending_path"] == refreshed["pending_path"]
    stable_before_approval = client.get(f"/runbooks/{generated['runbook_path']}").text
    assert "kubectl get endpoints frontend-proxy -n otel-demo" not in stable_before_approval

    approve_refresh_response = client.post(
        f"/incidents/{incident_id}/runbook/approve",
        json={
            "reviewed_at": "2026-07-13T12:34:00Z",
            "reviewer": "human_operator",
            "notes": "Approved after review.",
        },
    )
    assert approve_refresh_response.status_code == 200
    assert approve_refresh_response.json()["review_state"] == "approved"
    assert approve_refresh_response.json()["pending_path"] is None
    assert "kubectl get endpoints frontend-proxy -n otel-demo" in approve_refresh_response.json()[
        "markdown"
    ]

    runbook_response = client.get(f"/runbooks/{generated['runbook_path']}")
    assert runbook_response.status_code == 200
    assert runbook_response.text == approve_refresh_response.json()["markdown"]


def test_runbook_context_returns_approved_matches_ranked_for_incident(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    source_id = create_incident(client)
    client.patch(
        f"/incidents/{source_id}",
        json={"status": "resolved", "current_status": "Resolved."},
    )
    generate_response = client.post(f"/incidents/{source_id}/runbook")
    assert generate_response.status_code == 200
    approve_response = client.post(
        f"/incidents/{source_id}/runbook/approve",
        json={
            "reviewed_at": "2026-07-13T12:31:00Z",
            "reviewer": "human_operator",
            "notes": "Approved for future advisory use.",
        },
    )
    assert approve_response.status_code == 200

    fallback_payload = create_payload()
    fallback_payload["signals"][0]["observed_at"] = "2026-07-14T12:00:00Z"
    fallback_payload["incident_type_id"] = "frontend-service-selector-drift"
    fallback_id = client.post("/incidents", json=fallback_payload).json()["id"]
    client.patch(
        f"/incidents/{fallback_id}",
        json={"status": "resolved", "current_status": "Resolved."},
    )
    assert client.post(f"/incidents/{fallback_id}/runbook").status_code == 200
    assert (
        client.post(
            f"/incidents/{fallback_id}/runbook/approve",
            json={
                "reviewed_at": "2026-07-14T12:31:00Z",
                "reviewer": "human_operator",
                "notes": "Approved service fallback.",
            },
        ).status_code
        == 200
    )

    payload = create_payload()
    payload["signals"][0]["observed_at"] = "2026-07-15T12:00:00Z"
    current_response = client.post("/incidents", json=payload)
    assert current_response.status_code == 201
    current_id = current_response.json()["id"]

    context_response = client.get(f"/incidents/{current_id}/runbooks/context")

    assert context_response.status_code == 200
    context = context_response.json()
    assert context["incident_id"] == current_id
    assert [item["source_incident_id"] for item in context["runbooks"]] == [source_id]
    match = context["runbooks"][0]
    assert match["runbook_path"] == "frontend-service-selector-invalid-runbook.md"
    assert match["source_incident_id"] == source_id
    assert match["title"] == "Frontend Service Selector Invalid"
    assert match["affected_service"] == "frontend-proxy"
    assert match["incident_type_id"] == "frontend-service-selector-invalid"
    assert match["review_state"] == "approved"
    assert match["approved_at"] == "2026-07-13T12:31:00Z"
    assert match["relevance_reason"] == "matched incident type and affected service"
    assert "# Runbook:" in match["markdown"]


def test_runbook_context_ignores_unapproved_runbooks_and_falls_back_to_service_match(
    tmp_path: Path,
) -> None:
    client = make_client(tmp_path)
    candidate_id = create_incident(client)
    client.patch(
        f"/incidents/{candidate_id}",
        json={"status": "resolved", "current_status": "Resolved."},
    )
    assert client.post(f"/incidents/{candidate_id}/runbook").status_code == 200

    fallback_payload = create_payload()
    fallback_payload["signals"][0]["observed_at"] = "2026-07-14T12:00:00Z"
    fallback_payload["incident_type_id"] = "frontend-service-selector-drift"
    fallback_id = client.post("/incidents", json=fallback_payload).json()["id"]
    client.patch(
        f"/incidents/{fallback_id}",
        json={"status": "resolved", "current_status": "Resolved."},
    )
    assert client.post(f"/incidents/{fallback_id}/runbook").status_code == 200
    assert (
        client.post(
            f"/incidents/{fallback_id}/runbook/approve",
            json={
                "reviewed_at": "2026-07-14T12:31:00Z",
                "reviewer": "human_operator",
                "notes": "Approved service fallback.",
            },
        ).status_code
        == 200
    )

    current_payload = create_payload()
    current_payload["signals"][0]["observed_at"] = "2026-07-15T12:00:00Z"
    current_id = client.post("/incidents", json=current_payload).json()["id"]

    context_response = client.get(f"/incidents/{current_id}/runbooks/context")

    assert context_response.status_code == 200
    matches = context_response.json()["runbooks"]
    assert [item["source_incident_id"] for item in matches] == [fallback_id]
    assert matches[0]["relevance_reason"] == "matched affected service"


def test_runbook_context_ignores_approved_runbook_with_pending_refresh(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    source_id = create_incident(client)
    client.patch(
        f"/incidents/{source_id}",
        json={"status": "resolved", "current_status": "Resolved."},
    )
    assert client.post(f"/incidents/{source_id}/runbook").status_code == 200
    assert (
        client.post(
            f"/incidents/{source_id}/runbook/approve",
            json={
                "reviewed_at": "2026-07-13T12:31:00Z",
                "reviewer": "human_operator",
                "notes": "Approved.",
            },
        ).status_code
        == 200
    )
    assert client.post(f"/incidents/{source_id}/runbook").json()["pending_path"]

    current_payload = create_payload()
    current_payload["signals"][0]["observed_at"] = "2026-07-14T12:00:00Z"
    current_id = client.post("/incidents", json=current_payload).json()["id"]

    context_response = client.get(f"/incidents/{current_id}/runbooks/context")

    assert context_response.status_code == 200
    assert context_response.json()["runbooks"] == []


def test_generate_runbook_refreshes_existing_approved_kb_for_same_incident_type(
    tmp_path: Path,
) -> None:
    client = make_client(tmp_path)
    source_id = create_incident(client)
    client.patch(
        f"/incidents/{source_id}",
        json={"status": "resolved", "current_status": "Resolved."},
    )
    generated = client.post(f"/incidents/{source_id}/runbook").json()
    assert generated["runbook_path"] == "frontend-service-selector-invalid-runbook.md"
    assert (
        client.post(
            f"/incidents/{source_id}/runbook/approve",
            json={
                "reviewed_at": "2026-07-13T12:31:00Z",
                "reviewer": "human_operator",
                "notes": "Approved reusable KB.",
            },
        ).status_code
        == 200
    )

    current_payload = create_payload()
    current_payload["signals"][0]["observed_at"] = "2026-07-21T08:43:59Z"
    current_id = client.post("/incidents", json=current_payload).json()["id"]
    client.patch(
        f"/incidents/{current_id}",
        json={"status": "resolved", "current_status": "Resolved."},
    )
    client.post(
        f"/incidents/{current_id}/actions",
        json={
            "time": "2026-07-21T08:50:00Z",
            "role": "operations_lead",
            "action": "Verify frontend endpoint",
            "command": "kubectl get endpoints frontend-proxy -n otel-demo",
            "result": "Endpoint subsets recovered.",
        },
    )
    client.post(
        f"/incidents/{current_id}/approvals",
        json={
            "requested_at": "2026-07-21T08:49:00Z",
            "requested_by": "incident_commander",
            "action": "operations-remediation-plan",
            "approver": "human_operator",
            "decision_at": "2026-07-21T08:49:30Z",
            "decision": "approved",
            "notes": "Approved endpoint verification.",
        },
    )
    client.patch(
        f"/incidents/{current_id}",
        json={"status": "resolved", "current_status": "Resolved after approved recovery."},
    )

    refresh_response = client.post(f"/incidents/{current_id}/runbook")

    assert refresh_response.status_code == 200
    refreshed = refresh_response.json()
    assert refreshed["runbook_path"] == "frontend-service-selector-invalid-runbook.md"
    assert refreshed["pending_path"] == "frontend-service-selector-invalid-runbook.pending.md"
    assert refreshed["review_state"] == "approved"
    assert "--- frontend-service-selector-invalid-runbook.md" in refreshed["diff_markdown"]
    assert "+++ frontend-service-selector-invalid-runbook.pending.md" in refreshed["diff_markdown"]
    assert "kubectl get endpoints frontend-proxy -n otel-demo" in refreshed["pending_markdown"]
    assert refreshed["record"]["metadata"]["generated_runbook"]["path"] == refreshed["runbook_path"]

    runbooks = client.get("/runbooks").json()["runbooks"]
    assert [item["runbook_path"] for item in runbooks] == [
        "frontend-service-selector-invalid-runbook.md"
    ]
    assert runbooks[0]["incident_id"] == current_id
    assert runbooks[0]["title"] == "Frontend Service Selector Invalid"


def test_refresh_migrates_existing_timestamp_prefixed_runbook_path(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    incident_id = create_incident(client)
    client.patch(
        f"/incidents/{incident_id}",
        json={"status": "resolved", "current_status": "Resolved."},
    )
    generated = client.post(f"/incidents/{incident_id}/runbook").json()
    stable_path = generated["runbook_path"]
    old_path = f"{incident_id}-runbook.md"
    (tmp_path / "runbooks" / old_path).write_text(generated["markdown"], encoding="utf-8")
    (tmp_path / "runbooks" / stable_path).unlink()
    record_path = Path(generated["record"]["path"])
    record_path.write_text(
        record_path.read_text(encoding="utf-8").replace(stable_path, old_path),
        encoding="utf-8",
    )

    refresh_response = client.post(f"/incidents/{incident_id}/runbook")

    assert refresh_response.status_code == 200
    refreshed = refresh_response.json()
    assert refreshed["runbook_path"] == stable_path
    assert refreshed["pending_path"] == "frontend-service-selector-invalid-runbook.pending.md"
    assert refreshed["record"]["metadata"]["generated_runbook"]["path"] == stable_path
    assert (tmp_path / "runbooks" / stable_path).exists()


def test_concurrent_timeline_appends_do_not_drop_updates(tmp_path: Path) -> None:
    store = MarkdownRecordStore(records_dir=tmp_path / "incidents")
    incident = store.create(create_payload_model())

    def append(index: int) -> None:
        store.append_timeline(
            incident.id,
            TimelineAppendRequest(
                timestamp=f"2026-07-13T12:{index:02d}:00Z",
                role="operations_lead",
                status="triaging",
                text=f"Concurrent update {index}",
            ),
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(append, range(20)))

    markdown = store.get(incident.id).markdown
    for index in range(20):
        assert f"Concurrent update {index}" in markdown
    assert markdown.count("---\n") == 2
    assert markdown.count("## Timeline") == 1


def test_report_endpoint_reads_post_incident_report(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    (reports_dir / "frontend-report.md").write_text("# Report\n", encoding="utf-8")

    response = client.get("/reports/frontend-report.md")

    assert response.status_code == 200
    assert response.text == "# Report\n"
    assert response.headers["content-type"].startswith("text/markdown")


def test_seeded_mock_records_are_available_from_record_service(tmp_path: Path) -> None:
    records_dir = tmp_path / "incidents"
    reports_dir = tmp_path / "reports"
    seed_records(records_dir, reports_dir)
    client = TestClient(
        create_app(
            MarkdownRecordStore(records_dir=records_dir, reports_dir=reports_dir)
        )
    )

    all_response = client.get("/incidents?status=all")
    assert all_response.status_code == 200
    incidents = all_response.json()["incidents"]
    assert len(incidents) == 2
    assert {incident["status"] for incident in incidents} == {"mitigating", "closed"}

    closed = next(incident for incident in incidents if incident["status"] == "closed")
    record = client.get(f"/incidents/{closed['id']}").json()
    report_response = client.get(f"/reports/{record['metadata']['post_incident_report']}")
    assert report_response.status_code == 200
    assert "Cart Redis Unavailable" in report_response.text


def test_seed_without_reset_preserves_existing_incident_records(tmp_path: Path) -> None:
    records_dir = tmp_path / "incidents"
    reports_dir = tmp_path / "reports"
    seed_records_with_reset(records_dir, reports_dir, reset=True)
    active_path = records_dir / "2026-07-16T09-00-00Z-frontend-service-selector-invalid.md"
    original = active_path.read_text(encoding="utf-8")
    marker = "\n<!-- operator note that must survive non-reset seeding -->\n"
    active_path.write_text(original + marker, encoding="utf-8")

    seed_records_with_reset(records_dir, reports_dir, reset=False)

    assert active_path.read_text(encoding="utf-8").endswith(marker)


def test_local_storage_paths_live_under_data_incident_state() -> None:
    config = load_orchestrator_config(Path("agents/config/local.yaml"))
    paths = configured_storage_paths(config)

    assert paths["incident_records_path"].as_posix().endswith(
        "/.data/.incident-state/incidents"
    )
    assert paths["postmortem_reports_path"].as_posix().endswith(
        "/.data/.incident-state/reports"
    )
    assert paths["generated_runbooks_path"].as_posix().endswith(
        "/.data/.incident-state/runbooks"
    )
    assert paths["generated_scripts_path"].as_posix().endswith(
        "/.data/.incident-state/scripts"
    )


def create_payload_model():
    from agents.record_service.models import CreateIncidentRequest

    return CreateIncidentRequest(**create_payload())
