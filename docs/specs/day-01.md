# Day 1 acceptance contract

On Python 3.12, make setup installs the editable package and development tools.
Make check runs Ruff lint and formatting, strict mypy and pytest. With defaults,
GET /healthz returns HTTP 200 and {"status":"ok"}. GET /readyz returns HTTP 200
and {"status":"ready"} without network dependencies. Reject invalid configuration
before serving. Validate the non-root image and probes in an isolated kind cluster
when available. CI runs setup and checks on pushes and pull requests.

Keep future package boundaries importable but empty. Exclude model calls,
storage, workflows, dashboard and untrusted execution. See the [roadmap](../ROADMAP.md).
