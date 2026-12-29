# 30-day plan

Days 1 through 13 are implemented locally. Day 11.1 verified the fixed synthetic suite in a dedicated ARM64 VM. Day 14 passed both live pricing controls and database restart verification. Day 15 added local advisory reviews and a verified read-only dashboard. Day 16 completed a live advisory workflow with in-memory checkpoints. Days 17–19 passed combined live recovery acceptance. Days 20–21 passed live storage and metadata checks. Day 22 uses outbound polling with no callback. Day 23 completed live draft publication. Days 24–26 added host gates, a verified synthetic rollback and local monitoring. PR 1 merged externally. Music staging remains gated. Days 27–30 delivered the local operations UI, evaluation fixtures, benchmarks and scoped acceptance. Production remains blocked. See [assessment](ACCEPTANCE.md).

| Day | Deliverable |
| --- | --- |
| 1 | API probes, settings, checks, CI and local kind deployment |
| 2 | Verify native Ollama model availability, memory and kind connectivity |
| 3 | Add typed local inference client, timeouts and single-request gate |
| 4 | Build React, TypeScript, Vite, Tailwind CSS and shadcn/ui dashboard shell |
| 5 | Display service health and model availability |
| 6 | Add PostgreSQL migrations and run records |
| 7 | Add pgvector retrieval with source attribution |
| 8 | Define validated task inputs and approval states |
| 9 | Generate structured plans for human review |
| 10 | Add repository allowlists and scoped checkout rules |
| 11 | Build isolated execution sandbox with resource limits |
| 12 | Test containment, prompt injection and secret handling |
| 13 | Propose review-only patches from verified isolated workspaces |
| 14 | Run bounded test jobs and capture results |
| 15 | Review diffs and present findings in the dashboard |
| 16 | Connect stages with LangGraph |
| 17 | Persist checkpoints and verify recovery |
| 18 | Distribute work with Redis and Celery |
| 19 | Test idempotency, cancellation and bounded retries |
| 20 | Store redacted artifacts in Cloudflare R2 |
| 21 | Authenticate GitHub integration with least privilege |
| 22 | Poll GitHub and deduplicate review candidates |
| 23 | Create draft pull requests with test evidence |
| 24 | Enforce revision-specific human merge and deployment approvals |
| 25 | Deploy approved builds to staging and test rollback |
| 26 | Add correlated logs, metrics and traces |
| 27 | Dashboard run timeline and failure alerts |
| 28 | Build repeatable quality and safety evaluations |
| 29 | Benchmark latency, memory and recovery on target hardware |
| 30 | Exercise end-to-end release gates and document operations |
