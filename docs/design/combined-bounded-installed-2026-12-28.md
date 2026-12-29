# Installed recovery with bounded native evidence

Candidate `44737ae1718291066bf1fc881cf99cd80fac79d4` qualifies the repaired
installed lane against base `e25fbf8c62f39ca615c3a954e5b9405b9e36eae7` and
runtime `c46dbe31dc1ea936073149fb3f6f111f47eb071f`. The wheel SHA-256 is
`52eb7107e5e90d833eb80461b66fae6c4488b3a45632c2dbe20ae2c3c8a4ece7`. Its
original filename is `rust_cleanup-0.1.0-py3-none-any.whl`.

The [structured receipt](combined-bounded-installed-2026-12-28.json) retains
all native observations, programme identities, build inputs, controls,
resources, completion markers and independent readback. This is the installed
Cargo repeat within roadmap 3.2.3 and #136 M4r. Integrated stack and baseline
reconciliation remain required before that roadmap item is complete. Managed
concurrency, owner loss, scale, systemd, release and deployment remain separate
gates.

## Executed cases and controls

[Run 52392966493](https://github.com/leynos/rust-cleanup/actions/runs/52392966493),
job 162061920534, passed all seventeen independently named native cases
without skips, errors or failures. All five toolchains exercised host, custom
`acceptance` and explicit host-triple profiles. The two newest versions also
exercised check-first recovery and conditional-lock creation; their host cases
included full clean and ordinary rebuild.

| Cargo   | Actual layout | Cases |
| ------- | ------------- | ----- |
| 1.96.0  | Legacy        | 3     |
| 1.97.1  | Legacy        | 3     |
| 1.98.1  | Legacy        | 3     |
| 1.99.1  | Legacy        | 4     |
| 1.100.1 | Per-unit      | 4     |

The actual port recorded 160 offline single-job Cargo workload commands, 51
installed cleaner invocations and 146 removed member paths across seventeen
library groups. Targets, unrelated outputs, examples and generated build-script
output remained protected. Ordinary build/check/test recovery and paired
no-change repeats passed. Build script run units remain ineligible.

Seven semantic corruption controls passed. Three source/runtime/wheel
substitutions were refused before any case. Removing one actual terminal from a
copy of the successful JUnit produced the required refusal. The
[source repair receipt](installed-qualification-bounds-2026-12-28.json)
separately records 235 focused controls, eight specific-red restored faults and
all eight local gates: 4,037 tests, 810 explicit optional/native skips and
twelve snapshots. Source skips do not replace this native execution.

## Independent packet verification

The downloaded
[artefact 18090113197](https://github.com/leynos/rust-cleanup/actions/runs/52392966493/artifacts/18090113197)
contains 413,111 ZIP bytes and 23 closed members. Its Actions API SHA-256 is
`1c1b77c6d756e492978fddf9877e6238f0a96940ebb6f50d3bf94289fd76c16b`. All member
sizes/hashes matched. Independent run/job/live-PR records, workflow
`595968c432de73ed6b010edeb25f0c99f57b93fb` and its exact Git parents/file
bytes, and 687 inputs exported from the exact candidate all matched. The API
job start matched both preflight surveys. CI 52392966485 and Act 52392966488
passed.

The downloaded validator checked exact command order, arguments, profiles and
fixed flags, all 51 Cargo/rustc/rustdoc programme records, and stable
per-version identities. Every case retained Rustup, resolved toolchain
root/host, actual standard-library hashes and raw mount evidence. These are
observed native input identities; rustc and Rustup have no independently
maintained commit allowlist. The existing Cargo commit-prefix allowlist remains
authoritative.

Both actual JUnit reports were streamed through the pinned pytest 9.2 adapter
with original setup/call/teardown accounting. Native XML was 2,221 bytes under
its 4 MiB budget; controls XML was 1,761 bytes under 1 MiB. Each immutable
marker binds exact bytes, digest, budget and exactly one completed
finalization. The independent downloaded verifier checked both markers.
Partial, missing or mismatched reports cannot qualify.

## Platform, measurements and retirement

The runner reported Python 3.14.11, uv 0.14.0 and resolved setuptools 84.2.1.
The build backend is observed resolution; the runtime lock does not pin it. All
case directories were on ext4/relatime, mount 28, kernel flags 4096; the raw
mount entry and coalesced classification are retained per case.

The job took 130 seconds. Minimum sampled available space was 88,482,828,288
bytes; maximum sampled target allocation was 97,181,696 bytes. Reported case
wall times total 62.4901 seconds. The largest reported session child RSS was
224,136 KiB, using RUSAGE_CHILDREN. This is not aggregate process-tree peak
memory; sampling can miss short peaks. No measured freed-byte claim follows.

All seventeen physical case teardowns passed. The installed subject was
reverified after the cases, the exact wheel preserved, and the still-owned
installation stage verified absent after retirement. No real agent tree or
shared-host compiler was used. The temporary evidence and failed controller
attempts remain subject to their scratch leases, whose expiry permits review.

Path and case tags in the JSON have an explicit inverse map. The promotion
controller verified lossless reconstruction of the original observations;
original packet hashes stay distinct from normalized durable fields. The hosted
artefact expires 11 January 2027. Qualification applies to the named
candidate/wheel/workflow, with later metadata commits identified separately.

The earlier
[eec provenance repeat](combined-current-producer-installed-2026-12-28.md)
retains its original 21-member protocol. The initial `042b` run omitted
retained stdlib/Rustup/raw-mount inputs and remains limited historical
evidence. The capture and report bounds implemented here do not establish an
arbitrary-plugin memory bound. Generic deadlines do not establish descendant
retirement. Other filesystems/mount modes, actual Buildlimits participants,
directed native concurrency, scale and installed scheduled operation remain
open.
