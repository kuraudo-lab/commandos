from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from agents.orchestrator.config import REPO_ROOT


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
    recover_script: Path = REPO_ROOT / "chaos" / "recover-incidents.sh"

    def execute(self, incident_type_id: str, namespace: str, service: str) -> RecoveryResult:
        if incident_type_id != "frontend-service-selector-invalid":
            return self._execute_repository_recovery(incident_type_id, namespace)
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

    def _execute_repository_recovery(
        self,
        incident_type_id: str,
        namespace: str,
    ) -> RecoveryResult:
        if not self.recover_script.is_file():
            raise RecoveryExecutionError(
                f"repository recovery script is missing: {self.recover_script}"
            )
        command = [str(self.recover_script), "recover", incident_type_id]
        env = recovery_environment(incident_type_id, namespace)
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
            env=env,
        )
        output = (completed.stdout.strip() or completed.stderr.strip()).strip()
        if completed.returncode != 0:
            raise RecoveryExecutionError(
                f"repository recovery failed for {incident_type_id}: {output}"
            )
        return RecoveryResult(
            success=True,
            summary=f"Ran repository recovery for {incident_type_id}.",
            details=output,
        )


def recovery_environment(incident_type_id: str, namespace: str) -> dict[str, str]:
    env = os.environ.copy()
    if namespace:
        if incident_type_id.startswith("collector-"):
            env["OBS_NAMESPACE"] = namespace
        else:
            env["APP_NAMESPACE"] = namespace
    return env
