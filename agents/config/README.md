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
- Keep write commands in explicit allowlists.
- Mark write commands as approval-required unless they are intentionally
  pre-approved for the demo.
- Keep incident injection and recovery scripts separate.

Required sections:

- `system`: system name, namespace, and default environment.
- `data_sources`: Kubernetes, Prometheus, Grafana, incident scripts, recovery
  scripts, and runbook paths.
- `incident_storage`: Markdown record and report paths plus optional git sync.
- `model_provider`: OpenAI-compatible API environment variable names.
- `observability`: service name, OTLP endpoint, and log level.
- `response_states`: state list, initial state, terminal states, transitions.
- `agent_roles`: role responsibilities and allowed tools.
- `command_allowlists`: read-only and write command rules.
- `approval_policy`: protected and pre-approved actions.
- `incident_types`: alert/manual signal mapping to Story 4 incidents and
  recovery actions.
