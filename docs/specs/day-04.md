# Day 4 · Dashboard shell

Run the [local preview](../../README.md#dashboard-preview) with npm ci via
make frontend-install. The dark default and optional light theme share a
sticky demo indicator. Desktop navigation becomes a modal drawer at 860 px.

| Route | Behavior |
| --- | --- |
| / | Four metrics, selectable throughput period, stage counts, recent jobs and model defaults |
| /jobs | Search by title, ID or repository, combine with status and clear empty results |
| /jobs/:id | Sample timeline, assignments, logs, tests and review. Try /jobs/JOB-1284 |
| /agents | Planned responsibilities |
| /repositories | Example repositories pending GitHub integration |
| /workflows | Proposed seven-stage process including human approval |
| /settings | Read-only defaults and integration placeholders |

Unknown routes and job IDs provide recovery links. All operational data
is synthetic. No authentication, job submission, execution, inference,
backend reads or deployment are included.

Local verification used Node 26.12.0 and npm 11.20.0. The lockfile installed
with npm ci. ESLint, strict TypeScript, nine Vitest component cases, Vite
build and all 49 Python tests passed. Chrome overview checks at 320, 390,
1024 and 1440 px showed no horizontal page overflow. Automated axe checks
reported no violations on the dark overview at 390 and 1440 px. Mobile checks
covered Escape dismissal, search, job navigation and theme persistence.
These checks do not cover every assistive technology or browser.
