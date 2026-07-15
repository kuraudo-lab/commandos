# Story 13: Deploy and verify the agent system

Goal:

Package, deploy, observe, and smoke-test the multi-agent incident management
system inside the Kubernetes lab.

Scope:

- Create Kubernetes manifests or Helm packaging for the record service,
  orchestrator, UI, PVCs, ConfigMaps, Secrets references, ServiceAccounts,
  Roles, RoleBindings, and Services.
- Deploy the system into its own namespace unless a later implementation
  decision says otherwise.
- Configure minimal RBAC for Kubernetes read APIs and approved recovery
  actions.
- Connect the agent system to the observability stack.
- Add smoke checks for service readiness, API health, UI health, and one narrow
  incident workflow.
- Add teardown steps that remove the agent system without affecting the demo
  applications or observability stack.
- Keep local and Alibaba Cloud deployment paths aligned.

Acceptance criteria:

- The agent system runs inside the Kubernetes cluster.
- The system can be deployed and removed with repository-controlled commands.
- The record service, orchestrator, and UI are healthy after deployment.
- The system emits logs, metrics, or traces visible through the observability
  stack.
- A smoke test can create a manual incident, drive it through the MVP workflow,
  and verify the incident record was persisted.
- The deployment can run locally on minikube and is ready for Story 7 cloud
  hardening.

Implementation notes:

- Keep RBAC narrow and explicit.
- Do not grant broad cluster-admin permissions.
- Prefer namespace-scoped permissions where possible.
- Make any cloud-specific differences explicit in values files.

Out of scope:

- Production-grade scaling and high availability.
- Cloud-specific optimization beyond what Story 7 owns.
