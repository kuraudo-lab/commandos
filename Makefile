MINIKUBE_PROFILE ?= kuraudo-lab
MINIKUBE_DRIVER ?= docker
MINIKUBE_CPUS ?= 4
MINIKUBE_MEMORY ?= 8192
MINIKUBE_DISK_SIZE ?= 40g
MINIKUBE_KUBERNETES_VERSION ?=
MINIKUBE_EXTRA_ARGS ?=

KUBERNETES_VERSION_ARG := $(if $(MINIKUBE_KUBERNETES_VERSION),--kubernetes-version=$(MINIKUBE_KUBERNETES_VERSION),)

.PHONY: help install-minikube check-local-tools local-up local-status local-down

help:
	@echo "Kuraudo Lab local workflows"
	@echo ""
	@echo "Targets:"
	@echo "  make install-minikube  Check and install minikube"
	@echo "  make local-up      Start the local minikube cluster"
	@echo "  make local-status  Show local minikube cluster status"
	@echo "  make local-down    Delete the local minikube cluster"
	@echo ""
	@echo "Parameters:"
	@echo "  MINIKUBE_PROFILE=$(MINIKUBE_PROFILE)"
	@echo "  MINIKUBE_DRIVER=$(MINIKUBE_DRIVER)"
	@echo "  MINIKUBE_CPUS=$(MINIKUBE_CPUS)"
	@echo "  MINIKUBE_MEMORY=$(MINIKUBE_MEMORY)"
	@echo "  MINIKUBE_DISK_SIZE=$(MINIKUBE_DISK_SIZE)"
	@echo "  MINIKUBE_KUBERNETES_VERSION=$(MINIKUBE_KUBERNETES_VERSION)"
	@echo "  MINIKUBE_EXTRA_ARGS=$(MINIKUBE_EXTRA_ARGS)"

install-minikube:
	./scripts/install-minikube.sh

check-local-tools:
	@command -v minikube >/dev/null || { echo "minikube is required"; exit 1; }
	@command -v kubectl >/dev/null || { echo "kubectl is required"; exit 1; }

local-up: check-local-tools
	@echo "Starting minikube profile '$(MINIKUBE_PROFILE)' with driver '$(MINIKUBE_DRIVER)'"
	minikube start --profile=$(MINIKUBE_PROFILE) --driver=$(MINIKUBE_DRIVER) --cpus=$(MINIKUBE_CPUS) --memory=$(MINIKUBE_MEMORY) --disk-size=$(MINIKUBE_DISK_SIZE) $(KUBERNETES_VERSION_ARG) $(MINIKUBE_EXTRA_ARGS)
	kubectl config use-context $(MINIKUBE_PROFILE)

local-status: check-local-tools
	minikube status --profile=$(MINIKUBE_PROFILE)
	kubectl cluster-info --context $(MINIKUBE_PROFILE)

local-down:
	@command -v minikube >/dev/null || { echo "minikube is required"; exit 1; }
	@echo "Deleting minikube profile '$(MINIKUBE_PROFILE)'"
	minikube delete --profile=$(MINIKUBE_PROFILE)
