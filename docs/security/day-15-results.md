# Day 15 verification — 2026-12-26

## Measured review

One cold local qwen4:latest request, 100% GPU placement after loading,
24 GB reported, host free percentage 86 before and 30 after. No download,
correction, alternate provider, new permit or sandbox workload.

* Model digest 8669a5d169d3bcf633bb3b7fa6e2cfde3ec41d81468e213e4a1738958d256d91
* Proposal 85d666e3-a782-472d-abda-01ce01331830
* Task revision 7290aef7-c357-4419-aea3-360f244c707c
* Review 5332faed-04d3-4450-8e50-ec2db4cae07e
* Evidence SHA-256 9ef782a7c4fd00101d375ea8eac770201444347ae3c8d795521549978e5b8bf3
* Review SHA-256 6245d06bab7aa1e02e0631aead505471309f63cabdba7fe02af1acb923b84c06
* Wall 16.247 s, load 10.230 s, prompt 526 tokens in 4.565 s,
  output 59 tokens in 1.422 s, 41.50 output tokens/s.

Independent schema, provenance, control and transactional freshness checks
passed. The model selected no_blocking_findings, zero findings, supported
arithmetic, signature, scope and test support. It judged that the change
appears to address the objective and identified the five synthetic cases as
the limit. No individual finding citations were emitted. Invalid citations
were tested offline. This opinion grants no approval.

Existing evidence only: original 0/5 passed (expected, guest 15, 0.771204 s),
patched 5/5 (guest 10, 0.542318 s), both clean. See Day 14 for identities.
The independently labeled mock record is b52da1c6-2b7d-4bdf-b441-624beabc1f79.

## Persistence and regression

A mode 0600 backup of 48,712 bytes restored into disposable PostgreSQL.
Fresh and populated 0006→0007 upgrades passed Alembic checks. Counts and
ordered fingerprints matched across 49 rows in 11 existing tables. Only the
factory database was stopped and started with DB_START_EXISTING=1. The live
inspect output, canonical proposal review, both terminal reviews and all
prior rows matched after restart. No drift. The original volume, credentials,
backups, pinned empty Colima runtime, desktop-linux context and kind nodes
were preserved.

make check passed Ruff, formatting, strict mypy and 623 offline cases. The
65 skips cover 64 separately passing PostgreSQL cases and the excluded live
sandbox test. make repository-demo, make review-demo, make review-live,
make db-test-up, make db-test, make db-test-stop, make db-check,
make frontend-check (34 tests) and make frontend-build passed.
721 total. Tests include stale revisions during inference, immutable replay,
rollback, timeout, cancellation, malformed or over-budget drafts, authority
injection, canaries, control binding, sanitized responses and explicit diff
access. A missing-record error initially returned 409 and was corrected to 404.

## Browser

Chrome with the real loopback API showed the live review, both controls and
escaped diff at 320, 390, 1024 and 1440 CSS pixels. Document widths matched
viewports. Checked mobile drawer, keyboard activation, split view, provenance
and a real missing review. Empty, integrity failure and unavailable states
used intercepted responses. Axe reported zero violations on the list, dark
and light details, split and mobile checks. Automated checks do not establish
full accessibility. Malicious text, filters, clipboard and cancellation were
tested separately in jsdom. Screenshots remain ignored in .factory/day15/
(overview.png, split.png, findings.png, mobile.png, dark.png).
