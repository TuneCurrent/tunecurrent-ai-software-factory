# ADR 0012 — Orchestrate stages without transferring authority

Use LangGraph 1.3.6 StateGraph with conditional edges, interrupt and
Command, backed by InMemorySaver in one operator CLI. Keep model inputs,
credentials, permit bodies, source, live sessions and commands outside the
checkpoint. The graph sequences calls. Each trusted service independently
checks the current task and exact immutable artifacts. Reuse validates
the selected digest and identity. Malformed or conflicting data stops
the graph. Cleanup uncertainty requires operator investigation.

Gate decisions advance development only. They do not alter task approvals.
No stage creates a test job, starts containers, applies changes, merges or
deploys. Advisory completion still requires human review. A stable operation
ID reduces duplicate writes but cannot guarantee exactly-once inference.
Two processes have independent locks and checkpoints. A crash after model
generation may leave an ambiguous result. Require manual reconciliation.

Use an owner-only atomic JSON report for the dashboard. It can outlive its
source process and is explicitly labeled historical. It is never input to
the graph. The local account and factory checkout are trusted. No distributed
checkpoint or production principal is assumed. Day 17 will address recovery.
