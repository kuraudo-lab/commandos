MINIKUBE_PROFILE ?= kuraudo-lab
MINIKUBE_DRIVER ?= qemu2
MINIKUBE_CPUS ?= 4
MINIKUBE_MEMORY ?= 8192
MINIKUBE_DISK_SIZE ?= 40g
MINIKUBE_KUBERNETES_VERSION ?=
MINIKUBE_EXTRA_ARGS ?=

KUBERNETES_VERSION_ARG := $(if $(MINIKUBE_KUBERNETES_VERSION),--kubernetes-version=$(MINIKUBE_KUBERNETES_VERSION),)

.PHONY: help install-minikube install-local-driver check-local-tools check-driver-tools local-up local-status local-down

help:
	@echo "Kuraudo Lab local workflows"
	@echo ""
	@echo "Targets:"
	@echo "  make install-minikube  Check and install minikube"
	@echo "  make install-local-driver  Check and install the selected minikube driver dependency"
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

install-local-driver:
	MINIKUBE_DRIVER=$(MINIKUBE_DRIVER) ./scripts/install-local-driver.sh

check-local-tools:
	@command -v minikube >/dev/null || { echo "minikube is required"; exit 1; }
	@command -v kubectl >/dev/null || { echo "kubectl is required"; exit 1; }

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
	minikube start --profile=$(MINIKUBE_PROFILE) --driver=$(MINIKUBE_DRIVER) --cpus=$(MINIKUBE_CPUS) --memory=$(MINIKUBE_MEMORY) --disk-size=$(MINIKUBE_DISK_SIZE) $(KUBERNETES_VERSION_ARG) $(MINIKUBE_EXTRA_ARGS)
	minikube profile $(MINIKUBE_PROFILE)
	kubectl config use-context $(MINIKUBE_PROFILE)

local-status: check-local-tools
	minikube status --profile=$(MINIKUBE_PROFILE)
	kubectl cluster-info --context $(MINIKUBE_PROFILE)

local-down:
	@command -v minikube >/dev/null || { echo "minikube is required"; exit 1; }
	@echo "Deleting minikube profile '$(MINIKUBE_PROFILE)'"
	minikube delete --profile=$(MINIKUBE_PROFILE)
