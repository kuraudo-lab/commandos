from __future__ import annotations

import httpx

from agents.orchestrator.prometheus import HttpPrometheusAlerts


def test_http_prometheus_alerts_returns_only_firing_alerts(
    monkeypatch,
) -> None:
    def fake_get(url: str, timeout: float) -> httpx.Response:
        assert url == "http://prometheus/api/v1/alerts"
        assert timeout == 10.0
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "alerts": [
                        {"state": "firing", "labels": {"alertname": "FiringAlert"}},
                        {"state": "pending", "labels": {"alertname": "PendingAlert"}},
                        {"state": "inactive", "labels": {"alertname": "InactiveAlert"}},
                    ]
                },
            },
        )

    monkeypatch.setattr(httpx, "get", fake_get)

    alerts = HttpPrometheusAlerts("http://prometheus").firing_alerts()

    assert [alert["labels"]["alertname"] for alert in alerts] == ["FiringAlert"]
