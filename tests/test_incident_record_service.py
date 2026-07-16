from __future__ import annotations

import importlib.util
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from agents.record_service.app import create_app
from agents.record_service.models import TimelineAppendRequest
from agents.record_service.storage import MarkdownRecordStore


def make_client(tmp_path: Path) -> TestClient:
    store = MarkdownRecordStore(
        records_dir=tmp_path / "incidents",
        reports_dir=tmp_path / "reports",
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
    script_path = Path(__file__).parents[1] / "scripts" / "seed-incident-records.py"
    spec = importlib.util.spec_from_file_location("seed_incident_records", script_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.seed(records_dir, reports_dir, reset=True)


def create_payload() -> dict:
    return {
        "incident_type_id": "frontend-service-selector-invalid",
        "severity": "sev2",
        "affected_service": "frontend-proxy",
        "environment": "local",
        "ownership": {"team": "demo-platform", "namespace": "otel-demo"},
        "roles": {
            "commander": "incident_commander",
            "investigation": "investigation_lead",
            "operations": "operations_lead",
            "communications": "communications_lead",
            "scribe": "scribe",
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
    assert validate_record(Path(record["path"]), require_full_lifecycle=False) == []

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


def test_append_endpoints_add_rows_without_rewriting_record(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    incident_id = create_incident(client)

    timeline_response = client.post(
        f"/incidents/{incident_id}/timeline",
        json={
            "timestamp": "2026-07-13T12:01:00Z",
            "role": "investigation_lead",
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
                "command": "chaos/recover-incidents.sh recover frontend-service-selector-invalid",
                "result": "Exit 0",
            },
            "Recover selector",
        ),
        (
            "approvals",
            {
                "requested_at": "2026-07-13T12:03:00Z",
                "requested_by": "incident_commander",
                "action": "recover-frontend-service-selector-invalid",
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
                "role": "investigation_lead",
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


def test_concurrent_timeline_appends_do_not_drop_updates(tmp_path: Path) -> None:
    store = MarkdownRecordStore(records_dir=tmp_path / "incidents")
    incident = store.create(create_payload_model())

    def append(index: int) -> None:
        store.append_timeline(
            incident.id,
            TimelineAppendRequest(
                timestamp=f"2026-07-13T12:{index:02d}:00Z",
                role="investigation_lead",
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


def create_payload_model():
    from agents.record_service.models import CreateIncidentRequest

    return CreateIncidentRequest(**create_payload())
