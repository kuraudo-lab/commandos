# Story 11: Build multi-agent orchestrator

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
- The Incident Commander assigns Investigation Lead, Operations Lead,
  Communications Lead, and Scribe work.
- The Investigation Lead gathers evidence and proposes a likely cause.
- The Operations Lead proposes a recovery command but does not execute it
  before approval.
- The Communications Lead creates a status update based on known facts.
- The Scribe appends timeline, decisions, evidence, and actions to the incident
  record.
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
