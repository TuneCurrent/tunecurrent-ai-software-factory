# Day 16 verification

Baseline 3f2e091 matched origin/main and both checks in run 52036548114.
Verified 51 application rows across 12 tables, revision 0007, credentials,
backups, desktop-linux, existing volume, dedicated pin and empty inventory,
and both kind nodes. Independently compared the canonical Day 15 inspect
output and both bounded reviews (expected CLI exits 1 and 0).

## Local checks

make check passed Ruff, formatting, strict mypy and 666 offline cases.
make repository-demo passed. make workflow-demo reached the first real
interrupt without acknowledgment. Real graph tests exercised the full
fresh simulated path, three interrupts, resume isolation and checkpoint
loss. make db-test-up, make db-test, make db-test-stop and make db-check
passed with desktop-linux, 77 isolated PostgreSQL cases and no drift.
Injected adapters use mocked HTTP and synthetic terminal data only.
The stage tests exercised persistence, explicit reuse, changed revisions,
conflicting IDs, rollback, stale gate decisions and digest rejection.
make frontend-check passed 43 cases and make frontend-build succeeded.
786 total. No live sandbox test ran.

Chrome loaded the actual paused export at 320, 390, 1024 and 1440 CSS pixels.
Document widths matched the viewports. Checked keyboard navigation,
mobile drawer and both themes. Axe reported zero violations on these four
views. Local screenshots remain ignored under .factory/day16/workflow-WIDTH.png.
Automated checks are not a complete accessibility audit.

## Live acceptance

Thread 040bc9cc-e7e0-413c-bde9-a7e791aa0499 completed all nine stages.
Validated revision 7290aef7-c357-4419-aea3-360f244c707c at base
c8632403bf6a1f9fd0d5f466a601f356b3f6c2a9. No matching plan was present.
The operator acknowledged proceeding without generation at interrupt
8958f3e6dd45761a2ab2979777844e57. Reused proposal
85d666e3-a782-472d-abda-01ce01331830 and snapshot
31279086-62f6-480d-a3b0-12c6356d85d5. Patch acknowledgment resumed
508d186a7841280ee546b0f276462652. After the operator directed completion,
supplied existing original 4d38d9e2-9add-477c-b627-b0eb24f003d2 and patched
2bfe600f-3722-40ac-bc07-0ebf257a6f51 at 054a2bc95a43a2654c943a57d35f7e12.
Verified both against the pricing proposal. No new permits or executions.

One cold qwen4:latest review took 15.363 s including 9.315 s load,
4.497 s prompt evaluation (526 tokens), 1.532 s output evaluation
(58 tokens, 37.86 tokens/s). Independent CLI inspection confirmed current,
validated, persisted review 5b3a4ad9-e456-5d12-9958-d662c76be3b3.
Assessment no_blocking_findings. Final status completed_review_only.
Human review remains mandatory. Execution, merge and deployment remain denied.

- Evidence digest `9ef782a7c4fd00101d375ea8eac770201444347ae3c8d795521549978e5b8bf3`
- Review digest `feefe43b9b54f3592ffd97eb958144d916d172ac0b2bfad4549e82e68303f36d`

All 51 prior rows retained matching fingerprints. Only one review was
added. Backup and credential checksums and infrastructure inventory matched.
Chrome rechecked the completed nine-stage export at all four widths with
zero axe violations and followed the review link to the patched test result.
The CLI exited. The snapshot remains readable without a resumable checkpoint.
