# Story 6: Demonstrate an end-to-end incident response

Status: Done

Goal:

Create a repeatable demo that proves the lab works from setup through incident
resolution.

Acceptance criteria:

- A fresh checkout can run the documented setup path.
- The demo deploys the cluster, applications, observability stack, chaos tooling,
  and agents.
- A named incident scenario can be injected.
- The observability stack shows the incident.
- The agents detect the incident, coordinate response, perform a mitigation, and
  produce status updates.
- The environment can be torn down after the demo.

Implementation notes:

- This story should reuse the earlier stories rather than add new components.
- Capture the expected demo script as documentation.
- Keep the demo short and reliable.

Out of scope:

- Polished product UI.
- Multiple incident scenarios in the end-to-end demo.

Completion notes:

- The local demo path is documented in `README.md`: `make up local`, `make
  ports-forward local`, `make serve local`, optional `make seed local`, `make
  agents local`, incident injection, recovery, verification, and teardown.
- The demo deploys the minikube cluster, OpenTelemetry Demo, observability
  stack, incident injection scripts, record service, web UI, and local
  orchestrator loop.
- The phase 1 demo supports the incident record workflow end to end through the
  operator UI: activity inspection, approvals, status updates, recovery record
  handling, post-mortem generation, and runbook generation/loading.
- Cloud and cluster-hosted packaging hardening are carried into phase 2 rather
  than blocking the phase 1 local demo closure.
