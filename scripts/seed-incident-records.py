#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

from agents.orchestrator.config import (
    DEFAULT_LOCAL_CONFIG,
    configured_storage_paths,
    load_orchestrator_config,
)
from agents.record_service.models import (
    ActionAppendRequest,
    ApprovalAppendRequest,
    ApproveIncidentRequest,
    CloseIncidentRequest,
    CommunicationAppendRequest,
    CreateIncidentRequest,
    DecisionAppendRequest,
    EvidenceAppendRequest,
    Signal,
    StatusUpdateAppendRequest,
    TimelineAppendRequest,
)
from agents.record_service.storage import MarkdownRecordStore, RecordAlreadyExistsError


DEFAULT_CONFIG = DEFAULT_LOCAL_CONFIG


def seed(records_dir: Path, reports_dir: Path, reset: bool) -> None:
    records_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    if reset:
        for path in records_dir.glob("*.md"):
            path.unlink()
        for path in reports_dir.glob("*.md"):
            path.unlink()

    store = MarkdownRecordStore(records_dir=records_dir, reports_dir=reports_dir)
    create_active_incident(store)
    create_closed_incident(store, reports_dir)


def create_active_incident(store: MarkdownRecordStore) -> None:
    request = CreateIncidentRequest(
        incident_type_id="frontend-service-selector-invalid",
        severity="sev2",
        affected_service="frontend-proxy",
        environment="local",
        ownership={"team": "demo-platform", "namespace": "otel-demo"},
        roles={
            "commander": "incident_commander",
            "investigation": "operations_lead",
            "operations": "operations_lead",
            "communications": "communications_lead",
            "scribe": "scribe",
        },
        signals=[
            Signal(
                source="prometheus",
                name="FrontendProxyUnreachable",
                observed_at="2026-07-16T09:00:00Z",
                url="http://localhost:3000/alerting/list",
            )
        ],
        resources=[
            {
                "api_version": "v1",
                "kind": "Service",
                "namespace": "otel-demo",
                "name": "frontend-proxy",
            },
            {
                "api_version": "v1",
                "kind": "Endpoints",
                "namespace": "otel-demo",
                "name": "frontend-proxy",
            },
        ],
        summary="The frontend proxy blackbox probe is failing.",
        current_status="Detected from a failing blackbox probe; incident response approval is pending.",
    )
    try:
        record = store.create(request)
    except RecordAlreadyExistsError:
        return

    store.approve(
        record.id,
        ApproveIncidentRequest(
            approved_at="2026-07-16T09:00:30Z",
            approver="human_operator",
            notes="Confirmed this alert should start an incident response.",
        ),
    )
    store.append_status_update(
        record.id,
        StatusUpdateAppendRequest(
            timestamp="2026-07-16T09:03:00Z",
            role="incident_commander",
            status="mitigating",
            message="Recovery command is ready and waiting for human approval.",
        ),
    )
    store.append_decision(
        record.id,
        DecisionAppendRequest(
            time="2026-07-16T09:02:30Z",
            role="incident_commander",
            decision="Request approval for protected recovery action",
            rationale="The execution policy marks Service selector recovery as protected.",
            outcome="Pending human operator decision",
        ),
    )
    store.append_action(
        record.id,
        ActionAppendRequest(
            time="2026-07-16T09:03:30Z",
            role="operations_lead",
            action="Recover frontend Service selector",
            command="",
            result="Proposed remediation steps pending commander review.",
        ),
    )
    store.append_approval(
        record.id,
        ApprovalAppendRequest(
            requested_at="2026-07-16T09:03:00Z",
            requested_by="incident_commander",
            action="frontend-selector-remediation-plan",
            approver="",
            decision_at=None,
            decision="pending",
            notes="UI operator should approve or reject this action.",
        ),
    )
    store.append_evidence(
        record.id,
        EvidenceAppendRequest(
            time="2026-07-16T09:01:00Z",
            role="operations_lead",
            type="kubernetes",
            reference="kubectl get endpoints frontend-proxy -n otel-demo",
            summary="No endpoint addresses were present.",
        ),
    )
    store.append_communication(
        record.id,
        CommunicationAppendRequest(
            time="2026-07-16T09:04:00Z",
            role="communications_lead",
            audience="internal",
            message="Frontend impact is active; recovery is pending approval.",
        ),
    )


def create_closed_incident(store: MarkdownRecordStore, reports_dir: Path) -> None:
    request = CreateIncidentRequest(
        incident_type_id="cart-redis-unavailable",
        severity="sev3",
        affected_service="cartservice",
        environment="local",
        ownership={"team": "demo-platform", "namespace": "otel-demo"},
        roles={
            "commander": "incident_commander",
            "investigation": "operations_lead",
            "operations": "operations_lead",
            "communications": "communications_lead",
            "scribe": "scribe",
        },
        signals=[
            Signal(
                source="manual",
                name="CartRedisUnavailable",
                observed_at="2026-07-15T15:20:00Z",
            )
        ],
        resources=[
            {
                "api_version": "apps/v1",
                "kind": "Deployment",
                "namespace": "otel-demo",
                "name": "cartservice",
            }
        ],
        summary="Cart service errors increased while Redis connectivity was unavailable.",
        current_status="Resolved and closed after Redis connectivity recovered.",
    )
    try:
        record = store.create(request)
    except RecordAlreadyExistsError:
        return

    store.append_timeline(
        record.id,
        TimelineAppendRequest(
            timestamp="2026-07-15T15:25:00Z",
            role="operations_lead",
            status="mitigating",
            text="Restarted cartservice after Redis endpoint recovered.",
        ),
    )
    store.append_evidence(
        record.id,
        EvidenceAppendRequest(
            time="2026-07-15T15:32:00Z",
            role="operations_lead",
            type="grafana",
            reference="http://localhost:3000/d/opentelemetry-demo",
            summary="Cart error rate returned to baseline.",
        ),
    )
    report_name = "2026-07-15T15-20-00Z-cart-redis-unavailable.md"
    (reports_dir / report_name).write_text(
        "# Cart Redis Unavailable\n\n"
        "Impact was limited to cart updates in the demo application. "
        "Recovery completed after Redis connectivity returned and cartservice "
        "was restarted.\n",
        encoding="utf-8",
    )
    store.close(
        record.id,
        CloseIncidentRequest(
            closed_at="2026-07-15T15:40:00Z",
            role="incident_commander",
            message="Closed after service metrics stayed healthy.",
            post_incident_report=report_name,
        ),
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed local incident records")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--records-dir", type=Path, default=None)
    parser.add_argument("--reports-dir", type=Path, default=None)
    parser.add_argument("--reset", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    storage_paths = configured_storage_paths(load_orchestrator_config(args.config))
    records_dir = args.records_dir or storage_paths["incident_records_path"]
    reports_dir = args.reports_dir or storage_paths["postmortem_reports_path"]
    seed(records_dir, reports_dir, args.reset)
    print(f"ok: seeded incidents in {records_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
