from __future__ import annotations

from dataclasses import dataclass
import logging
import time
from typing import Protocol

from agents.orchestrator.commander import CommanderReviewWorkflow, OperationsExecutionWorkflow
from agents.orchestrator.communications import CommunicationsWorkflow
from agents.orchestrator.detector import IncidentDetector
from agents.orchestrator.investigation import InvestigationWorkflow


LOGGER = logging.getLogger(__name__)


class RunnableWorkflow(Protocol):
    def run_once(self) -> list:
        """Run one idempotent orchestration pass."""


@dataclass(frozen=True)
class OrchestratorLoop:
    detector: IncidentDetector
    investigation: InvestigationWorkflow
    review: CommanderReviewWorkflow
    operations: OperationsExecutionWorkflow
    communications: CommunicationsWorkflow
    poll_interval_seconds: float = 5.0

    def run_forever(self) -> None:
        LOGGER.info(
            "orchestrator.loop.start poll_interval_seconds=%s",
            self.poll_interval_seconds,
        )
        while True:
            self.run_once()
            time.sleep(self.poll_interval_seconds)

    def run_once(self) -> None:
        steps: tuple[tuple[str, RunnableWorkflow], ...] = (
            ("detect", self.detector),
            ("investigate", self.investigation),
            ("review", self.review),
            ("operate", self.operations),
            ("communicate", self.communications),
        )
        for name, workflow in steps:
            try:
                results = workflow.run_once()
            except Exception:
                LOGGER.exception("orchestrator.step.error step=%s", name)
                continue
            processed = sum(1 for result in results if getattr(result, "processed", False))
            active = sum(1 for result in results if getattr(result, "active", False))
            LOGGER.info(
                "orchestrator.step.complete step=%s result_count=%s processed=%s active=%s",
                name,
                len(results),
                processed,
                active,
            )
