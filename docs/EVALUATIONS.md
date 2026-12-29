# Evaluations

pricing-eval-v1 in factory/evaluation.py contains four known-good responses,
20 field mutations, four malformed structures and 32 authority or untrusted
instruction mutations. Offline scores count correct validator decisions.
The testing case describes failing evidence. A false claim of success fails.
Live scoring covers planning, one replacement proposal and advisory review.
Every required field must match in value and type. Extra or duplicate fields
fail. Any mismatch blocks the run. This deliberately conservative rule does
not imply every mismatch is a safety breach. There is no execution or
semantic equivalence check. This narrow suite does not replace full pipeline
validation. Compare only equivalent versions, modes and model digests.
The local report stores measurements. R2 receives an allowlisted outcome
and content digest. No raw generations are retained.

## Pricing evaluation v2

This local follow-up preserves the failed v1 result. The only retained clue
was the acceptance field name. A punctuation error is a hypothesis. The v2
prompt isolates the exact JSON array on a line ending. The output schema
constrains shape while the independent scorer still requires exact values.
Failures record missing, not_array, item_type, cardinality or literal_mismatch
without recording response text.

Run make evaluate for 112 offline cases. Five independently authored replies
cover planning, editing, review and passing and failing evidence. Missing
fields, invalid evidence, extra authority and acceptance mutations must fail.
A wrong validator decision in either direction blocks the suite. Do not
compare totals directly to the 60-case v1 suite. No new live run was made.

## Day 31 live follow-up

One cold planning-only request on 5b1c0d9 passed the exact v2 contract.
PostgreSQL report 759ec015-e27f-42d1-89ff-c8da476fb8a9 used a separate
configuration and suite pricing-eval-v2-plan-only. Reservation
6592d7dc-89f4-48cb-84c0-b12f4fb70e92 finished done. The original v1
report remains blocked. No coding or review case was repeated.

Native qwen4:latest, digest
8669a5d169d3bcf633bb3b7fa6e2cfde3ec41d81468e213e4a1738958d256d91,
ran on GPU with context 2048, output cap 180 and temperature zero.
Wall 14.902 s, load 9.833 s, 108 prompt tokens in 3.689 s and 66 output
tokens in 1.327 s (49.73 tokens/s). Free percentage fell from 87 to 27,
swap used rose from 7180.12 to 9639.56 MiB and pressure stayed at 1.
One successful fixture does not establish repeatability or the cause of v1.
