# Private artifact export

Use an owner-only 0600 .factory/r2.env with FACTORY_R2_ keys ACCOUNT_ID,
ACCESS_KEY_ID, SECRET_ACCESS_KEY, BUCKET (tunecurrent-factory-artifacts),
ENDPOINT_URL (HTTPS account hostname under r2.cloudflarestorage.com) and REGION (auto).
Use private bucket-scoped object read/write credentials. Prefix validation is local.
Run make r2-check for bounded inventory, make artifact-test for offline checks.
Only invoke make artifact-live with authorization. Use python -m scripts.artifacts
cancel UUID or review UUID to cancel or reclaim an expired review export.
Crash is restricted to synthetic evaluation data. Use recover UUID after 25 seconds.
Retain indefinitely pending explicit operator action. Review unreferenced keys
after 30 days. Inventory covers the first 100 keys and 101 export rows only.
