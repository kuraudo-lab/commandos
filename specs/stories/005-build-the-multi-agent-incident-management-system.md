# Story 5: Build the multi-agent incident management system

Goal:

Build a multi-agent system that detects incidents, coordinates response, executes
mitigation steps, and communicates status.

Acceptance criteria:

- The agent system runs inside the Kubernetes cluster.
- An incident commander agent directs the response, delegates work, and owns
  unassigned roles by default. It does not directly fix code.
- An operations lead agent can inspect the system, run approved commands, and
  apply mitigation or fixes.
- A communications lead agent creates stakeholder and customer-facing status
  updates.
- When an alert or incident signal is detected, the agents create an incident
  record and progress it through response states.
- The system records decisions, actions, and status updates for later review.

Implementation notes:

- Start with a narrow incident loop before adding more autonomy.
- Define which commands the operations lead is allowed to run.
- Prefer explicit approvals or guardrails for destructive actions.
- Keep the agent protocol observable so demos can show what each role did.

Out of scope:

- Fully autonomous production remediation.
- Arbitrary shell access without guardrails.
- Customer notification integrations beyond generated status updates.
