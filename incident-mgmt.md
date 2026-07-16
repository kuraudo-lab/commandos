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
| [0.1](specs/stories/000.1-run-the-system-locally-on-minikube.md) | Run the system locally on minikube | Done | `make local-up` and `make local-status` are verified with the qemu2 driver. |
| [0.2](specs/stories/000.2-provide-one-command-workflows-with-makefile-targets.md) | Provide one-command workflows with Makefile targets | In progress | Local orchestration is covered by `make local-ready`, `make verify`, `make local-port-forward`, and `make local-down`; cloud orchestration is still pending. |
| [1](specs/stories/001-provision-a-kubernetes-cluster-on-alibaba-cloud.md) | Provision a Kubernetes cluster on Alibaba Cloud | Planned | Not started. |
| [2](specs/stories/002-deploy-sample-applications-and-services-with-helm.md) | Deploy sample applications and services with Helm | Done | OpenTelemetry Demo deploys through Helm and `make apps-smoke` is verified locally. |
| [3](specs/stories/003-install-observability-with-prometheus-and-lgtm.md) | Install observability with Prometheus and LGTM | Done | Independent `observability` namespace deploys Grafana, Loki, Tempo, Prometheus, and an OTel collector; `make observability-smoke` is verified. Local metrics use Prometheus rather than Mimir to fit the minikube profile. |
| [4](specs/stories/004-add-incident-injection-tooling.md) | Add incident injection tooling | Done | `chaos/incidents.sh` implements script-first incident injection and recovery; `chaos/test-incidents.sh` is verified locally. |
| [5](specs/stories/005-design-the-multi-agent-incident-management-system.md) | Design the multi-agent incident management system | Done | Functional definition reviewed and split into delivery stories 8-13. |
| [6](specs/stories/006-demonstrate-an-end-to-end-incident-response.md) | Demonstrate an end-to-end incident response | Planned | Not started. |
| [7](specs/stories/007-support-ali-cloud.md) | Support Alibaba Cloud | Planned | Migration hardening story for all coding, optimization, and testing needed to move the local lab to Alibaba Cloud. |
| [8](specs/stories/008-define-agent-system-configuration.md) | Define agent system configuration | Done | YAML config, schema, local overlay, execution policy, and `make agent-config-validate` are verified with `uv` and Python 3.12. |
| [9](specs/stories/009-define-incident-record-format.md) | Define incident record format | Done | Format docs, complete example, validator, and `make incident-record-format-validate` are reviewed. |
| [10](specs/stories/010-build-incident-record-management-service.md) | Build incident record management service | In review | FastAPI service, Markdown storage adapter, append APIs, tests, and `make record-service-run` are ready for review. |
| [11](specs/stories/011-build-multi-agent-orchestrator.md) | Build multi-agent orchestrator | Planned | New delivery story split from Story 5. |
| [12](specs/stories/012-build-incident-management-web-ui.md) | Build incident management web UI | In review | Record-service-hosted React UI, seeded mock incidents, approval actions, and incident detail panels are ready for review. |
| [13](specs/stories/013-deploy-and-verify-the-agent-system.md) | Deploy and verify the agent system | Planned | New delivery story split from Story 5. |
