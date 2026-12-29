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
