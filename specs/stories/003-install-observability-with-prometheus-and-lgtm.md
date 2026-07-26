# Story 3: Install observability with Prometheus and LGTM

Goal:

Collect metrics, logs, and traces from the lab so incidents can be detected and
investigated.

Acceptance criteria:

- Prometheus scrapes metrics from Kubernetes and the sample applications.
- The LGTM stack collects and visualizes logs, metrics, and traces.
- Grafana dashboards show cluster health, service health, and incident signals.
- Alerting rules exist for at least the first incident scenarios.
- The agent system can query the observability data it needs.

Implementation notes:

- Deploy the local observability stack with:

  ```sh
  make up local
  ```

  This creates the independent `observability` namespace and deploys:
  - Loki with the official Grafana Loki Helm chart in single-binary mode.
  - Tempo with the official Grafana Tempo Helm chart in single-binary mode.
  - Prometheus with the official Prometheus Community Helm chart.
  - An OpenTelemetry Collector gateway/daemonset with the official
    OpenTelemetry Collector Helm chart.
  - Grafana with the official Grafana Helm chart.

- Check observability status with:

  ```sh
  make status local
  ```

- Run observability smoke checks with:

  ```sh
  make verify local
  ```

  The smoke test verifies component rollouts, Grafana/Prometheus/Loki/Tempo
  health endpoints, Prometheus query API, Loki labels API, Tempo search API, and
  Grafana datasource provisioning.

- Access the Story 3 Grafana instance with:

  ```sh
  make ports-forward local
  ```

  Then open `http://localhost:3000` and log in with `admin` / `admin`.

- To open both the demo app and the Story 3 Grafana with one command, run:

  ```sh
  make ports-forward local
  ```

  This forwards the demo frontend to `http://localhost:8080` and Grafana to
  `http://localhost:3000`; Prometheus is available at `http://localhost:9090`
  and Mimir is available at `http://localhost:9009`. Press `Ctrl-C` to stop the
  forwards.

- The Story 3 Grafana is separate from the Grafana bundled inside the
  OpenTelemetry Demo. Use the Story 3 Grafana for incident-management views.

- The local profile keeps Prometheus for scraping and alert rules, then
  remote-writes metrics to a single-process Mimir deployment. Grafana uses Mimir
  as its default Prometheus-compatible datasource, and Tempo service graph and
  span metrics are also remote-written to Mimir.

- The local OpenTelemetry Demo is connected to the observability namespace with:

  ```sh
  make up local
  ```

  This applies `apps/opentelemetry-demo/values-observability.yaml`, which
  forwards demo collector traces, metrics, and logs to
  `observability-otel-collector.observability.svc.cluster.local:4317`.

- The same overlay disables the demo chart's bundled Grafana, Prometheus,
  Jaeger, and OpenSearch. After Story 3 is deployed, the canonical observability
  surfaces are the independent services in the `observability` namespace. This
  removes four duplicate runtime components from `otel-demo` while keeping the
  business services, PostgreSQL, Valkey-compatible cart storage, Kafka, load
  generator, and frontend proxy running.

- Logs are also collected from Kubernetes pod log files by the observability
  OpenTelemetry Collector and exported to Loki. Metrics are exported to the
  Story 3 Prometheus OTLP receiver and then remote-written to Mimir. Traces are
  exported to Tempo, and Tempo-generated metrics are remote-written to Mimir.

- Dashboards are provisioned as code through
  `observability/grafana/values-local.yaml`. The initial dashboard is
  `Kuraudo Lab Incident Overview` under the `Kuraudo Lab` folder.

- Alert rules are provisioned as Prometheus datasource-managed rules through
  `observability/prometheus/values-local.yaml`. They do not configure any
  receiver yet; they are intended to be visible in Grafana and to provide a
  stable interface for the later agentic incident-management system.

- Tear down the observability stack with:

  ```sh
  make down local
  ```

  This first reconnects the OpenTelemetry Demo to its local-only values and then
  uninstalls the Story 3 observability releases.

- Use Helm charts for Prometheus and LGTM components.
- Keep retention and resource usage low in the local profile.
- Define dashboards and alert rules as code.
- Current agent query surfaces for later stories:
  - Grafana API for dashboards, datasource health, and alert-rule discovery.
  - Prometheus API for metrics and datasource-managed alert states.
  - Loki API for pod and application logs.
  - Tempo API for trace search and trace detail.
  - A thin internal adapter can still be added later if direct API access makes
    agent behavior too coupled to vendor-specific APIs.

Out of scope:

- Enterprise observability governance.
- Long-term metrics or log retention.
