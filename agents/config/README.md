# Agent System Configuration

Story 8 defines the configuration contract for the multi-agent incident
management system.

Files:

- `common.yaml`: shared defaults for local and cloud environments.
- `local.yaml`: local minikube overlay.
- `schema.json`: JSON Schema used for offline validation.

Validation:

```sh
uv run python scripts/validate-agent-config.py
```

The validator loads `common.yaml`, overlays `local.yaml`, validates the merged
configuration against `schema.json`, and runs cross-reference checks that JSON
Schema cannot express cleanly.

Configuration rules:

- Keep environment-specific values in overlays.
- Do not store secrets in YAML. Reference environment variable names instead.
- Describe agent-visible incident knowledge as signals, affected resources, and
  ownership.
- Do not bind incident types directly to recovery scripts or runbooks.
- Keep write commands in `execution_policy`; treat it as backend guardrail
  configuration, not as incident knowledge shown to agents.
- Keep state names and transitions in application code, where they can be
  tested with the orchestrator.

Required sections:

- `version`: configuration contract version.
- `environment`: Kubernetes access mode, context, namespaces, and readable
  resource types.
- `storage`: incident records, reports, generated runbooks, generated scripts,
  and optional git sync.
- `models`: named model provider definitions; roles reference these names.
- `cache`: shared cache implementation and TTL.
- `observability`: agent telemetry settings plus Prometheus, Grafana, Loki, and
  Tempo service endpoints used for investigation.
- `agent_roles`: role display names, model selection, system prompts, and tool
  permissions.
- `execution_policy`: read-only commands, write commands, and approval
  requirements.
- `incident_types`: alert/manual signal mapping, affected Kubernetes resources,
  service ownership, and default role assignment.

`incident_types[].signals` should identify manual triggers or preconfigured
observability alerts. Put PromQL expressions there only when the expression is
environment-neutral; otherwise keep the concrete rule in the observability
deployment and reference it by alert name.

For the local environment, filesystem state and generated artifacts live under
`.data/.incident-state`. Agents and services should discover those paths from
the `storage` section rather than hard-coding runtime directories.
