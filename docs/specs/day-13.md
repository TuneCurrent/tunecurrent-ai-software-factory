# Day 13 — Review-only patch generation

## Operator contract

Generate from the latest pending or approved revision with read_code and
propose_patch. Require an exact operator grant for the repository, commit
and selected paths. No real grants were provisioned. The local operator file
~/.config/tunecurrent/patch.toml must be a canonical user-owned file (0600)
outside the checkout. Provide roots (absolute paths), workspace (separate
private directory, 0700) and [[grants]] entries with repository, source
(absolute local checkout), commit (full SHA) and paths (exact relative files).
Never accept these settings from a task, model or repository.

```sh
.venv/bin/python -m scripts.patch generate --job "$JOB" --revision "$REVISION" --number "$NUMBER" --digest "$DIGEST" --proposal-id "$ID"
.venv/bin/python -m scripts.patch review "$ID"
```

Use a fresh UUID for generation. Review an existing ID instead of regenerating.
Add --diff for explicit escaped display. For fixture records use --synthetic
to rebuild the deterministic original Git repository and temporary grant.
Smoke commands create pending synthetic tasks even if later inference fails.
No general grant survives. Keep diff output private.

## Acceptance boundary

* Reuse Day 10 isolation. Read only verified, regular, non-executable Python
  files. Bound source to 12 KiB and check the 8192-token context conservatively
  including schema and output allowance. Fail closed on overflow. Check exact
  local model digest before and after one gated non-streaming call.
* Accept closed JSON with an enumerated summary, distinct one-based criteria
  references and edits containing path, old and new. Reject duplicate keys,
  authority fields, invalid references, unsafe text and out-of-scope paths.
  Require one unique, nonempty inline match per edited file and a real change.
  Limit each side to 1024 characters, at most four files and eight changed
  lines total. Enforce tighter task budgets, 16 KiB draft and 32 KiB diff caps.
* Reconstruct in memory. Preserve exact line endings and missing final newline,
  reject mixed endings, check Python AST restrictions and syntax. Sort by path,
  use a/ and b/ headers, explicit ranges, three lines of context and no clock
  data. Hash original and proposed bytes and exact diff with SHA-256.
* Recheck snapshot, fresh Git source and current locked task before insert.
  Alembic 0005 adds patch_proposals with a composite task FK (job, revision,
  digest), base SHA, UUID, time, canonical UTF-8 JSON (96 KiB maximum) and
  SHA-256. Include snapshot, model identity, metrics, draft, hashes, diff and
  review flags. Deny updates, deletion and truncation. Identical persistence
  is idempotent. Conflicting reuse fails. Review verifies integrity, regenerates
  the diff and identifies stale history. No application or execution authority.

## Observed 2026-12-26

Protected 34,291-byte dump from PostgreSQL 17.12, vector 0.8.2, revision 0004.
Restored in disposable test storage and rehearsed migration before development.
Row counts and ordered fingerprints matched before and after migration for
jobs (4), runs (1), events (7), source revisions (3), chunks (4), task
revisions (4), approval states (4), decisions (6) and plans (2). Rechecked
original rows excluding the two new synthetic jobs and their data.
Existing backups, credential file and sandbox pin retained their checksums.

make patch-demo persisted mock ba1e3ed9-0186-45b1-a36d-91ed0a65936c.
The live command behind make patch-live (scripts.patch smoke --live --persist)
passed on the first cold request with Ollama 0.40.21, qwen4:latest,
digest 8669a5d169d3bcf633bb3b7fa6e2cfde3ec41d81468e213e4a1738958d256d91.
Wall 16.598 s, load 11.920 s, prompt 253 tokens in 3.807 s, output 37
tokens in 0.823 s (44.98 tokens/s). ARM64, 48 GiB RAM. Initially unloaded,
then 24 GB at 100% GPU, MLX. System free percentage fell from 80 to 28,
swap occupancy rose from 8107.94 to 14890.12 MiB. These are host observations.

* Proposal 85d666e3-a782-472d-abda-01ce01331830, job 5f1cafd6-99c3-4f59-8a72-094d0cd6bb4b
* Revision 7290aef7-c357-4419-aea3-360f244c707c (1), task digest 869bd29e405779e329af7446d392626352aee3aabdbc6518226beb5e75b97f1d
* example/pricing at c8632403bf6a1f9fd0d5f466a601f356b3f6c2a9, snapshot 31279086-62f6-480d-a3b0-12c6356d85d5
* Diff SHA-256 717ac608da2b40e884997a4a9dc479be00fe873805829a221ed6f1ef971489d4
* Proposal SHA-256 5fbfeaf4277c144a9c158ee0fae4b194d0ea3c44a0559d7cf54f0858f2654f70

Static comparison confirmed only addition became multiplication in pricing.py.
Original source unchanged, workspace removed. Proposed, human review required,
execution_not_authorized=true, untested. On desktop-linux used make db-stop
then make db-up DB_START_EXISTING=1 to reuse the original container despite
a changed local image tag. Same volume and container. Review with --synthetic
--diff matched byte for byte after restart. No schema drift.

make check passed lint, format, mypy and 513 offline cases. make db-test-up,
make db-test and make db-test-stop covered 37 PostgreSQL cases. make db-check,
make repository-demo, make frontend-check (23) and make frontend-build passed.
85 new offline and 14 new database cases cover malformed output, provenance
tampering, authority injection, unsafe paths, ambiguous edits, canary handling,
limits, stale tasks, concurrent persistence and immutability. Sandbox and
transfer code unchanged. No new live sandbox run. Both kind nodes preserved,
dedicated VM empty. Secret detection is heuristic. Parsing cannot prove
behavior, safety or correctness. No generated code was run or applied.
