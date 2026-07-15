# Story 5: Design the multi-agent incident management system

Goal:

Build a Kubernetes-hosted multi-agent system that detects incidents,
coordinates response, executes approved mitigation steps, communicates status,
and preserves an auditable record of the response.

The target is a complete demo system for the lab environment. It should cover
the incident response lifecycle end to end, while intentionally avoiding the
scope of a generic production SRE platform.

## Functional Definition

The system is responsible for turning an alert or incident signal into a
tracked incident response workflow.

Core loop:

1. Detect or receive an incident signal.
2. Create or update an incident record.
3. Assign agent roles and start response coordination.
4. Investigate symptoms and likely cause using approved data sources.
5. Propose mitigation or recovery actions.
6. Request human approval when required.
7. Execute approved actions through guarded tools.
8. Record actions, decisions, evidence, and status updates.
9. Verify recovery and close the incident.
10. Generate a post-incident report on request.

## Features

Configuration:

- Define incident types from pre-configured alert rules, named injected
  incidents, or manually created incident records.
- Define the response state machine and allowed transitions.
- Define agent roles, responsibilities, and tool permissions.
- Define command allowlists for operational actions.
- Define which actions require human approval before execution.
- Define default severity, service ownership, and runbook hints per incident
  type.

Incident records:

- Create an incident record when a matching alert or manual signal is received.
- Deduplicate repeated signals into the same active incident when they describe
  the same service, symptom, and incident type.
- Track severity, affected service, suspected cause, current state, owner,
  timeline, linked alerts, evidence, decisions, actions, and generated updates.
- Persist incident records so they can be reviewed after the demo and retrieved
  for future incidents.

Response states:

- `detected`: signal received and incident record created.
- `triaging`: agents are collecting evidence and classifying impact.
- `mitigating`: an approved mitigation or recovery action is being prepared or
  executed.
- `monitoring`: mitigation has run and agents are checking whether the system
  recovered.
- `resolved`: the incident is no longer active and recovery evidence exists.
- `closed`: post-incident notes are complete or explicitly skipped.
- `blocked`: agents cannot proceed without human input.

Agent roles:

- Incident Commander:
  - owns the incident workflow and state transitions.
  - assigns work to other agents.
  - decides when to request human approval.
  - does not directly execute operational commands.
- Investigation Lead:
  - inspects alerts, logs, metrics, traces, Kubernetes resources, and recent
    agent actions.
  - summarizes likely cause and confidence.
  - recommends next actions to the Incident Commander.
- Operations Lead:
  - runs approved read-only diagnostics.
  - executes approved mitigation and recovery commands.
  - records command output and recovery evidence.
- Communications Lead:
  - drafts internal and stakeholder-facing status updates.
  - keeps updates aligned with incident state and known facts.
  - avoids claiming root cause or recovery before evidence exists.
- Scribe:
  - maintains the incident timeline.
  - records decisions, action owners, approvals, evidence links, and open
    questions.
  - prepares the post-incident report material.
- Human Operator:
  - approves destructive or high-risk actions.
  - provides guidance when the agents are blocked.
  - can override state transitions and close an incident.

Tooling and data sources:

- Prometheus or Grafana alert state.
- Grafana dashboards and datasource APIs when available.
- Kubernetes read APIs for Pods, Deployments, Services, Endpoints, Events,
  ConfigMaps, and Logs.
- Repository-defined incident scripts under `chaos/`.
- Repository-defined recovery scripts under `chaos/`.
- Incident database or durable store for records, timeline, and decisions.
- Optional runbook files stored in the repository.

Guardrails:

- Read-only inspection is allowed by default.
- Write actions require an explicit allowlist.
- Destructive actions require human approval unless they are pre-approved for a
  named demo incident.
- Agents must record the command, reason, approver, result, and timestamp for
  every write action.
- Agents must not request arbitrary shell access as a normal operating mode.
- Agents must stop and ask for human input when confidence is low or the next
  step could make the incident worse.

Observability:

- Each agent emits structured logs for decisions, actions, tool calls, and
  errors.
- The system records incident state transitions and status updates.
- The system exposes a dashboard or API for human operators to inspect active
  incidents, agent assignments, timeline entries, decisions, and pending
  approvals.
- Agent system health is observable through Kubernetes status and application
  metrics.

Human interaction:

- The system can request approval before a protected action.
- The system can ask for guidance when it cannot identify a safe next step.
- The system can accept a manual incident creation request.
- The system can accept a request to generate a post-incident report.
- The system can accept a manual close or reopen decision.

Post-incident review:

- Generate a report containing summary, impact, timeline, detected signals,
  suspected cause, actions taken, recovery evidence, unresolved questions, and
  follow-up recommendations.
- Link the report to the incident record.
- Store reports in a retrievable form for later comparison.

Learning from past incidents:

- Retrieve previous incidents by incident type, service, symptom, and action.
- Surface similar prior incidents during triage.
- Reuse known recovery evidence and runbook hints without automatically
  executing old actions.
- Keep learning advisory-only for the demo system.

## Demo System Scope

The demo system should support a reliable end-to-end incident response flow:

- Detect one known alert or manually seeded incident that corresponds to a
  Story 4 injected incident.
- Create an incident record.
- Assign Incident Commander, Investigation Lead, Operations Lead,
  Communications Lead, and Scribe roles.
- Gather evidence from Kubernetes and observability data.
- Propose one recovery action from `chaos/recover-incidents.sh`.
- Request approval before running recovery.
- Execute recovery after approval.
- Verify recovery with existing smoke checks or targeted status checks.
- Generate at least one internal status update and one post-incident summary.

## Acceptance Criteria

- The agent system runs inside the Kubernetes cluster.
- The system can be deployed and removed with repository-controlled commands.
- The system can create, update, persist, and retrieve incident records.
- The system can ingest a pre-configured alert, named injected incident, or
  manual incident signal.
- The system can deduplicate repeated signals into one active incident.
- The Incident Commander agent directs the response, delegates work, and owns
  unassigned roles by default. It does not directly fix code or run
  operational commands.
- The Investigation Lead can gather evidence from Kubernetes and observability
  sources.
- The Operations Lead can inspect the system, run approved commands, and apply
  mitigation or recovery.
- The Communications Lead creates stakeholder and customer-facing status
  updates based on known facts.
- The Scribe records decisions, actions, approvals, evidence, and timeline
  entries.
- The system requests human approval before destructive or high-risk actions.
- The system can enter `blocked` when it cannot safely continue.
- The system records all decisions, actions, command outputs, and status
  updates for later review.
- The system can generate a post-incident report from the stored incident
  record.
- The demo flow works against at least one Story 4 incident and one
  scripted recovery path.

## Implementation Notes

- Build the demo around an explicit, reliable incident loop before adding
  broader autonomy.
- Prefer explicit state machines over free-form agent coordination.
- Keep role responsibilities small enough that each agent can be tested in
  isolation.
- Define which commands the Operations Lead is allowed to run before enabling
  any write action.
- Prefer explicit approvals or guardrails for destructive actions.
- Keep the agent protocol observable so demos can show what each role did.
- Use the existing `observability` namespace for platform signals, but deploy
  the agent system in its own namespace unless there is a strong reason not to.
- Keep local and Alibaba Cloud behavior aligned; cloud-specific permissions
  should be additive and documented.

## Open Questions

- Which exact OpenAI-compatible model provider should be used for the default
  local and cloud demo?
- Which external git repository should receive incident record syncs?
- Which authentication mode should protect the operator UI in the cloud demo?

## Design Review

Reviewed gaps:

- The design now separates incident injection from recovery, so the agent system
  should call `chaos/recover-incidents.sh` only after approval. It should not
  call `chaos/incidents.sh` as part of mitigation.
- The Delivery Plan covered configuration, records, backend, agents, and UI,
  but did not explicitly cover Kubernetes packaging, RBAC, smoke tests, and
  observability of the agent system itself. That is now split into a dedicated
  delivery story.
- The demo system needs deterministic behavior more than broad autonomy. Use
  one process with logical roles and a shared queue before considering separate
  deployments or a workflow engine.
- Markdown incident records on a PVC are acceptable for the demo, but concurrent
  updates must go through an append-only service API so agents do not write the
  files directly.
- Approval should be API-backed and visible in the web UI. CLI approval can be
  added later, but should not be the primary interface for the demo.
- Alert ingestion should support manual incident creation first and then
  polling or receiving pre-configured Grafana/Prometheus alert state.
- The demo's primary end-to-end incident should use a low-risk, fully
  recoverable Story 4 scenario such as `frontend-service-selector-invalid`.

Delivery stories created from this design:

- [Story 8: Define agent system configuration](008-define-agent-system-configuration.md)
- [Story 9: Define incident record format](009-define-incident-record-format.md)
- [Story 10: Build incident record management service](010-build-incident-record-management-service.md)
- [Story 11: Build multi-agent orchestrator](011-build-multi-agent-orchestrator.md)
- [Story 12: Build incident management web UI](012-build-incident-management-web-ui.md)
- [Story 13: Deploy and verify the agent system](013-deploy-and-verify-the-agent-system.md)

## Out of Scope

- Fully autonomous production remediation.
- Arbitrary shell access without guardrails.
- Customer notification integrations beyond generated status updates.
- General-purpose ticketing, paging, or chat integrations.
- Automated code changes or application redeployments.
- Multi-tenant incident management.

## Delivery Plan

This original delivery plan has been reviewed and split into Stories 8-13. Keep
this section as the design source for those stories.

- Implement the configuration file.
  - Key decisions:
    - Use YAML.
  - ACC: The system can read a configuration file that defines data sources,
    incident types, state machine, agent roles, command allowlists and the other
    system-wide configs (like data store, cache, etc.)

- Implement the incident record format.
  - Key decisions:
    - Every update should start with a timestamp and the agent role that made
      the update.
    - The title of the incident should start with the timestamp of the first
      signal received and its type, e.g.
      `2024-06-01T12:00:00-frontend-outage`.
  - ACC:
    - The incident record format is defined and is demonstrated to be working
      by manually walking through the incident lifecycle and showing that the
      record is able to document everything.

- Implement the incident record management service.
  - Key decisions:
    - The incident record is stored in Markdown format into a dedicated folder
      mounted to a PVC.
    - The incident record can be updated by the agents and the updates are persisted.
    - Implement an update hook to sync the incident record to an external
      store. In our implementation, every update is eventually committed and
      pushed to a remote git repository.
    - Besides record-level CRUD APIs, the service should also provide an
      append-only API for the agents to append their updates to the incident
      record, with careful handling for concurrent updates.
    - Use Python FastAPI.
  - ACC:
    - The backend service that provides CRUD APIs for the incident records
      should be ready so that agents and the frontend are able to consume it.

- Implement the multi-agent system.
  - Key decisions:
    - All agents live in a single process and communicate through a shared in-memory queue.
    - The agents are implemented as a state machine that can be driven by the incident record updates.
    - Use OpenTelemetry to instrument the agents and the incident record management service.
    - Use OpenAI Python SDK.
    - Use third-party OpenAI-compatible LLMs.
    - Provides APIs for the frontend to query the current state of the incident and the agents.
    - The system only comes with the knowledge of the Kubernetes cluster and the deployed workloads initially.
    - The agents should be able to retrieve and load incident records and
      external knowledge sources, such as runbooks and previous incidents, into
      context to improve their decision making.

- Implement a web UI.
  - Key decisions:
    - Use React, Tailwind and shadcn styles.
  - ACC:
    - The web UI should be able to show the current state of the incident and
      the agents, and allow the human operator to approve or reject the
      proposed actions.
    - The web UI should be able to list all the incidents and allow the human
      operator to view the incident records and the post-incident reports.
