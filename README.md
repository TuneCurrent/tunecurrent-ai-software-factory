# TuneCurrent AI Software Factory

Day 1 provides a FastAPI service with two probes. It runs without model downloads,
external accounts, databases or queues. Agent execution is planned.

## Run locally

Install Python 3.12 and Make. From the repository root run

```sh
make setup
make check
make run
```

In a second terminal run

```sh
curl -i http://127.0.0.1:8000/healthz
curl -i http://127.0.0.1:8000/readyz
```

Expect HTTP 200 with status values `ok` and `ready`. The first probe checks
responsiveness. The second means startup configuration validated. Invalid
settings prevent startup. Environment variables override optional local
`.env` values. See [.env.example](.env.example) for defaults and reserved fields.

## Local Kubernetes

With Docker running and kind and kubectl installed, run `make cluster-up` once,
then `make deploy` to build, load and roll out the local image. For an image
alone use `make docker-build`. To use the same curl commands after stopping
the local server, run

```sh
kubectl --kubeconfig .factory/kubeconfig --context kind-tunecurrent-factory -n software-factory port-forward svc/api 8000:80
```

Only run `make cluster-down` to intentionally delete the factory cluster and
its local state. The default kubeconfig is separate.

See the [architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md),
[Day 1 specification](docs/specs/day-01.md) and [handoff](docs/HANDOFF.md).

## Local inference library

The async [Ollama client](docs/OLLAMA.md#day-3-client) is available to Python
callers. The API exposes no generation route. Use `make ollama-check` for
metadata only. After checking memory and swap, `make ollama-smoke` deliberately
loads the model for one short request. Neither runs during `make check`.

## Dashboard preview

Use Node 24 or 26 and npm. From the repository root run

```sh
make frontend-install
make frontend-dev
```

Open [localhost:5173](http://localhost:5173). Vite binds only to localhost.
No Python server or model is needed. Use the header button to switch themes.
All metrics, jobs, repositories and logs are samples. The dashboard makes no
service requests. See the [route guide](docs/specs/day-04.md).

Run `make frontend-check` for lint, strict type checking and component tests,
then `make frontend-build` for the production bundle in `frontend/dist`.
Run `make check` separately for Python. CI runs both suites independently.
