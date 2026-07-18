from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import logging
from typing import Any

from agents.orchestrator.config import namespace_for
from agents.orchestrator.prometheus import PrometheusAlerts, PrometheusError
from agents.orchestrator.records import RecordClient


LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class DetectionResult:
    incident_type_id: str | None
    active: bool
    incident_id: str | None
    message: str


@dataclass(frozen=True)
class MatchedAlert:
    incident_type: dict[str, Any]
    signal: dict[str, Any]
    alert: dict[str, Any]


class IncidentDetector:
    def __init__(
        self,
        config: dict[str, Any],
        prometheus: PrometheusAlerts,
        records: RecordClient,
    ) -> None:
        self.config = config
        self.prometheus = prometheus
        self.records = records

    def run_once(self, now: datetime | None = None) -> list[DetectionResult]:
        return self.detect_once(now)

    def detect_once(self, now: datetime | None = None) -> list[DetectionResult]:
        observed_at = format_timestamp(now or datetime.now(UTC))
        try:
            firing_alerts = self.prometheus.firing_alerts()
        except PrometheusError as exc:
            LOGGER.error("detector.prometheus.error error=%s", exc)
            return [
                DetectionResult(
                    incident_type_id=None,
                    active=False,
                    incident_id=None,
                    message=str(exc),
                )
            ]

        LOGGER.info(
            "detector.prometheus.alerts observed_at=%s firing_count=%s alert_names=%s",
            observed_at,
            len(firing_alerts),
            ",".join(alert_name(alert) for alert in firing_alerts) or "<none>",
        )
        matches = match_configured_alerts(self.config, firing_alerts)
        if not matches:
            return [
                DetectionResult(
                    incident_type_id=None,
                    active=False,
                    incident_id=None,
                    message="No configured Prometheus alerts are firing.",
                )
            ]
        return [self._record_alert(match, observed_at) for match in matches]

    def _record_alert(self, match: MatchedAlert, observed_at: str) -> DetectionResult:
        incident_type = match.incident_type
        existing = find_active_record(self.records, incident_type["id"])
        if existing is not None:
            incident_id = existing["id"]
            LOGGER.info(
                "detector.record.duplicate_suppressed incident_id=%s incident_type_id=%s alert=%s",
                incident_id,
                incident_type["id"],
                match.signal["name"],
            )
            return DetectionResult(
                incident_type_id=incident_type["id"],
                active=True,
                incident_id=incident_id,
                message=f"Configured Prometheus alert is still firing: {match.signal['name']}",
            )

        created = self.records.create_incident(
            build_create_payload(
                config=self.config,
                incident_type=incident_type,
                signal=match.signal,
                alert=match.alert,
                observed_at=observed_at,
            )
        )
        incident_id = created["id"]
        LOGGER.info(
            "detector.record.create incident_id=%s incident_type_id=%s alert=%s",
            incident_id,
            incident_type["id"],
            match.signal["name"],
        )
        self.records.append_evidence(
            incident_id,
            {
                "time": observed_at,
                "role": "incident_commander",
                "type": "prometheus",
                "reference": match.alert.get("generatorURL", match.signal["name"]),
                "summary": alert_summary(match.alert),
            },
        )
        return DetectionResult(
            incident_type_id=incident_type["id"],
            active=True,
            incident_id=incident_id,
            message=f"Configured Prometheus alert is firing: {match.signal['name']}",
        )


def match_configured_alerts(
    config: dict[str, Any],
    firing_alerts: list[dict[str, Any]],
) -> list[MatchedAlert]:
    matches: list[MatchedAlert] = []
    seen: set[tuple[str, str]] = set()
    for incident_type in config.get("incident_types", []):
        for signal in incident_type.get("signals", []):
            if signal.get("source") != "prometheus":
                continue
            for alert in firing_alerts:
                if alert_name(alert) != signal["name"]:
                    continue
                key = (incident_type["id"], signal["name"])
                if key in seen:
                    continue
                seen.add(key)
                matches.append(
                    MatchedAlert(
                        incident_type=incident_type,
                        signal=signal,
                        alert=alert,
                    )
                )
    return matches


def build_create_payload(
    config: dict[str, Any],
    incident_type: dict[str, Any],
    signal: dict[str, Any],
    alert: dict[str, Any],
    observed_at: str,
) -> dict[str, Any]:
    namespace = namespace_for(config, incident_type["ownership"]["namespace_ref"])
    signal_time = normalize_prometheus_timestamp(alert.get("activeAt")) or observed_at
    return {
        "incident_type_id": incident_type["id"],
        "severity": incident_type["severity"],
        "affected_service": incident_type["affected_service"],
        "environment": config["environment"]["name"],
        "ownership": {
            "team": incident_type["ownership"]["team"],
            "namespace": namespace,
        },
        "roles": incident_type["default_roles"],
        "signals": [
            {
                "source": "prometheus",
                "name": signal["name"],
                "observed_at": signal_time,
                **signal_url(alert),
            }
        ],
        "resources": [
            {
                "api_version": "v1",
                "kind": resource["kind"],
                "namespace": namespace_for(config, resource["namespace_ref"]),
                "name": resource["name"],
            }
            for resource in incident_type["resources"]
        ],
        "summary": alert_summary(alert),
        "current_status": (
            f"Detected from firing Prometheus alert `{signal['name']}`. "
            "Waiting for human approval to trigger incident response."
        ),
    }


def find_active_record(records: RecordClient, incident_type_id: str) -> dict[str, Any] | None:
    for summary in records.list_active():
        record = records.get_incident(summary["id"])
        if record.get("metadata", {}).get("incident_type_id") == incident_type_id:
            return record
    return None


def alert_name(alert: dict[str, Any]) -> str:
    return str(alert.get("labels", {}).get("alertname", ""))


def alert_summary(alert: dict[str, Any]) -> str:
    annotations = alert.get("annotations", {})
    summary = annotations.get("summary") or annotations.get("description")
    if summary:
        return str(summary)
    name = alert_name(alert) or "<unknown>"
    return f"Prometheus alert `{name}` is firing."


def signal_url(alert: dict[str, Any]) -> dict[str, str]:
    generator_url = alert.get("generatorURL")
    if not generator_url:
        return {}
    return {"url": str(generator_url)}


def normalize_prometheus_timestamp(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return format_timestamp(parsed)


def format_timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
