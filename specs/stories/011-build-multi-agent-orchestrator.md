# Story 11: Build multi-agent orchestrator

Status: Done

Goal:

Build the first multi-agent runtime that coordinates incident response based on
the Story 5 design.

Scope:

- Implement all agents in a single process with logical roles.
- Use a shared in-memory queue for work delegation.
- Model the incident response as an explicit state machine.
- Drive agent work from incident record updates and incident state.
- Integrate with the incident record management service.
- Integrate with Kubernetes and observability read-only data sources.
- Integrate approved recovery actions through an agent-safe recovery adapter.
  Local incident injection scripts are test fixtures and must not be exposed to
  agents.
- Use OpenTelemetry to instrument agent decisions, actions, tool calls, and
  errors.
- Use the OpenAI Python SDK with an OpenAI-compatible model provider.
- Provide APIs for the frontend to query current incident and agent state.
- Retrieve previous incidents and runbook knowledge as advisory context.

Acceptance criteria:

- The orchestrator can handle one manually seeded incident.
- The Incident Commander assigns Operations Lead and Communications Lead work.
- The Operations Lead gathers evidence, proposes a likely cause, and proposes
  recovery steps and scripts but does not execute them before approval.
- The Communications Lead uses an LLM to create public-safe status page updates
  based on known incident facts.
- Each role records its own timeline, decisions, evidence, actions, approvals,
  and communications through the record service API.
- The orchestrator can execute an approved recovery command and verify recovery.
- The orchestrator records enough structured logs and traces to inspect the
  agent workflow.

Implementation notes:

- Start with deterministic prompts and narrow tools.
- Keep write actions behind an approval gate.
- Do not implement arbitrary shell access.
- Keep retrieval advisory-only; do not auto-execute actions from prior
  incidents.

Out of scope:

- Separate deployments per agent role.
- Workflow engine integration.
- Autonomous code changes.

Completion notes:

- Local runtime is started with `make agents local`, which runs the
  single-process incident orchestrator loop.
- Active logical roles are Incident Commander, Operations Lead, and
  Communications Lead. Scribe was removed because record service writes are the
  durable audit trail.
- Operations Lead owns investigation, structured remediation proposal, and
  approved execution through the safe recovery adapter.
- Communications Lead uses an LLM to draft public-safe status page updates for
  major public events: triggered, remediation review, remediation approved,
  monitoring, and resolved.
- Frontend provides internal incident operations and public status page views.
- Validated locally with unit tests, config validation, and web UI build.
