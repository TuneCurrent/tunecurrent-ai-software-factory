# Day 24 · Release decisions

Run `.venv/bin/python -m scripts.release inspect` on the trusted host. It verifies
the single publication, files, receipt, review and R2 object before requesting
a 24-hour gate. Inspect the canonical body and checksum. Only the operator with
the protected host key may use approved, rejected or revoked with --id and
--digest. The separate merge command requires both values and current GitHub
state. There is no draft transition or automatic follow-on deployment.

After uncertain delivery use recover with the same identity. Never repeat a PUT.
A reserved operation without dispatch requires investigation. PR 1 has already
merged externally. Do not authorize it again.
