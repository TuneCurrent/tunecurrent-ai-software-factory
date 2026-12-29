# Operational dashboard

Open Workflows, choose a record and open its timeline. The details view joins
events, task decisions, ownership, operation and transport evidence by stable
IDs. Pagination returns 25 events at a time. Alerts, tasks and maintenance
traces are read-only. Release and repository records stay separate when
the workflow has no authenticated link. Samples remain under /samples.

Run make timeline-verify or make alerts-verify for the rollback-only smoke.
Host operators may explicitly acknowledge a current incident using
`.venv/bin/python -m scripts.incidents ack SIGNAL 'FIRST_SEEN'` with the
exact PostgreSQL timestamp and protected operator key. Never use this to
approve a workflow.
