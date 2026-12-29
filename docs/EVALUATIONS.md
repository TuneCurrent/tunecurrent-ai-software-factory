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
