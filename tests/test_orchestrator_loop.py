from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agents.orchestrator.detector import IncidentDetector
from agents.orchestrator.orchestrator import OrchestratorLoop


@dataclass(frozen=True)
class FakeResult:
    processed: bool = False
    active: bool = False


class FakeWorkflow:
    def __init__(self, name: str, calls: list[str], result: FakeResult) -> None:
        self.name = name
        self.calls = calls
        self.result = result

    def run_once(self) -> list[FakeResult]:
        self.calls.append(self.name)
        return [self.result]


def test_orchestrator_loop_runs_all_steps_in_order() -> None:
    calls: list[str] = []
    loop = OrchestratorLoop(
        detector=FakeWorkflow("detect", calls, FakeResult(active=True)),
        investigation=FakeWorkflow("investigate", calls, FakeResult(processed=True)),
        review=FakeWorkflow("review", calls, FakeResult(processed=True)),
        operations=FakeWorkflow("operate", calls, FakeResult(processed=False)),
        communications=FakeWorkflow("communicate", calls, FakeResult(processed=True)),
    )

    loop.run_once()

    assert calls == ["detect", "investigate", "review", "operate", "communicate"]


class FakePrometheus:
    def firing_alerts(self) -> list[dict[str, Any]]:
        return []


class FakeRecords:
    def list_active(self) -> list[dict[str, Any]]:
        return []

    def get_incident(self, incident_id: str) -> dict[str, Any]:
        raise AssertionError("detector should not fetch incidents when no alert fires")

    def create_incident(self, payload: dict[str, Any]) -> dict[str, Any]:
        raise AssertionError("detector should not create incidents when no alert fires")

    def append_timeline(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("detector should not append timeline when no alert fires")

    def append_status_update(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("detector should not append status when no alert fires")

    def append_decision(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("detector should not append decisions when no alert fires")

    def append_action(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("detector should not append actions when no alert fires")

    def append_approval(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("detector should not append approvals when no alert fires")

    def append_evidence(self, incident_id: str, payload: dict[str, Any]) -> None:
        raise AssertionError("detector should not append evidence when no alert fires")


def test_orchestrator_loop_accepts_real_detector_workflow() -> None:
    calls: list[str] = []
    detector = IncidentDetector(
        config={"incident_types": []},
        prometheus=FakePrometheus(),
        records=FakeRecords(),
    )
    loop = OrchestratorLoop(
        detector=detector,
        investigation=FakeWorkflow("investigate", calls, FakeResult()),
        review=FakeWorkflow("review", calls, FakeResult()),
        operations=FakeWorkflow("operate", calls, FakeResult()),
        communications=FakeWorkflow("communicate", calls, FakeResult()),
    )

    loop.run_once()

    assert calls == ["investigate", "review", "operate", "communicate"]
