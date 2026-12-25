FACTORY_API_PORT ?= 8000
BIN := .venv/bin
IMAGE := tunecurrent-factory-api:dev
CLUSTER := tunecurrent-factory
CONFIG := $(CURDIR)/.factory/kubeconfig
KUBE := kubectl --kubeconfig "$(CONFIG)" --context kind-$(CLUSTER)

.PHONY: setup test lint typecheck run check docker-build cluster-up cluster-down deploy
setup:
	python3.12 -m venv .venv
	$(BIN)/python -m pip install -e '.[dev]'
test:
	$(BIN)/python -m pytest -q
lint:
	$(BIN)/ruff check factory scripts tests
	$(BIN)/ruff format --check factory scripts tests
typecheck:
	$(BIN)/mypy factory scripts tests
run:
	$(BIN)/uvicorn factory.api.main:app --host 127.0.0.1 --port $(FACTORY_API_PORT)
check: lint typecheck test
docker-build:
	docker build -t $(IMAGE) .
cluster-up:
	mkdir -p .factory
	kind create cluster --config deploy/kind.yaml --kubeconfig "$(CONFIG)" --wait 120s
cluster-down:
	kind delete cluster --name $(CLUSTER) --kubeconfig "$(CONFIG)"
deploy: docker-build
	kind load docker-image $(IMAGE) --name $(CLUSTER)
	$(KUBE) apply -f deploy/k8s/namespaces.yaml
	$(KUBE) apply -f deploy/k8s/api.yaml
	$(KUBE) -n software-factory rollout restart deployment/api
	$(KUBE) -n software-factory rollout status deployment/api --timeout=120s

.PHONY: ollama-check
ollama-check:
	python3.12 scripts/ollama_check.py

.PHONY: ollama-smoke
ollama-smoke:
	$(BIN)/python -m scripts.ollama_smoke

.PHONY: frontend-install frontend-dev frontend-check frontend-build
frontend-install:
	npm --prefix frontend ci
frontend-dev:
	npm --prefix frontend run dev
frontend-check:
	npm --prefix frontend run lint
	npm --prefix frontend run typecheck
	npm --prefix frontend test
frontend-build:
	npm --prefix frontend run build
