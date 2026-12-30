# Pending custody and installed recovery on 30 December 2026

The [combined record](combined-custody-2026-12-30.json) covers source
`6c7bb26d0469b3b46285581f6ecc3b96fca9fc37` over the
[policy candidate](combined-matrix-2026-12-30.md). The integration includes
PR114 at `44adc54347f4fce8c8371053eacd842fc3385a96`. The shared lease reason
now covers refusal of partial work as well as whole targets. A missing holder
or a holder for a different unit preserves the group.

## Serial controls

Follow the [integration plan](../execplans/marathon-136-integrated.md). The
local gates passed with 4092 passes, 815 skips and ten snapshots. The separate
contract search confirmed 33 required checks within the declared bounds. The
serial process controls passed 29 tests. All 101 rows and 57 directed cases
passed setup, call and teardown. The matrix witnessed all 656 input pairs and
1054 of 1311 execution pairs. The record lists the exclusions and binds the
witness assignments by digest. The reduced model reached 330 pairs.

The execution checks rejected a changed first refusal, an observation before
entry, a false completion, an omitted read and an early read. Dropping a sole
witness lost coverage. Coverage alone accepted a different plan digest. The
separate assignment check rejected that change. A real pending link continued
to protect the private target after both the writer and lock holder exited. The
process and Cargo detectors for that last control were injected.

## Installed recovery

Repeat the [installed procedure](installed-cargo-2026-12-30.md) with the new
source and wheel pins. On ibara the first admission refused an extra Cargo job
override before execution. With the override removed the harness supplied its
own single-job limit. The pinned cargo-sweep 0.8.0 lane passed 46 tests. All
twelve pristine comparisons and the twelve installed copies ran, with six
additional installed controls. The installed corpus passed 49 cases. Only the
cleaner removed the six entries in the per-unit example.

Wheel SHA-256
`73c9d4f174e18145d0e2d8cd2dd95978f18e176ceb24277a886836ca6bd4ba50` passed 17
recovery cases on XFS mount 678 with relatime. All 160 offline workload
commands matched the linked procedure. The four legacy versions through Cargo
1.99.1 and the per-unit 1.100.1 exercised host, custom and explicit triple
builds. Both newest versions acquired the conditional lock on first build after
check. The trials removed 146 expected entries including directories and
rebuilt successfully. This count does not measure freed space.

The largest sampled target allocation was 96993280 bytes. Minimum sampled free
space was 30488055808 bytes. The installed lane including comparison took
330.17 seconds with peak resident size 119136 KiB. Wrong source and wheel pins
failed independently between successful identity checks. All 17 private cases
reported teardown. The verified export and installation were removed after
their original identities were confirmed.

No Buildlimits supervisor ran here. These serial rebuilds cannot qualify a
managed writer, detached cache work, a service or a lost handoff reply. Roadmap
4.2.1 remains open.
