MINIKUBE_PROFILE ?= kuraudo-lab
MINIKUBE_DRIVER ?= qemu2
MINIKUBE_CPUS ?= 4
MINIKUBE_MEMORY ?= 8192
MINIKUBE_DISK_SIZE ?= 40g
MINIKUBE_KUBERNETES_VERSION ?=
MINIKUBE_EXTRA_ARGS ?=
MINIKUBE_HTTP_PROXY ?=
MINIKUBE_HTTPS_PROXY ?= $(MINIKUBE_HTTP_PROXY)
MINIKUBE_NO_PROXY ?= localhost,127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,.svc,.cluster.local
APP_NAMESPACE ?= otel-demo
OTEL_DEMO_RELEASE ?= otel-demo
OTEL_DEMO_CHART ?= open-telemetry/opentelemetry-demo
OTEL_DEMO_CHART_VERSION ?= 0.40.9
OTEL_DEMO_VALUES ?= apps/opentelemetry-demo/values-local.yaml
OTEL_DEMO_OBSERVABILITY_VALUES ?= apps/opentelemetry-demo/values-observability.yaml
OBS_NAMESPACE ?= observability
OBS_HELM_WAIT_TIMEOUT ?= 20m
LOKI_RELEASE ?= observability-loki
LOKI_CHART ?= grafana/loki
LOKI_CHART_VERSION ?= 7.0.0
LOKI_VALUES ?= observability/loki/values-local.yaml
TEMPO_RELEASE ?= observability-tempo
TEMPO_CHART ?= grafana/tempo
TEMPO_CHART_VERSION ?= 1.24.4
TEMPO_VALUES ?= observability/tempo/values-local.yaml
PROMETHEUS_RELEASE ?= observability-prometheus
PROMETHEUS_CHART ?= prometheus-community/prometheus
PROMETHEUS_CHART_VERSION ?= 29.17.0
PROMETHEUS_VALUES ?= observability/prometheus/values-local.yaml
OBS_COLLECTOR_RELEASE ?= observability-otel-collector
OBS_COLLECTOR_CHART ?= open-telemetry/opentelemetry-collector
OBS_COLLECTOR_CHART_VERSION ?= 0.165.0
OBS_COLLECTOR_VALUES ?= observability/otel-collector/values-local.yaml
GRAFANA_RELEASE ?= observability-grafana
GRAFANA_CHART ?= grafana/grafana
GRAFANA_CHART_VERSION ?= 10.5.15
GRAFANA_VALUES ?= observability/grafana/values-local.yaml
HELM_WAIT_TIMEOUT ?= 30m

KUBERNETES_VERSION_ARG := $(if $(MINIKUBE_KUBERNETES_VERSION),--kubernetes-version=$(MINIKUBE_KUBERNETES_VERSION),)
MINIKUBE_HTTP_PROXY_ARGS := $(if $(MINIKUBE_HTTP_PROXY),--docker-env HTTP_PROXY=$(MINIKUBE_HTTP_PROXY) --docker-env http_proxy=$(MINIKUBE_HTTP_PROXY),)
MINIKUBE_HTTPS_PROXY_ARGS := $(if $(MINIKUBE_HTTPS_PROXY),--docker-env HTTPS_PROXY=$(MINIKUBE_HTTPS_PROXY) --docker-env https_proxy=$(MINIKUBE_HTTPS_PROXY),)
MINIKUBE_NO_PROXY_ARGS := $(if $(MINIKUBE_HTTP_PROXY),--docker-env NO_PROXY=$(MINIKUBE_NO_PROXY) --docker-env no_proxy=$(MINIKUBE_NO_PROXY),)
MINIKUBE_PROXY_ARGS := $(MINIKUBE_HTTP_PROXY_ARGS) $(MINIKUBE_HTTPS_PROXY_ARGS) $(MINIKUBE_NO_PROXY_ARGS)

.PHONY: help install-minikube install-local-driver install-helm check-local-tools check-driver-tools check-helm-tools helm-repos local-ready local-up local-status local-down local-port-forward verify test agent-config-validate incident-record-format-validate record-service-seed record-service-run record-ui-install record-ui-build record-ui-run record-ui-demo apps-up apps-connect-observability apps-disconnect-observability apps-status apps-smoke apps-down apps-port-forward observability-up observability-status observability-smoke observability-down observability-port-forward

help:
	@echo "Kuraudo Lab local workflows"
	@echo ""
	@echo "Targets:"
	@echo "  make install-minikube  Check and install minikube"
	@echo "  make install-local-driver  Check and install the selected minikube driver dependency"
	@echo "  make install-helm      Install Helm"
	@echo "  make local-ready   Install tools, start minikube, deploy local demo, and verify"
	@echo "  make local-up      Start the local minikube cluster"
	@echo "  make local-status  Show local minikube cluster status"
	@echo "  make local-down    Delete the local minikube cluster"
	@echo "  make local-port-forward  Forward demo app and Grafana locally"
	@echo "  make verify        Run local smoke checks"
	@echo "  make test          Run Python tests"
	@echo "  make agent-config-validate  Validate the agent system configuration"
	@echo "  make incident-record-format-validate  Validate incident record examples"
	@echo "  make record-service-seed  Seed local mock incidents"
	@echo "  make record-service-run  Run the incident record FastAPI service"
	@echo "  make record-ui-install  Install web UI dependencies"
	@echo "  make record-ui-build  Build the incident management web UI"
	@echo "  make record-ui-run  Run the incident management web UI service"
	@echo "  make record-ui-demo  Seed mock incidents and run the web UI service"
	@echo "  make apps-up       Deploy the OpenTelemetry Demo"
	@echo "  make apps-status   Show OpenTelemetry Demo status"
	@echo "  make apps-smoke    Run basic OpenTelemetry Demo smoke checks"
	@echo "  make apps-down     Uninstall the OpenTelemetry Demo"
	@echo "  make apps-port-forward  Forward the demo frontend to localhost:8080"
	@echo "  make observability-up  Deploy LGTM observability stack"
	@echo "  make observability-status  Show LGTM observability status"
	@echo "  make observability-smoke  Run LGTM observability smoke checks"
	@echo "  make observability-down  Uninstall LGTM observability stack"
	@echo "  make observability-port-forward  Forward Grafana to localhost:3000"
	@echo ""
	@echo "Parameters:"
	@echo "  MINIKUBE_PROFILE=$(MINIKUBE_PROFILE)"
	@echo "  MINIKUBE_DRIVER=$(MINIKUBE_DRIVER)"
	@echo "  MINIKUBE_CPUS=$(MINIKUBE_CPUS)"
	@echo "  MINIKUBE_MEMORY=$(MINIKUBE_MEMORY)"
	@echo "  MINIKUBE_DISK_SIZE=$(MINIKUBE_DISK_SIZE)"
	@echo "  MINIKUBE_KUBERNETES_VERSION=$(MINIKUBE_KUBERNETES_VERSION)"
	@echo "  MINIKUBE_EXTRA_ARGS=$(MINIKUBE_EXTRA_ARGS)"
	@echo "  MINIKUBE_HTTP_PROXY=$(MINIKUBE_HTTP_PROXY)"
	@echo "  MINIKUBE_HTTPS_PROXY=$(MINIKUBE_HTTPS_PROXY)"
	@echo "  MINIKUBE_NO_PROXY=$(MINIKUBE_NO_PROXY)"
	@echo "  APP_NAMESPACE=$(APP_NAMESPACE)"
	@echo "  OTEL_DEMO_RELEASE=$(OTEL_DEMO_RELEASE)"
	@echo "  OTEL_DEMO_CHART_VERSION=$(OTEL_DEMO_CHART_VERSION)"
	@echo "  OBS_NAMESPACE=$(OBS_NAMESPACE)"
	@echo "  HELM_WAIT_TIMEOUT=$(HELM_WAIT_TIMEOUT)"
	@echo "  OBS_HELM_WAIT_TIMEOUT=$(OBS_HELM_WAIT_TIMEOUT)"

install-minikube:
	./scripts/install-minikube.sh

install-local-driver:
	MINIKUBE_DRIVER=$(MINIKUBE_DRIVER) ./scripts/install-local-driver.sh

install-helm:
	./scripts/install-helm.sh

check-local-tools:
	@command -v minikube >/dev/null || { echo "minikube is required"; exit 1; }
	@command -v kubectl >/dev/null || { echo "kubectl is required"; exit 1; }

check-helm-tools: check-local-tools
	@command -v helm >/dev/null || { echo "helm is required. Run: make install-helm"; exit 1; }

helm-repos: check-helm-tools
	helm repo add open-telemetry https://open-telemetry.github.io/opentelemetry-helm-charts || true
	helm repo add grafana https://grafana.github.io/helm-charts || true
	helm repo add prometheus-community https://prometheus-community.github.io/helm-charts || true
	helm repo update open-telemetry grafana prometheus-community

local-ready:
	$(MAKE) install-minikube
	$(MAKE) install-local-driver
	$(MAKE) install-helm
	$(MAKE) local-up
	$(MAKE) observability-up
	$(MAKE) verify

check-driver-tools:
	@if [ "$(MINIKUBE_DRIVER)" = "docker" ] && ! command -v docker >/dev/null; then \
		echo "docker driver selected but docker is not on PATH."; \
		echo "Install Docker Desktop, or run: make install-local-driver MINIKUBE_DRIVER=qemu2"; \
		exit 1; \
	fi
	@if [ "$(MINIKUBE_DRIVER)" = "qemu2" ] && ! command -v qemu-system-aarch64 >/dev/null && ! command -v qemu-system-x86_64 >/dev/null; then \
		echo "qemu2 driver selected but qemu is not on PATH."; \
		echo "Run: make install-local-driver MINIKUBE_DRIVER=qemu2"; \
		exit 1; \
	fi
	@if [ "$(MINIKUBE_DRIVER)" = "vfkit" ] && ! command -v vfkit >/dev/null; then \
		echo "vfkit driver selected but vfkit is not on PATH."; \
		echo "Run: make install-local-driver MINIKUBE_DRIVER=vfkit"; \
		exit 1; \
	fi

local-up: check-local-tools check-driver-tools
	@echo "Starting minikube profile '$(MINIKUBE_PROFILE)' with driver '$(MINIKUBE_DRIVER)'"
	minikube start --profile=$(MINIKUBE_PROFILE) --driver=$(MINIKUBE_DRIVER) --cpus=$(MINIKUBE_CPUS) --memory=$(MINIKUBE_MEMORY) --disk-size=$(MINIKUBE_DISK_SIZE) $(KUBERNETES_VERSION_ARG) $(MINIKUBE_PROXY_ARGS) $(MINIKUBE_EXTRA_ARGS)
	minikube profile $(MINIKUBE_PROFILE)
	kubectl config use-context $(MINIKUBE_PROFILE)

local-status: check-local-tools
	minikube status --profile=$(MINIKUBE_PROFILE)
	kubectl cluster-info --context $(MINIKUBE_PROFILE)

local-down:
	@command -v minikube >/dev/null || { echo "minikube is required"; exit 1; }
	@echo "Deleting minikube profile '$(MINIKUBE_PROFILE)'"
	minikube delete --profile=$(MINIKUBE_PROFILE)

local-port-forward: check-local-tools
	APP_NAMESPACE=$(APP_NAMESPACE) OBS_NAMESPACE=$(OBS_NAMESPACE) ./scripts/port-forward-local.sh

verify: apps-smoke observability-smoke

test:
	uv run pytest

agent-config-validate:
	uv run python scripts/validate-agent-config.py

incident-record-format-validate:
	uv run python scripts/validate-incident-records.py

record-service-seed:
	PYTHONPATH=. uv run python scripts/seed-incident-records.py --reset

record-service-run:
	PYTHONPATH=. uv run uvicorn agents.record_service.app:app --host 127.0.0.1 --port 8090 --reload

record-ui-install:
	cd agents/web_ui && npm install

record-ui-build:
	cd agents/web_ui && npm run build

record-ui-run:
	cd agents/web_ui && npm run dev

record-ui-demo: record-service-seed record-ui-run

apps-up: helm-repos
	helm upgrade --install $(OTEL_DEMO_RELEASE) $(OTEL_DEMO_CHART) \
		--version $(OTEL_DEMO_CHART_VERSION) \
		--namespace $(APP_NAMESPACE) \
		--create-namespace \
		--values $(OTEL_DEMO_VALUES) \
		--wait \
		--timeout $(HELM_WAIT_TIMEOUT)

apps-connect-observability: helm-repos
	helm upgrade --install $(OTEL_DEMO_RELEASE) $(OTEL_DEMO_CHART) \
		--version $(OTEL_DEMO_CHART_VERSION) \
		--namespace $(APP_NAMESPACE) \
		--create-namespace \
		--values $(OTEL_DEMO_VALUES) \
		--values $(OTEL_DEMO_OBSERVABILITY_VALUES) \
		--wait \
		--timeout $(HELM_WAIT_TIMEOUT)

apps-disconnect-observability: apps-up

apps-status: check-helm-tools
	helm status $(OTEL_DEMO_RELEASE) --namespace $(APP_NAMESPACE)
	kubectl get pods,svc --namespace $(APP_NAMESPACE)

apps-smoke: check-local-tools
	APP_NAMESPACE=$(APP_NAMESPACE) ./scripts/smoke-opentelemetry-demo.sh

apps-down: check-helm-tools
	helm uninstall $(OTEL_DEMO_RELEASE) --namespace $(APP_NAMESPACE) --ignore-not-found

apps-port-forward: check-local-tools
	kubectl port-forward --namespace $(APP_NAMESPACE) svc/frontend-proxy 8080:8080

observability-up: helm-repos
	kubectl create namespace $(OBS_NAMESPACE) --dry-run=client -o yaml | kubectl apply -f -
	helm upgrade --install $(LOKI_RELEASE) $(LOKI_CHART) \
		--version $(LOKI_CHART_VERSION) \
		--namespace $(OBS_NAMESPACE) \
		--values $(LOKI_VALUES) \
		--wait \
		--timeout $(OBS_HELM_WAIT_TIMEOUT)
	helm upgrade --install $(TEMPO_RELEASE) $(TEMPO_CHART) \
		--version $(TEMPO_CHART_VERSION) \
		--namespace $(OBS_NAMESPACE) \
		--values $(TEMPO_VALUES) \
		--wait \
		--timeout $(OBS_HELM_WAIT_TIMEOUT)
	helm upgrade --install $(PROMETHEUS_RELEASE) $(PROMETHEUS_CHART) \
		--version $(PROMETHEUS_CHART_VERSION) \
		--namespace $(OBS_NAMESPACE) \
		--values $(PROMETHEUS_VALUES) \
		--wait \
		--timeout $(OBS_HELM_WAIT_TIMEOUT)
	helm upgrade --install $(OBS_COLLECTOR_RELEASE) $(OBS_COLLECTOR_CHART) \
		--version $(OBS_COLLECTOR_CHART_VERSION) \
		--namespace $(OBS_NAMESPACE) \
		--values $(OBS_COLLECTOR_VALUES) \
		--wait \
		--timeout $(OBS_HELM_WAIT_TIMEOUT)
	helm upgrade --install $(GRAFANA_RELEASE) $(GRAFANA_CHART) \
		--version $(GRAFANA_CHART_VERSION) \
		--namespace $(OBS_NAMESPACE) \
		--values $(GRAFANA_VALUES) \
		--wait \
		--timeout $(OBS_HELM_WAIT_TIMEOUT)
	$(MAKE) apps-connect-observability

observability-status: check-helm-tools
	helm list --namespace $(OBS_NAMESPACE)
	kubectl get pods,svc,cm --namespace $(OBS_NAMESPACE)

observability-smoke: check-local-tools
	OBS_NAMESPACE=$(OBS_NAMESPACE) ./scripts/smoke-observability.sh

observability-down: check-helm-tools apps-disconnect-observability
	helm uninstall $(GRAFANA_RELEASE) --namespace $(OBS_NAMESPACE) --ignore-not-found
	helm uninstall $(OBS_COLLECTOR_RELEASE) --namespace $(OBS_NAMESPACE) --ignore-not-found
	helm uninstall $(PROMETHEUS_RELEASE) --namespace $(OBS_NAMESPACE) --ignore-not-found
	helm uninstall $(TEMPO_RELEASE) --namespace $(OBS_NAMESPACE) --ignore-not-found
	helm uninstall $(LOKI_RELEASE) --namespace $(OBS_NAMESPACE) --ignore-not-found

observability-port-forward: check-local-tools
	kubectl port-forward --namespace $(OBS_NAMESPACE) svc/$(GRAFANA_RELEASE) 3000:80
