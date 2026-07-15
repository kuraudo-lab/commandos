# Story 5: Build the multi-agent incident management system

Goal:

Build a Kubernetes-hosted multi-agent system that detects incidents,
coordinates response, executes approved mitigation steps, communicates status,
and preserves an auditable record of the response.

The first implementation should be a narrow, reliable incident loop for the
demo environment. It should not try to be a generic production SRE platform.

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
- Keep learning advisory-only for the first implementation.

## MVP Scope

The first implementation should support one reliable end-to-end flow:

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
- The first demo flow works against at least one Story 4 incident and one
  scripted recovery path.

## Implementation Notes

- Start with a narrow incident loop before adding more autonomy.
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

- Which runtime should host the agents: one service with multiple logical
  roles, separate deployments per role, or a workflow engine plus workers?
- Which durable store should hold incident records for the demo: PostgreSQL,
  SQLite on a PVC, or a Kubernetes-native resource?
- Should approvals be handled through a simple web UI, API endpoint, CLI, or
  Kubernetes custom resource?
- Should alert ingestion pull from Grafana/Prometheus APIs or receive webhook
  notifications?
- Which Story 4 incident should be the first supported end-to-end scenario?

## Out of Scope

- Fully autonomous production remediation.
- Arbitrary shell access without guardrails.
- Customer notification integrations beyond generated status updates.
- General-purpose ticketing, paging, or chat integrations.
- Automated code changes or application redeployments.
- Multi-tenant incident management.
