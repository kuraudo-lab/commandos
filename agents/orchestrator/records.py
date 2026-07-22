from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import httpx


class RecordServiceError(Exception):
    pass


class RecordClient(Protocol):
    def list_active(self) -> list[dict[str, Any]]:
        """Return active incident summaries from the record service."""

    def list_all(self) -> list[dict[str, Any]]:
        """Return all incident summaries from the record service."""

    def get_incident(self, incident_id: str) -> dict[str, Any]:
        """Return one incident record from the record service."""

    def get_runbook_context(self, incident_id: str) -> dict[str, Any]:
        """Return approved runbook context matches for one incident."""

    def create_incident(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Create an incident record through the record service."""

    def append_timeline(self, incident_id: str, payload: dict[str, Any]) -> None:
        """Append a timeline entry through the record service."""

    def append_status_update(self, incident_id: str, payload: dict[str, Any]) -> None:
        """Append a status update through the record service."""

    def append_decision(self, incident_id: str, payload: dict[str, Any]) -> None:
        """Append a decision row through the record service."""

    def append_action(self, incident_id: str, payload: dict[str, Any]) -> None:
        """Append an action row through the record service."""

    def append_approval(self, incident_id: str, payload: dict[str, Any]) -> None:
        """Append an approval row through the record service."""

    def append_evidence(self, incident_id: str, payload: dict[str, Any]) -> None:
        """Append an evidence row through the record service."""

    def append_communication(self, incident_id: str, payload: dict[str, Any]) -> None:
        """Append a communication row through the record service."""


@dataclass(frozen=True)
class HttpRecordServiceClient:
    base_url: str
    timeout_seconds: float = 10.0

    def list_active(self) -> list[dict[str, Any]]:
        payload = self._request("GET", "/incidents", params={"status": "active"})
        incidents = payload.get("incidents", [])
        if not isinstance(incidents, list):
            raise RecordServiceError("record service returned invalid incident list")
        return incidents

    def list_all(self) -> list[dict[str, Any]]:
        payload = self._request("GET", "/incidents", params={"status": "all"})
        incidents = payload.get("incidents", [])
        if not isinstance(incidents, list):
            raise RecordServiceError("record service returned invalid incident list")
        return incidents

    def get_incident(self, incident_id: str) -> dict[str, Any]:
        return self._request("GET", f"/incidents/{incident_id}")

    def get_runbook_context(self, incident_id: str) -> dict[str, Any]:
        return self._request("GET", f"/incidents/{incident_id}/runbooks/context")

    def create_incident(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/incidents", json=payload, expected={201})

    def append_timeline(self, incident_id: str, payload: dict[str, Any]) -> None:
        self._request("POST", f"/incidents/{incident_id}/timeline", json=payload)

    def append_status_update(self, incident_id: str, payload: dict[str, Any]) -> None:
        self._request("POST", f"/incidents/{incident_id}/status-updates", json=payload)

    def append_decision(self, incident_id: str, payload: dict[str, Any]) -> None:
        self._request("POST", f"/incidents/{incident_id}/decisions", json=payload)

    def append_action(self, incident_id: str, payload: dict[str, Any]) -> None:
        self._request("POST", f"/incidents/{incident_id}/actions", json=payload)

    def append_approval(self, incident_id: str, payload: dict[str, Any]) -> None:
        self._request("POST", f"/incidents/{incident_id}/approvals", json=payload)

    def append_evidence(self, incident_id: str, payload: dict[str, Any]) -> None:
        self._request("POST", f"/incidents/{incident_id}/evidence", json=payload)

    def append_communication(self, incident_id: str, payload: dict[str, Any]) -> None:
        self._request("POST", f"/incidents/{incident_id}/communications", json=payload)

    def _request(
        self,
        method: str,
        path: str,
        expected: set[int] | None = None,
        **kwargs,
    ) -> dict[str, Any]:
        expected = expected or {200}
        url = f"{self.base_url.rstrip('/')}{path}"
        try:
            response = httpx.request(method, url, timeout=self.timeout_seconds, **kwargs)
        except httpx.HTTPError as exc:
            raise RecordServiceError(f"record service request failed: {exc}") from exc

        if response.status_code not in expected:
            raise RecordServiceError(
                f"record service {method} {path} returned {response.status_code}: {response.text}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise RecordServiceError(
                f"record service {method} {path} returned non-JSON response"
            ) from exc
        if not isinstance(payload, dict):
            raise RecordServiceError(
                f"record service {method} {path} returned invalid JSON shape"
            )
        return payload
