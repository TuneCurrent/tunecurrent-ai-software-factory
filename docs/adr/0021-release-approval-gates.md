# 0021 · Separate release authority

Keep earlier task, plan, patch, evidence and publication gates. A host-only
32-byte key authenticates each canonical target and decision using HMAC.
Its fingerprint identifies the operator key, not an individual user account.
Keep it outside containers. A row lock serializes revocation and consumption.
Consumption commits intent. Phase and epoch compare-and-set fence dispatch.
No transaction spans network calls. After dispatch cancellation cannot undo a
remote effect. Reconcile the two parents and reviewed tree. GitHub checks the
head SHA atomically but the base can race preflight. Require clean protected
state and strict checks. Unknown status fails closed.
