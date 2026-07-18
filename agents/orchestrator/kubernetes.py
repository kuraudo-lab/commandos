from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Protocol


class KubernetesReadError(Exception):
    pass


class KubernetesReader(Protocol):
    def get_json(self, kind: str, namespace: str, name: str) -> dict:
        """Return a Kubernetes object as JSON-compatible data."""


@dataclass(frozen=True)
class KubectlKubernetesReader:
    context: str = ""

    def get_json(self, kind: str, namespace: str, name: str) -> dict:
        command = ["kubectl"]
        if self.context:
            command.extend(["--context", self.context])
        command.extend(["get", kind.lower(), name, "--namespace", namespace, "-o", "json"])

        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            stderr = completed.stderr.strip() or completed.stdout.strip()
            raise KubernetesReadError(
                f"kubectl get {kind.lower()}/{name} in {namespace} failed: {stderr}"
            )
        try:
            loaded = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise KubernetesReadError(
                f"kubectl returned invalid JSON for {kind.lower()}/{name} in {namespace}"
            ) from exc
        if not isinstance(loaded, dict):
            raise KubernetesReadError(
                f"kubectl returned non-object JSON for {kind.lower()}/{name} in {namespace}"
            )
        return loaded


def endpoint_addresses(endpoint_object: dict) -> list[str]:
    addresses: list[str] = []
    for subset in endpoint_object.get("subsets", []) or []:
        for address in subset.get("addresses", []) or []:
            ip = address.get("ip")
            if ip:
                addresses.append(ip)
    return addresses

