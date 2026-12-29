# Release verification

0014 backup listed 210 entries. Fresh and restored rehearsal preceded 0015.
All 36 original table fingerprints matched after migration. make check passed
777 offline tests and the focused PostgreSQL run passed nine including the
concurrent consumer race.

Publication 59353c87-b2f2-5674-b6d8-7a4638b127f4 and R2 reference
0f1e3713-542c-5074-9b19-78567ae13de7 verified. Gate
0bd90f6e-90b9-4eda-97e5-6e0f4df48232 denied consumption while pending.
Superseded because PR 1 was already merged at 7bdeff91f8a085035268d6b8740cc508170f5d6c.
Parents 4a21b24bd90325d6456c9571d9a11a7d0e23a968 and 078f03bae3d43bb4bbced6b4ba38e3b7ab84ba8f
and both file blobs matched. GitHub reported unprotected main, no reviews
and 403 for detailed protection and checks. No factory merge or ready write.
