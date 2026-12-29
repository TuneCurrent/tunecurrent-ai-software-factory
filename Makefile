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
	$(BIN)/ruff check factory scripts tests migrations
	$(BIN)/ruff format --check factory scripts tests migrations
typecheck:
	$(BIN)/mypy factory scripts tests migrations
run:
	$(BIN)/uvicorn factory.api.main:app --host 127.0.0.1 --port $(FACTORY_API_PORT)
check: lint typecheck test
docker-build: frontend-build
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

COMPOSE := docker compose --env-file .factory/db.env
.PHONY: db-init db-up db-stop db-migrate db-check db-test-up db-test-stop db-test
db-init:
	@mkdir -p .factory
	@if [ ! -e .factory/db.env ]; then \
	    volumes=$$(docker volume ls -q --filter name=tunecurrent-factory-db_factory_data) || exit 1; \
	    if [ -n "$$volumes" ]; then echo "Restore .factory/db.env before continuing" >&2; exit 1; fi; \
	fi
	@umask 077; set -C; if [ ! -e .factory/db.env ]; then $(BIN)/python -c 'import secrets; print("FACTORY_POSTGRES_PASSWORD="+secrets.token_hex(32)); print("FACTORY_TEST_PASSWORD="+secrets.token_hex(32))' > .factory/db.env; fi
db-up: db-init
ifeq ($(DB_START_EXISTING),1)
	$(COMPOSE) start --wait db
else
	$(COMPOSE) up -d --build --wait db
endif
db-stop:
	$(COMPOSE) stop db
db-migrate:
	$(BIN)/alembic upgrade head
db-check:
	$(BIN)/alembic check
	$(BIN)/python -m scripts.checkpoint_schema
db-test-up: db-init
	$(COMPOSE) up -d --build --wait db-test
db-test-stop:
	$(COMPOSE) stop db-test
db-test:
	FACTORY_INTEGRATION=1 $(BIN)/python -m pytest -q tests/test_postgres.py tests/test_vector_db.py tests/test_tasks_db.py tests/test_plans_db.py tests/test_patch_db.py tests/test_execution_db.py tests/test_review_db.py tests/test_workflow_db.py tests/test_durable_db.py tests/test_ledger_db.py tests/test_poll.py::test_restart_and_changes tests/test_poll.py::test_draft_repository_check tests/test_publisher.py::test_publication_lease tests/test_release.py::test_gate

.PHONY: retrieval-demo
retrieval-demo:
	$(BIN)/python -m scripts.retrieval_demo

.PHONY: repository-demo
repository-demo:
	$(BIN)/python -m scripts.repository_demo

.PHONY: sandbox-demo sandbox-live
sandbox-demo:
	$(BIN)/python -m scripts.sandbox_demo
sandbox-live:
	FACTORY_SANDBOX_LIVE=1 $(BIN)/python -m pytest -q -s -m sandbox_live tests/test_sandbox.py

.PHONY: patch-demo patch-live
patch-demo:
	$(BIN)/python -m scripts.patch smoke --mock --persist
patch-live:
	$(BIN)/python -m scripts.patch smoke --live --persist

.PHONY: test-definitions execution-check
test-definitions:
	$(BIN)/python -m scripts.bounded definitions
execution-check:
	$(BIN)/python -m pytest -q tests/test_execution.py

.PHONY: review-demo review-live
review-demo:
	$(BIN)/python -m scripts.review smoke --mock --persist
review-live:
	$(BIN)/python -m scripts.review smoke --live --persist

.PHONY: workflow-demo workflow-live
workflow-demo:
	$(BIN)/python -m scripts.workflow demo
workflow-live:
	$(BIN)/python -m scripts.workflow start

.PHONY: workflow-checkpoint-demo workflow-recovery-test workflow-recovery-live
workflow-checkpoint-demo: workflow-recovery-test
workflow-recovery-test:
	FACTORY_INTEGRATION=1 $(BIN)/python -m pytest -q tests/test_durable_db.py
workflow-recovery-live:
	$(BIN)/python -m scripts.workflow start

.PHONY: queue-up queue-check queue-stop queue-test-up queue-test-stop worker outbox-publisher distributed-test distributed-live
queue-up: db-init
	@$(BIN)/python -c 'from factory.workers.broker import credential;credential(False,True)'
	$(COMPOSE) up -d --no-deps --wait queue
queue-test-up: db-init
	@$(BIN)/python -c 'from factory.workers.broker import credential;credential(True,True)'
	$(COMPOSE) up -d --no-deps --wait queue-test
queue-test-stop:
	$(COMPOSE) stop queue-test
queue-check:
	@$(BIN)/python -c 'from factory.workers.broker import connection;assert connection(False).ping();print("Queue ready")'
queue-stop:
	$(COMPOSE) stop queue
worker:
	$(BIN)/python -m scripts.distributed worker
outbox-publisher:
	$(BIN)/python -m scripts.distributed publish
distributed-live:
	$(BIN)/python -m scripts.distributed start
distributed-test:
	FACTORY_INTEGRATION=1 $(BIN)/python -m pytest -q tests/test_distributed.py tests/test_event_recovery.py

.PHONY: reliability-test
reliability-test:
	FACTORY_INTEGRATION=1 $(BIN)/python -m pytest -q tests/test_reliability.py -k "test_reliability and not test_backoff and not test_untrusted"

.PHONY: r2-check artifact-test artifact-live
r2-check:
	$(BIN)/python -m scripts.artifacts inventory
artifact-test:
	$(BIN)/python -m pytest -q tests/test_artifacts.py
artifact-live:
	$(BIN)/python -m scripts.artifacts review

.PHONY: github-check github-test
github-check:
	$(BIN)/python -m factory.integrations.github
github-test:
	$(BIN)/python -m pytest -q tests/test_github.py tests/test_poll.py tests/test_events.py

.PHONY: github-poll github-watch
github-poll:
	$(BIN)/python -m factory.integrations.poll
github-watch:
	$(BIN)/python -m factory.integrations.poll --watch

.PHONY: draft-check
draft-check:
	$(BIN)/python -m scripts.draft_check

.PHONY: factory-images factory-kind-load factory-k8s-deploy factory-k8s-status factory-k8s-verify factory-k8s-logs factory-k8s-dashboard staging-status staging-preflight staging-verify staging-rollback-demo
factory-images: frontend-build
factory-k8s-deploy: factory-isolation
.PHONY: factory-isolation
factory-isolation:
	$(KUBE) apply -f deploy/local-isolation.yaml
factory-images factory-kind-load factory-k8s-deploy factory-k8s-verify:
	$(BIN)/python -m scripts.cluster $@
factory-k8s-status:
	$(KUBE) -n software-factory get deployments,pods,svc,endpointslices
factory-k8s-logs:
	$(KUBE) -n software-factory logs deploy/api --tail=30
factory-k8s-dashboard:
	$(KUBE) -n software-factory port-forward --address=127.0.0.1 svc/api 18080:80
staging-status:
	$(KUBE) -n factory-staging get deploy,pods
staging-preflight staging-verify staging-rollback-demo:
	$(BIN)/python -m scripts.staging $@

.PHONY: monitoring-deploy monitoring-grafana monitoring-traces monitoring-prometheus factory-kind-test
monitoring-deploy:
	$(BIN)/python -m scripts.monitor
monitoring-grafana:
	$(KUBE) -n factory-monitoring port-forward --address=127.0.0.1 svc/grafana 13000:3000
monitoring-traces:
	$(KUBE) -n factory-monitoring port-forward --address=127.0.0.1 svc/jaeger 16686:16686
monitoring-prometheus:
	$(KUBE) -n factory-monitoring port-forward --address=127.0.0.1 svc/prometheus 19090:9090
factory-kind-test:
	FACTORY_KIND_ACCEPTANCE=1 $(BIN)/python -m pytest -q tests/test_kind_live.py

.PHONY: timeline-verify alerts-verify
timeline-verify alerts-verify:
	$(BIN)/python -m scripts.incidents

.PHONY: evaluate evaluate-live
evaluate:
	$(BIN)/python -m scripts.evaluate
evaluate-live:
	$(BIN)/python -m scripts.evaluate --live

.PHONY: benchmark benchmark-live
benchmark:
	$(BIN)/python -m scripts.benchmark
benchmark-live:
	$(BIN)/python -m scripts.benchmark --live

.PHONY: acceptance recovery-acceptance readiness-report
acceptance:
	FACTORY_INTEGRATION=1 $(BIN)/python -m pytest -q -s tests/test_distributed.py::test_workers tests/test_release.py::test_gate
recovery-acceptance: workflow-recovery-test reliability-test
readiness-report: factory-k8s-verify factory-kind-test staging-verify timeline-verify
