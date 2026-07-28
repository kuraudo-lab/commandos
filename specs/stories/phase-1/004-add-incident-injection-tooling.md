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

Prometheus signals:

- Blackbox probes are defined in
  `observability/prometheus/values-local.yaml` and executed through the
  `observability-blackbox-exporter` release.
- The probes intentionally target user-visible HTTP paths and network endpoints:
  frontend `/`, frontend `/loadgen/`, frontend `/feature/`, checkout TCP,
  PostgreSQL TCP, Valkey TCP, and the OpenTelemetry collector OTLP TCP ports.
- Alerts are intentionally defined at the symptom level. For example,
  `FrontendProxyUnreachable` can be caused by a deleted Service, an invalid
  selector, an Ingress problem, or a different routing fault. The agent should
  investigate Kubernetes state from the blackbox/business symptom instead of
  receiving an alert that directly names the injected breakage.
- Current alert names used by the agent configuration:
  `FrontendProxyUnreachable`, `FrontendLoadGeneratorUnavailable`,
  `FrontendFeatureFlagsUnavailable`, `CheckoutEndpointUnavailable`,
  `PostgresEndpointUnavailable`, `ValkeyEndpointUnavailable`,
  `TelemetryIngestUnavailable`, `DemoHttpServerErrorsHigh`,
  `KuraudoOtelDemoTelemetryMissing`, `KuraudoPostgresTelemetryMissing`, and
  `KuraudoValkeyTelemetryMissing`.

Incident commands:

| Incident | Inject | Expected Prometheus signal | Status | Recovery |
| --- | --- | --- | --- | --- |
| `frontend-service-delete` | `chaos/incidents.sh inject frontend-service-delete` | `FrontendProxyUnreachable`; `FrontendLoadGeneratorUnavailable`; `FrontendFeatureFlagsUnavailable` | `chaos/incidents.sh status frontend-service-delete` | `chaos/recover-incidents.sh recover frontend-service-delete` |
| `frontend-service-selector-invalid` | `chaos/incidents.sh inject frontend-service-selector-invalid` | `FrontendProxyUnreachable`; `FrontendLoadGeneratorUnavailable`; `FrontendFeatureFlagsUnavailable` | `chaos/incidents.sh status frontend-service-selector-invalid` | `chaos/recover-incidents.sh recover frontend-service-selector-invalid` |
| `checkout-service-delete` | `chaos/incidents.sh inject checkout-service-delete` | `CheckoutEndpointUnavailable`; possible checkout-flow errors in application metrics | `chaos/incidents.sh status checkout-service-delete` | `chaos/recover-incidents.sh recover checkout-service-delete` |
| `postgres-service-delete` | `chaos/incidents.sh inject postgres-service-delete` | `PostgresEndpointUnavailable`; `KuraudoPostgresTelemetryMissing`; possible `DemoHttpServerErrorsHigh` | `chaos/incidents.sh status postgres-service-delete` | `chaos/recover-incidents.sh recover postgres-service-delete` |
| `valkey-service-delete` | `chaos/incidents.sh inject valkey-service-delete` | `ValkeyEndpointUnavailable`; `KuraudoValkeyTelemetryMissing`; possible cart-flow errors | `chaos/incidents.sh status valkey-service-delete` | `chaos/recover-incidents.sh recover valkey-service-delete` |
| `collector-service-delete` | `chaos/incidents.sh inject collector-service-delete` | `TelemetryIngestUnavailable`; `KuraudoOtelDemoTelemetryMissing` | `chaos/incidents.sh status collector-service-delete` | `chaos/recover-incidents.sh recover collector-service-delete` |
| `collector-service-selector-invalid` | `chaos/incidents.sh inject collector-service-selector-invalid` | `TelemetryIngestUnavailable`; `KuraudoOtelDemoTelemetryMissing` | `chaos/incidents.sh status collector-service-selector-invalid` | `chaos/recover-incidents.sh recover collector-service-selector-invalid` |
| `postgres-table-drop` | `chaos/incidents.sh inject postgres-table-drop` | Possible `DemoHttpServerErrorsHigh`; database object absence must be confirmed during investigation | `chaos/incidents.sh status postgres-table-drop` | `chaos/recover-incidents.sh recover postgres-table-drop` |
| `postgres-table-rename` | `chaos/incidents.sh inject postgres-table-rename` | Possible `DemoHttpServerErrorsHigh`; database object absence must be confirmed during investigation | `chaos/incidents.sh status postgres-table-rename` | `chaos/recover-incidents.sh recover postgres-table-rename` |
| `redis-keyspace-flush` | `chaos/incidents.sh inject redis-keyspace-flush` | Possible cart-flow errors after a user workflow touches missing state | `chaos/incidents.sh status redis-keyspace-flush` | `chaos/recover-incidents.sh recover redis-keyspace-flush` |
| `feature-flag-config-invalid` | `chaos/incidents.sh inject feature-flag-config-invalid` | `FrontendFeatureFlagsUnavailable`; possible application errors after flagd restarts | `chaos/incidents.sh status feature-flag-config-invalid` | `chaos/recover-incidents.sh recover feature-flag-config-invalid` |
| `ingress-delete` | `chaos/incidents.sh inject ingress-delete` | External path unavailable when an Ingress is part of the access path; local minikube without Ingress skips this scenario | `chaos/incidents.sh status ingress-delete` | `chaos/recover-incidents.sh recover ingress-delete` |

To inject every scenario supported by the current deployment:

```sh
chaos/test-incidents.sh --all
```

Out of scope:

- Broad chaos engineering coverage.
- Destructive tests that risk persistent cloud resources or data.
