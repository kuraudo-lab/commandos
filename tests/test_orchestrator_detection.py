from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from agents.orchestrator.detector import IncidentDetector, normalize_prometheus_timestamp
from agents.orchestrator.prometheus import PrometheusError


def make_config() -> dict:
    return {
        "environment": {
            "name": "local",
            "kubernetes": {
                "namespaces": {
                    "applications": "otel-demo",
                },
            },
        },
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
                "signals": [
                    {
                        "source": "manual",
                        "name": "FrontendProxyUnreachable",
                    },
                    {
                        "source": "prometheus",
                        "name": "FrontendProxyUnreachable",
                    },
                ],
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
                    "scribe": "scribe",
                },
            }
        ],
    }


class FakePrometheus:
    def __init__(self, alerts: list[dict[str, Any]] | None = None, error: str | None = None) -> None:
        self.alerts = alerts or []
        self.error = error

    def firing_alerts(self) -> list[dict[str, Any]]:
        if self.error:
            raise PrometheusError(self.error)
        return self.alerts


class FakeRecordClient:
    def __init__(self, active_records: list[dict[str, Any]] | None = None) -> None:
        self.records = {record["id"]: record for record in active_records or []}
        self.created_payloads: list[dict[str, Any]] = []
        self.timeline_appends: list[tuple[str, dict[str, Any]]] = []
        self.evidence_appends: list[tuple[str, dict[str, Any]]] = []

    def list_active(self) -> list[dict[str, Any]]:
        return [{"id": record_id} for record_id in self.records]

    def get_incident(self, incident_id: str) -> dict[str, Any]:
        return self.records[incident_id]

    def create_incident(self, payload: dict[str, Any]) -> dict[str, Any]:
        incident_id = f"{payload['signals'][0]['observed_at'].replace(':', '-')}-{payload['incident_type_id']}"
        record = {
            "id": incident_id,
            "metadata": {
                "incident_type_id": payload["incident_type_id"],
                "status": "detected",
            },
        }
        self.records[incident_id] = record
        self.created_payloads.append(payload)
        return record

    def append_timeline(self, incident_id: str, payload: dict[str, Any]) -> None:
        self.timeline_appends.append((incident_id, payload))

    def append_evidence(self, incident_id: str, payload: dict[str, Any]) -> None:
        self.evidence_appends.append((incident_id, payload))


def frontend_alert() -> dict[str, Any]:
    return {
        "state": "firing",
        "activeAt": "2026-07-17T04:05:06.123Z",
        "labels": {
            "alertname": "FrontendProxyUnreachable",
            "severity": "warning",
            "incident_type_id": "frontend-service-selector-invalid",
        },
        "annotations": {
            "summary": "Frontend proxy Service has no endpoints",
            "description": "The frontend-proxy Endpoints object has no addresses.",
        },
        "generatorURL": "http://prometheus/graph?g0.expr=...",
    }


def make_detector(alerts: list[dict[str, Any]], records: FakeRecordClient) -> IncidentDetector:
    return IncidentDetector(
        config=make_config(),
        prometheus=FakePrometheus(alerts),
        records=records,
    )


def test_firing_configured_prometheus_alert_creates_incident_through_record_service() -> None:
    records = FakeRecordClient()
    detector = make_detector([frontend_alert()], records)

    results = detector.detect_once(datetime(2026, 7, 17, 4, 6, 0, tzinfo=UTC))

    assert results[0].active is True
    assert (
        results[0].incident_id
        == "2026-07-17T04-05-06Z-frontend-service-selector-invalid"
    )
    assert records.created_payloads[0]["incident_type_id"] == "frontend-service-selector-invalid"
    assert "Waiting for human approval" in records.created_payloads[0]["current_status"]
    assert records.created_payloads[0]["signals"][0]["source"] == "prometheus"
    assert records.created_payloads[0]["signals"][0]["name"] == "FrontendProxyUnreachable"
    assert records.created_payloads[0]["signals"][0]["url"] == "http://prometheus/graph?g0.expr=..."
    assert records.evidence_appends[0][1]["type"] == "prometheus"
    assert records.evidence_appends[0][1]["summary"] == "Frontend proxy Service has no endpoints"


def test_no_configured_firing_alert_does_not_write_record_service() -> None:
    records = FakeRecordClient()
    detector = make_detector(
        [
            {
                "state": "firing",
                "labels": {"alertname": "UnrelatedAlert"},
                "annotations": {"summary": "Unrelated"},
            }
        ],
        records,
    )

    results = detector.detect_once(datetime(2026, 7, 17, 4, 6, 0, tzinfo=UTC))

    assert results[0].active is False
    assert results[0].incident_id is None
    assert records.created_payloads == []
    assert records.timeline_appends == []
    assert records.evidence_appends == []


def test_repeated_firing_alert_does_not_append_duplicate_detection_events() -> None:
    existing = {
        "id": "existing-incident",
        "metadata": {
            "incident_type_id": "frontend-service-selector-invalid",
            "status": "detected",
        },
    }
    records = FakeRecordClient(active_records=[existing])
    detector = make_detector([frontend_alert()], records)

    results = detector.detect_once(datetime(2026, 7, 17, 4, 6, 0, tzinfo=UTC))

    assert results[0].incident_id == "existing-incident"
    assert records.created_payloads == []
    assert records.timeline_appends == []
    assert records.evidence_appends == []


def test_prometheus_error_is_reported_without_record_write() -> None:
    records = FakeRecordClient()
    detector = IncidentDetector(
        config=make_config(),
        prometheus=FakePrometheus(error="connection refused"),
        records=records,
    )

    results = detector.detect_once(datetime(2026, 7, 17, 4, 6, 0, tzinfo=UTC))

    assert results[0].active is False
    assert results[0].message == "connection refused"
    assert records.created_payloads == []


def test_normalize_prometheus_timestamp_removes_fractional_seconds() -> None:
    assert (
        normalize_prometheus_timestamp("2026-07-17T04:05:06.123Z")
        == "2026-07-17T04:05:06Z"
    )
