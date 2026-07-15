# Story 8: Define agent system configuration

Goal:

Create the configuration contract for the multi-agent incident management
system.

The configuration should be explicit enough that the first implementation can
run deterministically in local minikube and later in Alibaba Cloud without
hardcoding environment-specific behavior.

Scope:

- Define a YAML configuration file format.
- Configure data sources such as Kubernetes, Prometheus, Grafana, incident
  scripts, recovery scripts, runbooks, and incident storage.
- Configure incident types, severities, service ownership, alert mappings, and
  runbook hints.
- Configure response states and allowed transitions.
- Configure agent roles, responsibilities, tool permissions, and command
  allowlists.
- Configure which actions require human approval.
- Configure system-wide settings such as datastore paths, cache settings,
  model provider settings, and observability endpoints.

Acceptance criteria:

- A sample local configuration file exists.
- The configuration schema is documented.
- Invalid configuration fails with useful errors.
- The system can load the configuration without contacting external services.
- The configuration can express at least one Story 4 incident and its matching
  recovery command.

Implementation notes:

- Use YAML.
- Keep environment-specific values separate from common defaults.
- Do not put secrets directly in the configuration file.
- Prefer explicit allowlists over broad command patterns.

Out of scope:

- Secret management implementation.
- Cloud-specific configuration values beyond placeholders.
