# Repository event intake

Start make webhook-ingress on loopback 18222. In another terminal use
make webhook-live for the signed synthetic issue only, before pinning a hook.
Start .venv/bin/python -m scripts.events worker and invoke
.venv/bin/python -m scripts.events publish once per due event. Publication
claims expire after 60 seconds. Reinvoke after queue loss or worker failure,
up to three claims, then inspect manually. Stop with Ctrl-C. The maintenance
worker validates the pinned repository through the read PAT before recording
pending_review. No workflow tasks are registered there. The outbox admits
64 outstanding events under the same admission lock as workflow dispatch,
with a separate event budget. PostgreSQL failure returns 503. Redis failure
leaves intent durable. Monitor phase and attempt in github_outbox.

## External acceptance outstanding

Obtain separate approval for a specific HTTPS callback and webhook creation.
Forward only POST /api/webhooks/github to the dedicated ingress, never Vite
or the main API. Require TLS validation and cap requests at 256 KiB. Preserve
raw bytes and signature headers, disable body logging and rate limit upstream.
In the configured repository under Settings → Webhooks → Add webhook,
choose application/json, supply the separate webhook secret locally, enable
SSL verification and select Issues, Pull requests and Pushes. Verify ping in
Recent Deliveries and match its UUID to github_deliveries. Pin the numeric
FACTORY_GITHUB_HOOK_ID in the protected file. Rotate secrets in coordination
with GitHub. Header identity is auxiliary because HMAC covers only the body.
Have the operator open an approved synthetic issue and compare delivery,
event, candidate and outbox IDs. With authorization redeliver and confirm
the duplicate count increases without another candidate. Never use the
synthetic test as evidence of a GitHub-originated delivery.

See [event schemas](https://docs.github.com/en/webhooks/webhook-events-and-payloads).
Only issues opened/edited/reopened, PR opened/synchronize and nondeleted
main pushes are eligible. Ping is receipt-only. Do not trust titles or text.

### Worker upgrade and recovery

Stop old maintenance publishers and workers together before upgrading.
Each message now carries the event UUID and a bounded attempt number.
Old one-argument messages cannot authorize processing. Reclaim due rows
using the publisher after 60 seconds, respecting the three-attempt cap.
During repository verification, a worker can lose its claim. Both success
and failure writes require a matching unexpired published attempt.
Run make distributed-test with db-test and queue-test running. The test
advances deadlines only in a UUID-named disposable database.
