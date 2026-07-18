from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import httpx


class PrometheusError(Exception):
    pass


class PrometheusAlerts(Protocol):
    def firing_alerts(self) -> list[dict[str, Any]]:
        """Return currently firing Prometheus alerts."""


@dataclass(frozen=True)
class HttpPrometheusAlerts:
    base_url: str
    timeout_seconds: float = 10.0

    def firing_alerts(self) -> list[dict[str, Any]]:
        url = f"{self.base_url.rstrip('/')}/api/v1/alerts"
        try:
            response = httpx.get(url, timeout=self.timeout_seconds)
        except httpx.HTTPError as exc:
            raise PrometheusError(f"Prometheus alerts request failed: {exc}") from exc
        if response.status_code != 200:
            raise PrometheusError(
                f"Prometheus alerts request returned {response.status_code}: {response.text}"
            )
        payload = response.json()
        if payload.get("status") != "success":
            raise PrometheusError(f"Prometheus alerts request was not successful: {payload}")
        alerts = payload.get("data", {}).get("alerts", [])
        if not isinstance(alerts, list):
            raise PrometheusError("Prometheus alerts response has invalid alerts shape")
        return [
            alert
            for alert in alerts
            if isinstance(alert, dict) and alert.get("state") == "firing"
        ]

