from __future__ import annotations

import subprocess

from agents.orchestrator.recovery import KubectlRecoveryExecutor
from agents.orchestrator.recovery import recovery_environment


def test_repository_recovery_executes_recover_incidents_script_for_feature_flags(
    tmp_path,
    monkeypatch,
) -> None:
    script = tmp_path / "recover-incidents.sh"
    script.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(
            command,
            0,
            stdout="recovered: restored configmap/flagd-config",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    executor = KubectlRecoveryExecutor(recover_script=script)

    result = executor.execute("feature-flag-config-invalid", "otel-demo", "flagd")

    assert result.success is True
    assert "feature-flag-config-invalid" in result.summary
    assert calls[0][0] == [str(script), "recover", "feature-flag-config-invalid"]
    assert calls[0][1]["env"]["APP_NAMESPACE"] == "otel-demo"


def test_recovery_environment_uses_observability_namespace_for_collector_incidents() -> None:
    env = recovery_environment("collector-service-delete", "observability")

    assert env["OBS_NAMESPACE"] == "observability"
