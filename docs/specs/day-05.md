# Day 5 · Read-only system health

## HTTP contract

GET /healthz returns 200 with `{"status":"ok"}`. GET /readyz returns 200
with `{"status":"ready"}`. These probes have no dependency on Ollama.

GET /api/system/model-status returns 200 with Cache-Control: no-store for
every handled observation, including failures. Example observed response

```json
{"provider":"ollama","model":"qwen4:latest","availability":"available","checked_at":"2026-12-25T20:42:44.974232Z","version":"0.40.21"}
```

Provider and model are fixed. checked_at is UTC at completion. The optional
numeric three-part version is included only after verification.

| availability | Meaning |
| --- | --- |
| available | Exact name found in validated inventory |
| missing_model | Valid inventory without the exact name |
| unavailable | Network failure reaching Ollama |
| timeout | Transport timeout or overall deadline |
| error | Unexpected HTTP, encoding, size, JSON, schema or protocol |

FastAPI GETs /api/version then /api/tags with HTTPX. Connect timeout is 2 s,
read timeout 5 s, combined deadline 7 s and body limit 1 MiB per response.
No proxy inheritance, redirects, retries, generation, private errors or raw
inventory. The installed state says nothing about inference readiness.

## UI acceptance and evidence

Each mounted Overview or Settings tab checks three sources independently on
entry, every 15 seconds while visible and on visibility restoration or manual
refresh. An active batch prevents overlap. Each fetch aborts at 9 seconds.
Unmount clears timers and aborts requests. Invalid payloads show Error,
failed HTTP or network requests show Unavailable and expired observations
show Stale after 30 seconds. A verified version proves provider reachability
even if tags fail. Browser and API clocks should agree. No cross-tab coordination.

Day 4 CI passed both jobs. Local make check passed 64 tests and frontend-check
passed 23. Frontend-build produced dist/index.html. Port 8000 was occupied by
kubectl, so both local processes used FACTORY_API_PORT=8001. Chrome on
localhost:5173 showed Healthy, Ready, Available and Installed. Simulated health
failure recovered on refresh. Only the Vite origin appeared in browser requests.
Overview widths 320, 390 and 1440 px had no horizontal overflow. Automated axe
checks found no violations on dark Overview at 390 and 1440 or light Settings
at 320. No cluster rollout, generation or model load was tested. Synthetic
activity remains labeled Demo data. Real job persistence is deferred to Day 6.
