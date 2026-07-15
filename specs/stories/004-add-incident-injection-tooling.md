# Story 4: Add incident injection tooling

Goal:

Provide repeatable ways to inject faults into the sample applications and
cluster so the incident response system can be tested.

Acceptance criteria:

- A developer can trigger named incident scenarios with one command.
- The first scenarios create faults that Kubernetes cannot repair
  automatically and that require an explicit external recovery action.
- The first scenarios include deletion of selected Kubernetes resources such as
  Services or Ingresses.
- Database table deletion or corruption is supported once the selected demo
  application has a real relational database dependency.
- Each scenario has a clear start, expected signal, and cleanup path.
- Incident injection works locally on minikube and in Alibaba Cloud where
  practical.
- The injected incident is visible through the observability stack.

Implementation notes:

- Use simple repository-owned scripts first. Keep Chaos Mesh, LitmusChaos, and
  ChaosBlade as later options if the demo needs network, DNS, IO, or stress
  faults.
- Avoid Pod deletion as a primary incident because Kubernetes controllers can
  usually recreate Pods automatically.
- Prefer deleting Services, Ingresses, config objects, or business data because
  these require Helm, manifest reapply, data restore, or another explicit
  external action to recover.
- Keep scenarios deterministic enough for demos and regression tests.
- Store scenario definitions as code under the `chaos` subproject.

Candidate incidents:

- `frontend-service-delete`: delete `service/frontend-proxy` in `otel-demo`.
  The demo frontend and local port-forward path remain broken until the Helm
  release is reconciled.
- `frontend-service-selector-invalid`: patch `service/frontend-proxy` with an
  invalid selector. The Service still exists, but it has no endpoints, which is
  a useful incident shape for diagnostics.
- `checkout-service-delete`: delete `service/checkout` in `otel-demo`. The
  frontend can still run, but checkout flows fail until the Helm release is
  reconciled.
- `postgres-service-delete`: delete `service/postgresql` in `otel-demo`.
  Database-backed services fail while the PostgreSQL Pod itself can remain
  healthy.
- `valkey-service-delete`: delete `service/valkey-cart` in `otel-demo`.
  Cart-related flows fail while the Valkey Pod itself can remain healthy.
- `collector-service-delete`: delete
  `service/observability-otel-collector` in `observability`. Telemetry export
  from the demo remains broken until the collector Helm release is reconciled.
- `collector-service-selector-invalid`: patch
  `service/observability-otel-collector` with an invalid selector. Demo
  telemetry export fails while the collector Pod still looks healthy.
- `postgres-table-drop`: drop a selected PostgreSQL business table after the
  target app and table are confirmed. The application remains functionally
  broken until schema/data restore runs.
- `postgres-table-rename`: rename a selected PostgreSQL business table instead
  of dropping it. This is easier to recover during demos because the original
  data remains available.
- `redis-keyspace-flush`: remove selected Redis or Valkey state after the
  user-visible failure mode is confirmed. Recovery requires explicit cache
  rebuild, data restore, or service workflow rerun.
- `feature-flag-config-invalid`: patch the feature flag ConfigMap with invalid
  JSON or an incorrect flag value. Recovery requires restoring the known-good
  ConfigMap and restarting or reloading affected workloads if needed.
- `ingress-delete`: delete the external access Ingress once an Ingress is part
  of the local or cloud access path. Recovery requires manifest or Helm
  reconciliation.

Research:

- Tool selection research was removed. Story 4 is implemented with
  repository-owned scripts instead of a dedicated chaos engineering tool.

Scripts:

- `chaos/incidents.sh list`: list supported incident names.
- `chaos/incidents.sh inject <incident>`: inject one incident.
- `chaos/incidents.sh status <incident>`: inspect one incident.
- `chaos/recover-incidents.sh list`: list recoverable incident names.
- `chaos/recover-incidents.sh recover <incident>`: recover one incident.
- `chaos/recover-incidents.sh status <incident>`: inspect one incident from
  the recovery side.
- `chaos/test-incidents.sh <incident>`: inject one incident and show its status.
- `chaos/test-incidents.sh --all`: inject every supported incident that exists
  in the current local deployment; `ingress-delete` is skipped until the
  deployment has an Ingress. This intentionally does not recover anything.

Defaults:

- PostgreSQL table incidents target `reviews.productreviews` when it exists.
  Override with `PG_TABLE=schema.table`.
- Valkey key deletion targets the whole current database by default. Override
  with `VALKEY_KEY_PATTERN=<pattern>`.
- Ingress deletion requires either an existing Ingress in `APP_NAMESPACE` or an
  explicit `INGRESS_NAMESPACE` / `INGRESS_NAME`.

Out of scope:

- Broad chaos engineering coverage.
- Destructive tests that risk persistent cloud resources or data.
