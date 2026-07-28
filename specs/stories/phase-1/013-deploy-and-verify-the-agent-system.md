# Story 13: Deploy and verify the agent system

Status: Done

Goal:

Deploy, observe, and smoke-test the multi-agent incident management system for
the phase 1 local demo.

Scope:

- Run the record service and web UI through repository-controlled local
  foreground commands.
- Run the orchestrator loop through repository-controlled local foreground
  commands.
- Connect the local orchestrator to Prometheus, Kubernetes, and the record
  service.
- Add smoke checks for service readiness, API health, UI build health, record
  validation, and the demo incident workflow.
- Keep local teardown explicit and avoid deleting incident state unless the
  operator requests it.
- Carry cluster-hosted packaging and cloud alignment into phase 2.

Acceptance criteria:

- The agent system runs for the local demo with repository-controlled commands:
  `make serve local`, `make agents local`, and `make seed local`.
- The record service, orchestrator, and UI are usable after local deployment.
- `make validate` covers Python tests, config validation, incident record
  validation, Python compilation, and UI build.
- A local operator can create or seed an incident, drive the demo workflow, and
  verify the incident record was persisted.
- Cluster-hosted deployment is ready to be planned as phase 2 cloud and
  packaging work.

Implementation notes:

- Keep RBAC narrow and explicit.
- Do not grant broad cluster-admin permissions.
- Prefer namespace-scoped permissions where possible.
- Make any cloud-specific differences explicit in values files.

Out of scope:

- Phase 1 Kubernetes manifests or Helm packaging for the agent services.
- Production-grade scaling and high availability.
- Cloud-specific optimization beyond what Story 7 owns.

Completion notes:

- `make serve local` starts the record API and React UI.
- `make agents local` starts the single-process orchestrator against local
  Prometheus and the record service.
- `make seed local` creates demo records explicitly when needed.
- `make validate` verifies the agent configuration, incident record format,
  Python modules, tests, and UI build.
- Kubernetes-native packaging, RBAC manifests, service accounts, and cloud
  alignment are intentionally deferred to phase 2.
