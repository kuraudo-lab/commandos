from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Protocol


class RecoveryExecutionError(Exception):
    pass


class RecoveryExecutor(Protocol):
    def execute(self, incident_type_id: str, namespace: str, service: str) -> "RecoveryResult":
        """Execute an approved recovery through an internal adapter."""


@dataclass(frozen=True)
class RecoveryResult:
    success: bool
    summary: str
    details: str


@dataclass(frozen=True)
class KubectlRecoveryExecutor:
    context: str = ""

    def execute(self, incident_type_id: str, namespace: str, service: str) -> RecoveryResult:
        if incident_type_id != "frontend-service-selector-invalid":
            raise RecoveryExecutionError(
                f"no recovery adapter is configured for {incident_type_id}"
            )
        patch = [
            {
                "op": "replace",
                "path": "/spec/selector",
                "value": {"opentelemetry.io/name": service},
            }
        ]
        command = ["kubectl"]
        if self.context:
            command.extend(["--context", self.context])
        command.extend(
            [
                "patch",
                "service",
                service,
                "--namespace",
                namespace,
                "--type",
                "json",
                "-p",
                json.dumps(patch, separators=(",", ":")),
            ]
        )
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
        output = (completed.stdout.strip() or completed.stderr.strip()).strip()
        if completed.returncode != 0:
            raise RecoveryExecutionError(
                f"recovery adapter failed for service/{service}: {output}"
            )
        return RecoveryResult(
            success=True,
            summary=f"Restored service/{service} selector through the internal recovery adapter.",
            details=output,
        )
