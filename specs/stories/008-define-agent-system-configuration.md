# Story 8: Define agent system configuration

Goal:

Create the configuration contract for the multi-agent incident management
system.

The configuration should be explicit enough that the demo system can run
deterministically in local minikube and later in Alibaba Cloud without
hardcoding environment-specific behavior.

Scope:

- Define a YAML configuration file format.
- Configure environment access such as Kubernetes namespaces, readable
  resources, and observability service endpoints.
- Configure incident types, severities, service ownership, alert/manual signal
  mappings, and affected Kubernetes resources.
- Configure agent roles, model selection, system prompts, and tool
  permissions.
- Configure backend execution policy for read-only commands, write commands,
  and human approval requirements.
- Configure system-wide settings such as storage paths, generated runbook and
  script paths, cache settings, model provider settings, and observability
  endpoints.

Acceptance criteria:

- A sample local configuration file exists. Done in
  `agents/config/local.yaml`.
- The configuration schema is documented. Done in
  `agents/config/schema.json` and `agents/config/README.md`.
- Invalid configuration fails with useful errors. Done through
  `scripts/validate-agent-config.py`.
- The system can load the configuration without contacting external services.
  Done through offline schema and reference validation.
- The configuration can express at least one Story 4 incident through detection
  signals and affected resources. Done for `frontend-service-selector-invalid`.

Implemented files:

- `agents/config/common.yaml`: shared defaults.
- `agents/config/local.yaml`: local minikube overlay.
- `agents/config/schema.json`: JSON Schema contract.
- `agents/config/README.md`: configuration documentation.
- `scripts/validate-agent-config.py`: offline validator.
- `pyproject.toml` and `.python-version`: Python 3.12 and `uv` project
  convention.

Validation:

```sh
make agent-config-validate
```

Implementation notes:

- Use YAML.
- Keep environment-specific values separate from common defaults.
- Do not put secrets directly in the configuration file.
- Prefer explicit allowlists over broad command patterns.
- Keep incident type definitions free of static runbook or recovery script
  references; agents should infer and generate recovery material from signals,
  resources, observations, and incident history.
- Keep response state names and transitions in code instead of YAML so the
  orchestrator owns and tests the state machine.

Out of scope:

- Secret management implementation.
- Cloud-specific configuration values beyond placeholders.
