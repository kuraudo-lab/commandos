# Agentic Incident Management

Build a reproducible lab for agentic incident management on Kubernetes.

The lab should run locally on minikube for development and on Alibaba Cloud for
cloud demonstrations. It should deploy sample services, observability tooling,
incident injection tools, and a multi-agent incident response system in the same
cluster.

## Demo

Use this local pipeline when you want the current demo to be fully ready on
minikube.

If your network needs the local proxy, export it first:

```sh
export https_proxy=http://127.0.0.1:7897
export http_proxy=http://127.0.0.1:7897
export all_proxy=socks5://127.0.0.1:7897
```

Build or update the full local demo with one command:

```sh
make local-ready MINIKUBE_HTTP_PROXY=http://host.minikube.internal:7897
```

This command runs the local setup as a single ordered pipeline:

1. Checks or installs minikube.
2. Checks or installs the selected minikube driver dependency.
3. Checks or installs Helm.
4. Starts the `kuraudo-lab` minikube profile.
5. Deploys the independent `observability` namespace.
6. Deploys the OpenTelemetry Demo in `otel-demo` and connects it to the
   observability stack.
7. Runs the demo and observability smoke checks.

After `make local-ready` succeeds, open the demo and Grafana with:

```sh
make local-port-forward
```

Then use:

- Demo app: `http://localhost:8080/`
- Load Generator: `http://localhost:8080/loadgen/`
- Feature Flags: `http://localhost:8080/feature/`
- Grafana: `http://localhost:3000/` with `admin` / `admin`

`make local-port-forward` is intentionally separate because it is a long-running
foreground command. Press `Ctrl-C` to stop both forwards.

To verify an already-running local demo without reinstalling or redeploying:

```sh
make verify
```

To tear down the local minikube lab:

```sh
make local-down
```

## Requirements

- The whole environment can be set up and torn down with one command to control
  cloud spend.
- Local development should work on minikube before using Alibaba Cloud.
- Each major component should live in its own subproject because this repository
  is a monorepo.
- Cloud infrastructure should prefer Alibaba Cloud for lower-cost PoC
  deployments.
- The system should be demonstrable end-to-end: deploy services, inject an
  incident, detect it, coordinate a response, and record status updates.

## Proposed Subprojects

- `infra`: Terraform code for Alibaba Cloud resources and Kubernetes access.
- `apps`: sample applications and Helm values used as incident targets.
- `observability`: Prometheus and LGTM stack configuration.
- `chaos`: incident injection tools and scenarios.
- `agents`: multi-agent incident management system.
- `platform`: shared Makefile targets, scripts, and environment conventions.

## Story Status

| Story | Title | Status | Notes |
| --- | --- | --- | --- |
| 0.1 | Run the system locally on minikube | Done | `make local-up` and `make local-status` are verified with the qemu2 driver. |
| 0.2 | Provide one-command workflows with Makefile targets | In progress | Local orchestration is covered by `make local-ready`, `make verify`, `make local-port-forward`, and `make local-down`; cloud orchestration is still pending. |
| 1 | Provision a Kubernetes cluster on Alibaba Cloud | Planned | Not started. |
| 2 | Deploy sample applications and services with Helm | Done | OpenTelemetry Demo deploys through Helm and `make apps-smoke` is verified locally. |
| 3 | Install observability with Prometheus and LGTM | Done | Independent `observability` namespace deploys Grafana, Loki, Tempo, Prometheus, and an OTel collector; `make observability-smoke` is verified. Local metrics use Prometheus rather than Mimir to fit the minikube profile. |
| 4 | Add incident injection tooling | Planned | Not started. |
| 5 | Build the multi-agent incident management system | Planned | Not started. |
| 6 | Demonstrate an end-to-end incident response | Planned | Not started. |

## Stories

### Story 0.1: Run the system locally on minikube

Goal:

Create a local development path that can run the core lab on minikube without
requiring Alibaba Cloud.

Acceptance criteria:

- A developer can create a minikube cluster with a documented command.
- The minikube profile, driver, CPU, memory, disk size, Kubernetes version, and
  extra minikube arguments can be configured through Makefile parameters.
- The local minikube cluster can be created without Docker Desktop.
- The local cluster status can be checked through the Makefile.
- The active minikube profile and kubectl context are set to the project
  profile after startup.
- The local setup is documented well enough for a fresh checkout.

Implementation notes:

- Check and install minikube with:

  ```sh
  make install-minikube
  ```

- Check and install the selected local minikube driver dependency with:

  ```sh
  make install-local-driver
  ```

- Start the local cluster with:

  ```sh
  make local-up
  ```

- Check the local cluster with:

  ```sh
  make local-status
  ```

  The `local-up` target sets both the active minikube profile and kubectl
  context to `kuraudo-lab`. If diagnosing manually, prefer
  `minikube status --profile=kuraudo-lab` over bare `minikube status`.

- Override minikube startup parameters when needed:

  ```sh
  make local-up \
    MINIKUBE_PROFILE=kuraudo-lab \
    MINIKUBE_DRIVER=qemu2 \
    MINIKUBE_CPUS=4 \
    MINIKUBE_MEMORY=8192 \
    MINIKUBE_DISK_SIZE=40g
  ```

- Optional parameters:
  - `MINIKUBE_KUBERNETES_VERSION`: passes `--kubernetes-version` to minikube.
  - `MINIKUBE_EXTRA_ARGS`: passes additional arguments to `minikube start`.
  - `MINIKUBE_HTTP_PROXY`: passes HTTP/HTTPS proxy settings into the minikube
    container runtime for pulling images from inside the VM.
  - `MINIKUBE_NO_PROXY`: overrides the no-proxy list passed into the minikube
    container runtime.

- If the host needs a local proxy for image pulls, use the host alias that is
  reachable from inside the minikube VM instead of `127.0.0.1`:

  ```sh
  export https_proxy=http://127.0.0.1:7897
  export http_proxy=http://127.0.0.1:7897
  export all_proxy=socks5://127.0.0.1:7897

  make local-up MINIKUBE_HTTP_PROXY=http://host.minikube.internal:7897
  ```

  `127.0.0.1` inside the minikube VM is the VM itself, not the macOS host.

- The default local driver is `qemu2`. Use `MINIKUBE_DRIVER=docker` only when
  Docker Desktop or another Docker provider is installed and available on PATH.

- Keep local resource requests small enough for a laptop.
- Use the same Helm charts and manifests as the cloud path where practical.
- Prefer configuration overlays instead of duplicating manifests.

Out of scope:

- Production-grade local security.
- Full parity with Alibaba Cloud networking and load balancers.

### Story 0.2: Provide one-command workflows with Makefile targets

Goal:

Create a Makefile that can set up, update, verify, and tear down the whole lab
or selected components.

Acceptance criteria:

- `make local-up` starts the minikube-based lab.
- `make local-ready` installs/checks local prerequisites, starts minikube,
  deploys the demo and observability stack, and verifies the local demo.
- `make local-down` removes the local lab resources.
- `make cloud-up` provisions the Alibaba Cloud lab.
- `make cloud-down` tears down cloud resources to control cost.
- `make verify` runs basic health checks against the deployed system.
- Targets are composable, so a developer can deploy only infrastructure,
  applications, observability, chaos tooling, or agents.

Implementation notes:

- Local demo pipeline:

  ```sh
  make local-ready MINIKUBE_HTTP_PROXY=http://host.minikube.internal:7897
  make local-port-forward
  ```

- `make local-ready` intentionally does not run port-forwarding because
  port-forwarding is a foreground access command, not a readiness step.
- `make verify` runs both `apps-smoke` and `observability-smoke`.
- Keep expensive cloud operations explicit.
- Print the active environment and target cluster before destructive actions.
- Use the Makefile as orchestration, not as the place for complex logic.

Out of scope:

- A full CI/CD pipeline.
- Automatic scheduling for nightly shutdown.

### Story 1: Provision a Kubernetes cluster on Alibaba Cloud

Goal:

Provision a cost-conscious Kubernetes cluster on Alibaba Cloud with Terraform.

Acceptance criteria:

- Terraform creates the required Alibaba Cloud resources for a Kubernetes lab
  cluster.
- The cluster can be recreated from a clean checkout.
- Terraform outputs the information needed to access the cluster, including
  kubeconfig retrieval instructions or automation.
- The infrastructure is idempotent and can be applied repeatedly without
  unexpected replacement.
- The destroy path removes billable resources used by the lab.

Implementation notes:

- Prefer ACK Basic unless the project later needs ACK Pro features.
- Keep node count and instance types configurable.
- Make region, cluster name, and environment name configurable.
- Track billable resources explicitly, especially ECS nodes, cloud disks, load
  balancers, NAT gateways, EIPs, and log/monitoring services.

Out of scope:

- Multi-region or high-availability production architecture.
- Long-lived production data storage.

### Story 2: Deploy sample applications and services with Helm

Goal:

Deploy an existing open source demo application that can produce meaningful
incidents for the agents to detect and manage.

Use the OpenTelemetry Astronomy Shop Demo as the first target application. It is
already designed as an observable microservice demo, has Kubernetes/Helm
deployment support, and includes realistic services and dependencies such as
frontend, cart, checkout, payment, shipping, product catalog, PostgreSQL,
Redis/Valkey-compatible cart storage, Kafka, load generation, Prometheus, and
Grafana.

Acceptance criteria:

- The OpenTelemetry Demo can be installed through its published Helm chart.
- Local and cloud deployments use separate Helm values overlays.
- The selected deployment includes PostgreSQL and Redis/Valkey-compatible
  storage so database and cache incidents can be demonstrated.
- The demo application's built-in load generator produces baseline traffic.
- The frontend is reachable after deployment.
- Smoke tests verify a normal user journey, such as browsing products, adding
  an item to the cart, and completing checkout.
- Services expose telemetry suitable for Story 3 observability work.
- At least three incident scenarios are supported by existing components:
  PostgreSQL failure or slowness, cart storage failure or latency, and checkout
  or payment service degradation.

Implementation notes:

- Start from the upstream OpenTelemetry Demo Helm chart instead of creating a
  custom business application.
- Install Helm with:

  ```sh
  make install-helm
  ```

- Deploy the local demo app stack with:

  ```sh
  make apps-up
  ```

- Check deployment status with:

  ```sh
  make apps-status
  ```

- Run smoke checks with:

  ```sh
  make apps-smoke
  ```

  This verifies the core rollouts, PostgreSQL, Valkey-compatible cart storage,
  Kafka, Prometheus, Grafana, OpenSearch, and the frontend proxy routes.

- The first local deployment may exceed the chart's Deployment progress
  deadline while minikube pulls all demo images. If pods continue moving from
  `ContainerCreating` to `Running`, wait for image pulls to finish and rerun
  `make apps-up`; Helm upgrades are idempotent for this release.

- Uninstall the demo app stack with:

  ```sh
  make apps-down
  ```

- Forward the demo frontend with:

  ```sh
  make apps-port-forward
  ```

- The initial local deployment uses
  `open-telemetry/opentelemetry-demo` chart version `0.40.9` and the overlay at
  `apps/opentelemetry-demo/values-local.yaml`.
- The local overlay disables Grafana's OpenSearch datasource plugin preinstall
  so local startup does not block on an in-pod plugin download. Story 3 can
  re-enable or replace that integration when the observability stack is expanded.
- When Story 3 observability is connected, the
  `apps/opentelemetry-demo/values-observability.yaml` overlay disables the
  OpenTelemetry Demo's bundled Grafana, Prometheus, Jaeger, and OpenSearch
  components to avoid duplicate LGTM-style services and reduce local resource
  usage.
- Keep local settings light enough for minikube by reducing replicas, storage,
  retention, and resource requests.
- Disable or shrink optional components if they make the local profile too
  heavy.
- Keep any project-specific changes as Helm values overlays or wrapper scripts,
  not as a fork of the upstream demo.
- Pin the Helm chart version once the first working deployment is verified.

Out of scope:

- Writing a new custom sample application for the first demo.
- Forking and maintaining the OpenTelemetry Demo unless a concrete blocker is
  found.
- Production hardening of the demo application.

### Story 3: Install observability with Prometheus and LGTM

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
  make observability-up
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
  make observability-status
  ```

- Run observability smoke checks with:

  ```sh
  make observability-smoke
  ```

  The smoke test verifies component rollouts, Grafana/Prometheus/Loki/Tempo
  health endpoints, Prometheus query API, Loki labels API, Tempo search API, and
  Grafana datasource provisioning.

- Access the Story 3 Grafana instance with:

  ```sh
  make observability-port-forward
  ```

  Then open `http://localhost:3000` and log in with `admin` / `admin`.

- To open both the demo app and the Story 3 Grafana with one command, run:

  ```sh
  make local-port-forward
  ```

  This forwards the demo frontend to `http://localhost:8080` and Grafana to
  `http://localhost:3000`. Press `Ctrl-C` to stop both forwards.

- The Story 3 Grafana is separate from the Grafana bundled inside the
  OpenTelemetry Demo. Use the Story 3 Grafana for incident-management views.

- The local profile uses Prometheus as the metrics backend instead of Mimir.
  Full distributed Mimir is a better fit for the later cloud profile; on the
  current laptop-sized minikube profile it adds too many components for the
  demo's risk/benefit. Grafana is provisioned so the metrics datasource remains
  Prometheus-compatible and can be swapped to Mimir later.

- The local OpenTelemetry Demo is connected to the observability namespace with:

  ```sh
  make apps-connect-observability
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
  Story 3 Prometheus OTLP receiver. Traces are exported to Tempo.

- Dashboards are provisioned as code through
  `observability/grafana/values-local.yaml`. The initial dashboard is
  `Kuraudo Lab Incident Overview` under the `Kuraudo Lab` folder.

- Alert rules are provisioned as Prometheus datasource-managed rules through
  `observability/prometheus/values-local.yaml`. They do not configure any
  receiver yet; they are intended to be visible in Grafana and to provide a
  stable interface for the later agentic incident-management system.

- Tear down the observability stack with:

  ```sh
  make observability-down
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

### Story 4: Add incident injection tooling

Goal:

Provide repeatable ways to inject faults into the sample applications and
cluster so the incident response system can be tested.

Acceptance criteria:

- A developer can trigger named incident scenarios with one command.
- The first scenarios include service downtime, high latency, and resource
  exhaustion.
- Each scenario has a clear start, expected signal, and cleanup path.
- Incident injection works locally on minikube and in Alibaba Cloud where
  practical.
- The injected incident is visible through the observability stack.

Implementation notes:

- Evaluate existing chaos tools before writing custom tooling.
- Keep scenarios deterministic enough for demos and regression tests.
- Store scenario definitions as code under the `chaos` subproject.

Out of scope:

- Broad chaos engineering coverage.
- Destructive tests that risk persistent cloud resources or data.

### Story 5: Build the multi-agent incident management system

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

### Story 6: Demonstrate an end-to-end incident response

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
- Keep the first demo short and reliable.

Out of scope:

- Polished product UI.
- Multiple incident scenarios in the first end-to-end demo.
