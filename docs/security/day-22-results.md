# Local acceptance only

0013 passed fresh and restored rehearsals. Protected backups in .factory/day20
cover 20.dump through 22.dump. The local signed synthetic delivery
1059d597-f134-4cf3-812e-76e180311690 returned 401 with the wrong signature,
200 with a valid one, 200 duplicate and 409 on changed bytes. Delivery
5c7b1b81-7b1f-42df-8a1e-80944da18abb was a semantic duplicate.
Inbox 8c5e5631-f480-44c1-8da7-260cc73d63cd had two suppressions and one
completed publication attempt. The maintenance Celery worker produced
pending_review candidate 4cc96cec-ff1e-4280-8e18-b59c7cef8605. No external
callback, GitHub issue creation, task conversion or execution occurred.

Restarted idle development PostgreSQL and Redis. Compared 27 baseline and
eight new table fingerprints across restart. Queue and schema checks passed.
The queue was empty, so this verifies durable records, not in-flight recovery.
Verified protected checksums. No changes to either cluster or sandbox.

734 offline, 93 existing database, four ledger database, three distributed,
14 reliability and 59 frontend tests passed (907 unique). Both demos and
frontend build passed. Chrome tested four ledger pages at 320, 390, 1024
and 1440 px with keyboard/mobile navigation, both themes and verified R2
inspection. No document overflow or axe violations after fixing headings.
Screenshots are local at .factory/day22/{artifacts,github,events,candidates}-{width}.png.
Still pending GitHub callback and real redelivery. Dedicated broker loss,
worker kill and credential revocation during event processing need further
fault testing. No claim of full external acceptance.

## Recovery follow-up

Five additional distributed regressions passed with disposable PostgreSQL,
Redis and real solo Celery processes. Tests removed only the identified
test message to simulate queue loss, exited the worker during verification,
simulated revoked credentials, and exercised both late success and late
failure after another claim. Every case produced one pending candidate
on attempt two. GitHub was mocked. No token was actually revoked or broker
daemon killed. This covers the outstanding local failure cases above.

## Pull architecture supersedes the external callback gate

Removed the receiver and sender CLI. Two live make github-poll calls returned
zero observations and zero accepted items for the pinned repository. Main
was unchanged and both open lists were empty. Changed data was exercised
only in mocks against disposable PostgreSQL. Verified four durable intents
from initial issue and PR snapshots, an edited issue and a changed main SHA,
zero synthetic delivery IDs, and zero directly authorized tasks.
735 offline, 11 targeted database and worker tests, and 59 frontend tests
passed locally. The frontend build passed. No remote test content was created.
