ENV ?= local

-include .env.local

ifneq (,$(filter local,$(MAKECMDGOALS)))
ENV := local
endif
ifneq (,$(filter cloud,$(MAKECMDGOALS)))
ENV := cloud
endif
ifneq (,$(filter eks,$(MAKECMDGOALS)))
ENV := eks
endif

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
HOST_HTTP_PROXY ?=
HOST_HTTPS_PROXY ?= $(HOST_HTTP_PROXY)
HOST_NO_PROXY ?= localhost,127.0.0.1,::1
RESET_SEED ?= 0
AWS_EKS_INFRA_DIR ?= infra/aws/eks

APP_NAMESPACE ?= otel-demo
OBS_NAMESPACE ?= observability
HELM_WAIT_TIMEOUT ?= 30m
OBS_HELM_WAIT_TIMEOUT ?= 20m

OTEL_DEMO_RELEASE ?= otel-demo
OTEL_DEMO_CHART ?= open-telemetry/opentelemetry-demo
OTEL_DEMO_CHART_VERSION ?= 0.40.9
OTEL_DEMO_VALUES ?= apps/opentelemetry-demo/values-local.yaml
OTEL_DEMO_OBSERVABILITY_VALUES ?= apps/opentelemetry-demo/values-observability.yaml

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
MIMIR_MANIFEST ?= observability/mimir/mimir-local.yaml
BLACKBOX_RELEASE ?= observability-blackbox-exporter
BLACKBOX_CHART ?= prometheus-community/prometheus-blackbox-exporter
BLACKBOX_CHART_VERSION ?= 11.15.1
BLACKBOX_VALUES ?= observability/blackbox-exporter/values-local.yaml
OBS_COLLECTOR_RELEASE ?= observability-otel-collector
OBS_COLLECTOR_CHART ?= open-telemetry/opentelemetry-collector
OBS_COLLECTOR_CHART_VERSION ?= 0.165.0
OBS_COLLECTOR_VALUES ?= observability/otel-collector/values-local.yaml
GRAFANA_RELEASE ?= observability-grafana
GRAFANA_CHART ?= grafana/grafana
GRAFANA_CHART_VERSION ?= 10.5.15
GRAFANA_VALUES ?= observability/grafana/values-local.yaml

ifeq ($(ENV),eks)
OTEL_DEMO_VALUES := apps/opentelemetry-demo/values-local.yaml apps/opentelemetry-demo/values-eks.yaml
LOKI_VALUES := observability/loki/values-local.yaml observability/loki/values-eks.yaml
TEMPO_VALUES := observability/tempo/values-local.yaml observability/tempo/values-eks.yaml
PROMETHEUS_VALUES := observability/prometheus/values-local.yaml observability/prometheus/values-eks.yaml
MIMIR_MANIFEST := observability/mimir/mimir-eks.yaml
GRAFANA_VALUES := observability/grafana/values-local.yaml observability/grafana/values-eks.yaml
endif

HELM_VALUES_ARGS = $(foreach values,$(1),--values $(values))

KUBERNETES_VERSION_ARG := $(if $(MINIKUBE_KUBERNETES_VERSION),--kubernetes-version=$(MINIKUBE_KUBERNETES_VERSION),)
MINIKUBE_HTTP_PROXY_ARGS := $(if $(MINIKUBE_HTTP_PROXY),--docker-env HTTP_PROXY=$(MINIKUBE_HTTP_PROXY) --docker-env http_proxy=$(MINIKUBE_HTTP_PROXY),)
MINIKUBE_HTTPS_PROXY_ARGS := $(if $(MINIKUBE_HTTPS_PROXY),--docker-env HTTPS_PROXY=$(MINIKUBE_HTTPS_PROXY) --docker-env https_proxy=$(MINIKUBE_HTTPS_PROXY),)
MINIKUBE_NO_PROXY_ARGS := $(if $(MINIKUBE_HTTP_PROXY),--docker-env NO_PROXY=$(MINIKUBE_NO_PROXY) --docker-env no_proxy=$(MINIKUBE_NO_PROXY),)
MINIKUBE_PROXY_ARGS := $(MINIKUBE_HTTP_PROXY_ARGS) $(MINIKUBE_HTTPS_PROXY_ARGS) $(MINIKUBE_NO_PROXY_ARGS)
HOST_PROXY_ENV := $(if $(HOST_HTTP_PROXY),HTTP_PROXY=$(HOST_HTTP_PROXY) http_proxy=$(HOST_HTTP_PROXY) HTTPS_PROXY=$(HOST_HTTPS_PROXY) https_proxy=$(HOST_HTTPS_PROXY) NO_PROXY=$(HOST_NO_PROXY) no_proxy=$(HOST_NO_PROXY),)
SEED_RESET_ARG := $(if $(filter 1 true yes,$(RESET_SEED)),--reset,)

.PHONY: help local cloud eks up down destroy status verify ports ports-forward serve agents test validate tools seed \
	eks-infra-init eks-infra-plan eks-infra-apply eks-infra-destroy eks-infra-output \
	_check-local-tools _check-driver-tools _check-helm-tools _helm-repos \
	_up-local _down-local _destroy-local _status-local _verify-local _ports-forward-local _serve-local \
	_tools-local _seed-local _agents-local _check-eks-tools _up-eks _down-eks _destroy-eks _status-eks _verify-eks _ports-forward-eks _serve-eks _tools-eks _seed-eks _agents-eks _up-cloud _down-cloud _destroy-cloud _status-cloud _verify-cloud _agents-cloud \
	_apps-up _apps-status _apps-smoke _apps-down _delete-service-if-namespace-exists _delete-configmap-if-namespace-exists _delete-deployment-if-namespace-exists _observability-up \
	_observability-status _observability-smoke _observability-down

help:
	@echo "Kuraudo Lab workflows"
	@echo ""
	@echo "Usage:"
	@echo "  make up local      Build the full local demo environment"
	@echo "  make down local    Stop the local minikube cluster"
	@echo "  make destroy local Delete the full local demo environment"
	@echo "  make status local  Show local cluster and release status"
	@echo "  make verify local  Run local smoke checks and config validation"
	@echo "  make ports-forward local"
	@echo "                     Forward demo app, Grafana, Prometheus, and Mimir"
	@echo "  make serve local   Run local record API and React UI"
	@echo "  make agents local  Run the local incident orchestrator agent loop"
	@echo "  make seed local RESET_SEED=1  Reset and reseed local incident records"
	@echo "  make up eks        Deploy the demo and observability stack to the current EKS context"
	@echo "  make eks-infra-apply"
	@echo "                     Provision the default low-cost AWS EKS cluster with Terraform"
	@echo "  make down eks      Remove the EKS demo releases from the current context"
	@echo "  make verify eks    Run EKS smoke checks through kubectl port-forward"
	@echo "  make test          Run unit tests"
	@echo "  make validate      Run config, record-format, Python, and UI build checks"
	@echo ""
	@echo "Generic ENV=cloud remains a placeholder. Use ENV=eks or 'eks' for AWS EKS."
	@echo ""
	@echo "Selected environment: $(ENV)"

local cloud eks:
	@:

up:
	$(MAKE) _up-$(ENV)

down:
	$(MAKE) _down-$(ENV)

destroy:
	$(MAKE) _destroy-$(ENV)

status:
	$(MAKE) _status-$(ENV)

verify:
	$(MAKE) _verify-$(ENV)

ports:
	$(MAKE) ports-forward $(ENV)

ports-forward:
	$(MAKE) _ports-forward-$(ENV)

serve:
	$(MAKE) _serve-$(ENV)

agents:
	$(MAKE) _agents-$(ENV)

tools:
	$(MAKE) _tools-$(ENV)

seed:
	$(MAKE) _seed-$(ENV)

eks-infra-init:
	cd $(AWS_EKS_INFRA_DIR) && terraform init

eks-infra-plan:
	cd $(AWS_EKS_INFRA_DIR) && terraform plan

eks-infra-apply:
	cd $(AWS_EKS_INFRA_DIR) && terraform apply

eks-infra-destroy:
	cd $(AWS_EKS_INFRA_DIR) && terraform destroy

eks-infra-output:
	cd $(AWS_EKS_INFRA_DIR) && terraform output

test:
	uv run pytest

validate:
	uv run pytest
	uv run python scripts/validate-agent-config.py
	uv run python scripts/validate-incident-records.py
	uv run python -m compileall agents scripts tests
	cd agents/web_ui && npm install
	cd agents/web_ui && npm run build

_up-local: _tools-local _helm-repos
	$(MAKE) _start-minikube
	$(MAKE) _observability-up
	$(MAKE) _verify-local
	cd agents/web_ui && npm install
	cd agents/web_ui && npm run build

_down-local:
	@if command -v minikube >/dev/null; then \
		echo "Stopping minikube profile '$(MINIKUBE_PROFILE)'"; \
		minikube stop --profile=$(MINIKUBE_PROFILE); \
	else \
		echo "minikube is not installed; skipping cluster stop"; \
	fi

_destroy-local:
	@if command -v minikube >/dev/null; then \
		echo "Deleting minikube profile '$(MINIKUBE_PROFILE)'"; \
		minikube delete --profile=$(MINIKUBE_PROFILE); \
	else \
		echo "minikube is not installed; skipping cluster delete"; \
	fi
	rm -rf .data

_status-local: _check-helm-tools
	minikube status --profile=$(MINIKUBE_PROFILE)
	kubectl cluster-info --context $(MINIKUBE_PROFILE)
	helm list --namespace $(APP_NAMESPACE)
	helm list --namespace $(OBS_NAMESPACE)
	kubectl get pods,svc --namespace $(APP_NAMESPACE)
	kubectl get pods,svc --namespace $(OBS_NAMESPACE)

_verify-local:
	APP_NAMESPACE=$(APP_NAMESPACE) ./scripts/smoke-opentelemetry-demo.sh
	OBS_NAMESPACE=$(OBS_NAMESPACE) ./scripts/smoke-observability.sh
	uv run python scripts/validate-agent-config.py
	uv run python scripts/validate-incident-records.py

_ports-forward-local: _check-local-tools
	APP_NAMESPACE=$(APP_NAMESPACE) OBS_NAMESPACE=$(OBS_NAMESPACE) ./scripts/port-forward-local.sh

_serve-local:
	@echo "Starting record API on http://127.0.0.1:8090"
	@echo "Starting web UI on http://127.0.0.1:8091"
	@set -e; \
	if ! command -v npm >/dev/null 2>&1 && [ -s "$$HOME/.nvm/nvm.sh" ]; then \
		. "$$HOME/.nvm/nvm.sh"; \
	fi; \
	command -v npm >/dev/null || { echo "npm is required to run the local web UI"; exit 1; }; \
	PYTHONPATH=. uv run python -m uvicorn agents.record_service.app:app --host 127.0.0.1 --port 8090 & \
	RECORD_PID=$$!; \
	cd agents/web_ui && npm run dev & \
	UI_PID=$$!; \
	trap 'kill $$RECORD_PID $$UI_PID 2>/dev/null || true' INT TERM EXIT; \
	wait

_tools-local:
	./scripts/install-minikube.sh
	MINIKUBE_DRIVER=$(MINIKUBE_DRIVER) ./scripts/install-local-driver.sh
	./scripts/install-helm.sh

_seed-local:
	PYTHONPATH=. uv run python scripts/seed-incident-records.py --config agents/config/local.yaml $(SEED_RESET_ARG)

_agents-local: _check-local-tools
	PYTHONPATH=. uv run python -m agents.orchestrator agent --config agents/config/local.yaml --prometheus-url $${PROMETHEUS_URL:-http://127.0.0.1:9090} --record-service-url http://127.0.0.1:8090

_check-eks-tools:
	@command -v kubectl >/dev/null || { echo "kubectl is required"; exit 1; }
	@command -v helm >/dev/null || { echo "helm is required"; exit 1; }
	@kubectl config current-context >/dev/null || { echo "kubectl must point at an EKS context before running this target"; exit 1; }

_up-eks: _check-eks-tools
	$(MAKE) _observability-up ENV=eks
	$(MAKE) _verify-eks

_down-eks: _check-eks-tools
	$(MAKE) _observability-down ENV=eks

_destroy-eks: _check-eks-tools
	$(MAKE) _observability-down ENV=eks
	kubectl delete namespace $(APP_NAMESPACE) --ignore-not-found
	kubectl delete namespace $(OBS_NAMESPACE) --ignore-not-found

_status-eks: _check-eks-tools
	kubectl config current-context
	helm list --namespace $(APP_NAMESPACE)
	helm list --namespace $(OBS_NAMESPACE)
	kubectl get pods,svc,pvc --namespace $(APP_NAMESPACE)
	kubectl get pods,svc,pvc --namespace $(OBS_NAMESPACE)

_verify-eks: _check-eks-tools
	APP_NAMESPACE=$(APP_NAMESPACE) ./scripts/smoke-opentelemetry-demo.sh
	OBS_NAMESPACE=$(OBS_NAMESPACE) ./scripts/smoke-observability.sh
	uv run python scripts/validate-agent-config.py
	uv run python scripts/validate-incident-records.py

_ports-forward-eks: _check-eks-tools
	APP_NAMESPACE=$(APP_NAMESPACE) OBS_NAMESPACE=$(OBS_NAMESPACE) ./scripts/port-forward-local.sh

_serve-eks:
	@echo "Cluster-hosted agent services are not packaged yet. Use 'make serve local' for the local API/UI."
	@exit 2

_tools-eks:
	@command -v kubectl >/dev/null || { echo "kubectl is required"; exit 1; }
	@command -v helm >/dev/null || { echo "helm is required"; exit 1; }

_seed-eks:
	PYTHONPATH=. uv run python scripts/seed-incident-records.py --config agents/config/local.yaml $(SEED_RESET_ARG)

_agents-eks: _check-eks-tools
	PYTHONPATH=. uv run python -m agents.orchestrator agent --config agents/config/local.yaml --prometheus-url $${PROMETHEUS_URL:-http://127.0.0.1:9090} --record-service-url http://127.0.0.1:8090

_start-minikube: _check-local-tools _check-driver-tools
	@echo "Starting minikube profile '$(MINIKUBE_PROFILE)' with driver '$(MINIKUBE_DRIVER)'"
	minikube start --profile=$(MINIKUBE_PROFILE) --driver=$(MINIKUBE_DRIVER) --cpus=$(MINIKUBE_CPUS) --memory=$(MINIKUBE_MEMORY) --disk-size=$(MINIKUBE_DISK_SIZE) $(KUBERNETES_VERSION_ARG) $(MINIKUBE_PROXY_ARGS) $(MINIKUBE_EXTRA_ARGS)
	minikube profile $(MINIKUBE_PROFILE)
	kubectl config use-context $(MINIKUBE_PROFILE)

_check-local-tools:
	@command -v minikube >/dev/null || { echo "minikube is required. Run: make tools local"; exit 1; }
	@command -v kubectl >/dev/null || { echo "kubectl is required"; exit 1; }

_check-driver-tools:
	@if [ "$(MINIKUBE_DRIVER)" = "docker" ] && ! command -v docker >/dev/null; then \
		echo "docker driver selected but docker is not on PATH."; \
		echo "Use MINIKUBE_DRIVER=qemu2 or install Docker."; \
		exit 1; \
	fi
	@if [ "$(MINIKUBE_DRIVER)" = "qemu2" ] && ! command -v qemu-system-aarch64 >/dev/null && ! command -v qemu-system-x86_64 >/dev/null; then \
		echo "qemu2 driver selected but qemu is not on PATH."; \
		echo "Run: make tools local MINIKUBE_DRIVER=qemu2"; \
		exit 1; \
	fi
	@if [ "$(MINIKUBE_DRIVER)" = "vfkit" ] && ! command -v vfkit >/dev/null; then \
		echo "vfkit driver selected but vfkit is not on PATH."; \
		echo "Run: make tools local MINIKUBE_DRIVER=vfkit"; \
		exit 1; \
	fi

_check-helm-tools:
	@command -v kubectl >/dev/null || { echo "kubectl is required"; exit 1; }
	@command -v helm >/dev/null || { echo "helm is required"; exit 1; }

_helm-repos: _check-helm-tools
	$(HOST_PROXY_ENV) helm repo add open-telemetry https://open-telemetry.github.io/opentelemetry-helm-charts || true
	$(HOST_PROXY_ENV) helm repo add grafana https://grafana.github.io/helm-charts || true
	$(HOST_PROXY_ENV) helm repo add prometheus-community https://prometheus-community.github.io/helm-charts || true
	$(HOST_PROXY_ENV) helm repo update open-telemetry grafana prometheus-community

_apps-up:
	$(MAKE) _delete-service-if-namespace-exists NAMESPACE=$(APP_NAMESPACE) SERVICE=frontend-proxy
	$(MAKE) _delete-configmap-if-namespace-exists NAMESPACE=$(APP_NAMESPACE) CONFIGMAP=flagd-config
	$(MAKE) _delete-deployment-if-namespace-exists NAMESPACE=$(APP_NAMESPACE) DEPLOYMENT=flagd
	helm upgrade --install $(OTEL_DEMO_RELEASE) $(OTEL_DEMO_CHART) \
		--version $(OTEL_DEMO_CHART_VERSION) \
		--namespace $(APP_NAMESPACE) \
		--create-namespace \
		$(call HELM_VALUES_ARGS,$(OTEL_DEMO_VALUES)) \
		$(call HELM_VALUES_ARGS,$(OTEL_DEMO_OBSERVABILITY_VALUES)) \
		--wait \
		--timeout $(HELM_WAIT_TIMEOUT)

_apps-status:
	helm status $(OTEL_DEMO_RELEASE) --namespace $(APP_NAMESPACE)
	kubectl get pods,svc --namespace $(APP_NAMESPACE)

_apps-smoke:
	APP_NAMESPACE=$(APP_NAMESPACE) ./scripts/smoke-opentelemetry-demo.sh

_apps-down:
	helm uninstall $(OTEL_DEMO_RELEASE) --namespace $(APP_NAMESPACE) --ignore-not-found

_delete-service-if-namespace-exists:
	@if kubectl get namespace "$(NAMESPACE)" >/dev/null 2>&1; then \
		echo "Deleting service/$(SERVICE) in namespace $(NAMESPACE) to clear stale field ownership"; \
		kubectl delete service "$(SERVICE)" --namespace "$(NAMESPACE)" --ignore-not-found; \
	else \
		echo "Namespace $(NAMESPACE) does not exist; skipping service/$(SERVICE) cleanup"; \
	fi

_delete-configmap-if-namespace-exists:
	@if kubectl get namespace "$(NAMESPACE)" >/dev/null 2>&1; then \
		echo "Deleting configmap/$(CONFIGMAP) in namespace $(NAMESPACE) to clear stale field ownership"; \
		kubectl delete configmap "$(CONFIGMAP)" --namespace "$(NAMESPACE)" --ignore-not-found; \
	else \
		echo "Namespace $(NAMESPACE) does not exist; skipping configmap/$(CONFIGMAP) cleanup"; \
	fi

_delete-deployment-if-namespace-exists:
	@if kubectl get namespace "$(NAMESPACE)" >/dev/null 2>&1; then \
		echo "Deleting deployment/$(DEPLOYMENT) in namespace $(NAMESPACE) to clear stale runtime state"; \
		kubectl delete deployment "$(DEPLOYMENT)" --namespace "$(NAMESPACE)" --ignore-not-found; \
	else \
		echo "Namespace $(NAMESPACE) does not exist; skipping deployment/$(DEPLOYMENT) cleanup"; \
	fi

_observability-up: _helm-repos
	kubectl create namespace $(OBS_NAMESPACE) --dry-run=client -o yaml | kubectl apply -f -
	helm upgrade --install $(LOKI_RELEASE) $(LOKI_CHART) \
		--version $(LOKI_CHART_VERSION) \
		--namespace $(OBS_NAMESPACE) \
		$(call HELM_VALUES_ARGS,$(LOKI_VALUES)) \
		--wait \
		--timeout $(OBS_HELM_WAIT_TIMEOUT)
	helm upgrade --install $(TEMPO_RELEASE) $(TEMPO_CHART) \
		--version $(TEMPO_CHART_VERSION) \
		--namespace $(OBS_NAMESPACE) \
		$(call HELM_VALUES_ARGS,$(TEMPO_VALUES)) \
		--wait \
		--timeout $(OBS_HELM_WAIT_TIMEOUT)
	helm upgrade --install $(BLACKBOX_RELEASE) $(BLACKBOX_CHART) \
		--version $(BLACKBOX_CHART_VERSION) \
		--namespace $(OBS_NAMESPACE) \
		$(call HELM_VALUES_ARGS,$(BLACKBOX_VALUES)) \
		--wait \
		--timeout $(OBS_HELM_WAIT_TIMEOUT)
	helm upgrade --install $(PROMETHEUS_RELEASE) $(PROMETHEUS_CHART) \
		--version $(PROMETHEUS_CHART_VERSION) \
		--namespace $(OBS_NAMESPACE) \
		$(call HELM_VALUES_ARGS,$(PROMETHEUS_VALUES)) \
		--wait \
		--timeout $(OBS_HELM_WAIT_TIMEOUT)
	kubectl apply --namespace $(OBS_NAMESPACE) -f $(MIMIR_MANIFEST)
	kubectl rollout status deployment/observability-mimir --namespace $(OBS_NAMESPACE) --timeout=$(OBS_HELM_WAIT_TIMEOUT)
	$(MAKE) _delete-service-if-namespace-exists NAMESPACE=$(OBS_NAMESPACE) SERVICE=observability-otel-collector
	helm upgrade --install $(OBS_COLLECTOR_RELEASE) $(OBS_COLLECTOR_CHART) \
		--version $(OBS_COLLECTOR_CHART_VERSION) \
		--namespace $(OBS_NAMESPACE) \
		$(call HELM_VALUES_ARGS,$(OBS_COLLECTOR_VALUES)) \
		--wait \
		--timeout $(OBS_HELM_WAIT_TIMEOUT)
	$(MAKE) _delete-service-if-namespace-exists NAMESPACE=$(OBS_NAMESPACE) SERVICE=$(GRAFANA_RELEASE)
	helm upgrade --install $(GRAFANA_RELEASE) $(GRAFANA_CHART) \
		--version $(GRAFANA_CHART_VERSION) \
		--namespace $(OBS_NAMESPACE) \
		$(call HELM_VALUES_ARGS,$(GRAFANA_VALUES)) \
		--wait \
		--timeout $(OBS_HELM_WAIT_TIMEOUT)
	$(MAKE) _apps-up ENV=$(ENV)

_observability-status:
	helm list --namespace $(OBS_NAMESPACE)
	kubectl get pods,svc,cm --namespace $(OBS_NAMESPACE)

_observability-smoke:
	OBS_NAMESPACE=$(OBS_NAMESPACE) ./scripts/smoke-observability.sh

_observability-down:
	helm uninstall $(OTEL_DEMO_RELEASE) --namespace $(APP_NAMESPACE) --ignore-not-found
	helm uninstall $(GRAFANA_RELEASE) --namespace $(OBS_NAMESPACE) --ignore-not-found
	helm uninstall $(OBS_COLLECTOR_RELEASE) --namespace $(OBS_NAMESPACE) --ignore-not-found
	helm uninstall $(PROMETHEUS_RELEASE) --namespace $(OBS_NAMESPACE) --ignore-not-found
	kubectl delete --namespace $(OBS_NAMESPACE) -f $(MIMIR_MANIFEST) --ignore-not-found
	helm uninstall $(BLACKBOX_RELEASE) --namespace $(OBS_NAMESPACE) --ignore-not-found
	helm uninstall $(TEMPO_RELEASE) --namespace $(OBS_NAMESPACE) --ignore-not-found
	helm uninstall $(LOKI_RELEASE) --namespace $(OBS_NAMESPACE) --ignore-not-found

_up-cloud _down-cloud _destroy-cloud _status-cloud _verify-cloud _agents-cloud:
	@echo "ENV=cloud is not implemented yet. See specs/stories/phase-2/007-support-ali-cloud.md."
	@exit 2
