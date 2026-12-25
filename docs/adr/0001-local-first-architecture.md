# ADR 0001 · Local-first architecture

Accepted for Day 1.

The target is a 48 GB Apple Silicon MacBook Pro. Keep inference native to
macOS for access to Apple acceleration and start with one concurrent request.
Use kind for repeatable service deployment and a separate kubeconfig to avoid
changing other projects. Keep the API runnable directly for fast tests.

This avoids mandatory hosted inference costs. It requires testing host
connectivity, model availability and memory use before enabling workflows.
GitHub and R2 will require separately scoped remote access when integrated.
