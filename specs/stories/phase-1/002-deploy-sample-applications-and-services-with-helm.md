# Story 2: Deploy sample applications and services with Helm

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
  make up local
  ```

- Check deployment status with:

  ```sh
  make apps-status
  ```

- Run smoke checks with:

  ```sh
  make verify local
  ```

  This verifies the core rollouts, PostgreSQL, Valkey-compatible cart storage,
  Kafka, Prometheus, Grafana, OpenSearch, and the frontend proxy routes.

- The first local deployment may exceed the chart's Deployment progress
  deadline while minikube pulls all demo images. If pods continue moving from
  `ContainerCreating` to `Running`, wait for image pulls to finish and rerun
  `make up local`; Helm upgrades are idempotent for this release.

- Uninstall the demo app stack with:

  ```sh
  make down local
  ```

- Forward the demo frontend with:

  ```sh
  make ports-forward local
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

- Writing a new custom sample application for the demo.
- Forking and maintaining the OpenTelemetry Demo unless a concrete blocker is
  found.
- Production hardening of the demo application.
