# Concurrent Cargo qualification delivery programme (4.2.2)

Status M1 preparation, 28 December 2026. This is a design and evidence survey.
No stress, Cargo, service, mount or qualification run has taken place under
this plan. Record the actual predecessor, candidate revision, PR and reviewed
changes here before starting. Until then leave roadmap 4.2.2 open.

## Purpose and success

An operator can run one combined cleanup while Cargo writers are building or
waiting. The cleaner preserves busy or uncertain trees, still removes
independent eligible material, and releases locks on cancellation. It exposes
unresolved pressure. The user can distinguish genuine reclamation from a
preview, a missed root or an unsupported layout. Show which observations
justify these statements, how much waiting writers experienced, what work
completed and what this cost on the measured host.

## Progress

- [x] 2026-12-28. Reconciled the numbered requirement, earlier measurements,
  matched custody trials, current PR pins and the slow-first-group conflict.
- [ ] Confirm prerequisites, integrate the producer and review this plan.
- [ ] M1. Prove admission and validate host-free observers and controls.
- [ ] M2. Reproduce the baseline and measure bounded mixed workloads.
- [ ] M3. Direct races between installed cleaners, launchers and real Cargo.
- [ ] M4. Qualify real Buildlimits admission and matched custody separately.
- [ ] M5. Review discrepancies, record results and complete release gates.

## Inputs, constraints and dependencies

Roadmap 4.2.2 requires 4.2.1, hence 4.1.2 and 3.2.3. Trace R1 and R2 to M1–M2,
R6 to M3–M4, and the open 3.2.1 requirement to M2 and M5. Carry forward the
directed critical-mode, recovery, partial failure and invalidated parent cases
from 4.2.1. Preserve ADR 001 A1–A3, ADR 002 and its supervised custody
addendum, ADRs 003–005, design §§9.1, 11.5–11.9 and 12, and the accepted CLI,
lease, telemetry and packaging boundaries. See docs/contents.md,
docs/developers-guide.md, docs/users-guide.md and docs/scripting-standards.md.
This task has no separate terms of reference. It changes no product defaults,
cleaner dependencies, persistent lease protocol or eviction policy.

Use git donkey for branch marathon-4-2-2 from the exact integrated 4.2.1 head.
Write docs/execplans/marathon-4-2-2.md, obtain independent safety, verification
and host review and commit the planning checkpoint first. Target the immediate
predecessor until merged. The phase 3 survey used marathon-3-2-1 at
a04964311bcde11eb7338942360f41fde8f0bd5b while its stack was being revised.
Reconcile all names and gates again. Confirm the launcher fix in #103 or its
equivalent. The strict custody slice additionally requires an integrated #114
and #125 or equivalent and a matched Buildlimits #168. Confirm both runtime
trees, actual reviews and exact consumer contract before running. Do not
duplicate open work or repin a deployed consumer.

At survey time these were open. Verify every head and base again.

| PR                | SHA                                      | Base                            |
| ----------------- | ---------------------------------------- | ------------------------------- |
| rust-cleanup #103 | add5c19d501f902a39c472069bdd6525b6c164be | main                            |
| rust-cleanup #114 | 5591bd3aec3970001877e83fd81cdf458f140aae | main                            |
| rust-cleanup #125 | 75a2165fc0a916d7ee47e3e3ab4ba3c4744be956 | issue-70-resource-lease-handoff |
| Buildlimits #168  | 41cce933ff2d6cf107541a4a6d93c86009a7f78a | main                            |

Read the matched checkout's docs/rfcs/rfc-0004-resource-lease-handoff.md,
[the rust-cleanup scope](https://github.com/leynos/rust-cleanup/issues/70#issuecomment-8107523732)
and
[the consumer scope](https://github.com/leynos/buildlimits/issues/138#issuecomment-8112683086).
Strict v1 covers a trusted directly invoked adapter and contained uncached
writers, with upgraded cleaners. Legacy leases remain the default. Shared
cached writers, independently detached writers and a complete mixed-version
guarantee are outside v1. Never send a strict offer through Cargo, a shell, an
unknown adapter or a shared cache. Use the agreed handoff unchanged.

## Safety argument and oracle

A reclaim unit is the outermost target or Cargo-marked ancestor returned by
lease_identity.reclaim_unit. Prove the writer, cleaner and independent observer
agree on its path and live device and inode. One planned whole operation vetoes
every partial candidate in that unit on that filesystem, even after
invalidation. Freeze the expected eligible positions independently from named
generated members. Every removed path must belong to one expected operation.
Every protected member must remain the same object. Verify names, device,
inode, type, size, timestamps, link counts and selected contents. Read contents
only after measuring access times, or through verified no-atime handles.
Distinguish legitimate writes by the writer with a barrier and an acknowledged
before/after sequence. Give each negative case an equal-age eligible control in
another unit.

A cooperating writer acquires a shared tree lease before it can write. A
cleaner must acquire a non-blocking exclusive outer lease and each group's
non-blocking inner profile locks on unchanged names, then inspect processes and
revalidate before mutation. Overlap of a successful exclusive lease and a
participating shared lease on the same inode contradicts flock exclusion. After
strict custody loss the upgraded registry must reject a fenced inode even if a
kernel probe succeeds. A free probe alone authorizes nothing. A queued launcher
awaiting the cleaner has not begun to write. Distinguish it from a builder
already holding the shared lease while queued in admission. An uncooperative
full clean can invalidate names. Retain A3's ordinary rebuild guarantee and its
documented limits. These observations establish specific schedules only. No
extra Verus model or production observer is needed.

## Admission and private budgets

Use a renewable evidence lease for logs. Keep build output only under this
worktree's own build directory. On a clean committed source, verify the 3.2.3
wheel SHA256, isolated Python 3.14 import, installed scripts, dependency
versions and absolute toolchain paths. Create a fresh mode-0700 marked case per
row with private HOME, XDG state, runtime, config, registry and temporary
paths. Scan explicit owned project paths only. Where one invocation needs
multiple targets, put sibling crates below one empty owned root and validate
every explicitly registered target. Never weaken the 3.2.3 single-target
admission or its zero-whole-removal assertion. Extract common path and launch
checks separately from the one-target observation if needed. All participants
in one row use the same private registry and invocation lock. Separate rows
must have different ones. Recheck owner, marker, directory identities,
canonical ancestry, device, mount IDs and unexpected mounts before creation,
mutation and removal. Refuse symlink, replacement, aliases to another fixture,
unapproved Cargo config or a redirect outside the case. Never scan the
operator's home or real agent trees.

Proposed experiment budgets follow. These constrain this harness only. Use
stricter host limits when present. Start with one small pilot, stop adding work
if any budget is at risk, and record all curtailed rows.

- One serial host lane, no xdist. At most one active compilation slot, two
  Cargo clients including one queued, a private one-token test pool and one
  build job per client. Allow a second cleaner only for contention. Exercise
  larger populations through deterministic adapters and generated files. Use
  one disposable scope set at a time. No production pool or service changes. A
  private pool cannot replace required host admission.
- Before and between rows and during long rows measure usage, writable free
  blocks, inodes, available memory, admission and elapsed time. Keep at least
  12 GiB writable and usage below 99 percent throughout. Reserve projected
  fixture allocation in addition to the floor. Bound one row to 2 GiB
  allocated, 150,000 entries, 1 GiB aggregate measured resident memory and 15
  minutes. Keep at least 200,000 free inodes where measurable. Sample via a
  separate observer, e.g. cgroup counters and filesystem statistics, without
  traversing a measured target. Pre-count generated entries and limit per-child
  output and total retained logs to 16 MiB per row. Bound barriers to 30
  seconds, commands to 120 seconds except the separately bounded workload run.
  Record why a limit precluded a witness. Do not use BASELINE_LARGE,
  deliberately fill a disk or manufacture host pressure.
- Capture host policy, compiler wrapper and supervisor identity, approved
  admission route, systemd user manager, cgroup v2 support and host load. A
  missing tool on PATH cannot establish an unmanaged host. Do not use the 3.2.3
  unmanaged adapter on a managed host. Its filtered environment and Crate.start
  may bypass wrappers. Verify the sanctioned launcher's propagation with CmdMox
  and an actual admitted compiler before concurrent runs. Missing admission
  blocks real builds on that host. Continue the independent host-free,
  filesystem and receipt work.
- Use RUSTUP_AUTO_INSTALL=0, installed pinned toolchains only, offline local
  crates, no network dependencies or downloads. Record compiler release,
  commit, triple, Cargo verbose identity, binary digests, flags and layout.
  Reprove mount classification and ordinary-read movement at the case. Use
  supported strictatime and relatime on available ext4, XFS and btrfs, disabled
  and unknown controls, bind mounts and subvolumes as in
  tests/test_mount_witness.py. Use only the existing dedicated image lane where
  authorized. Never loosen case mount admission to run a mounted fixture.
  Record refused or unavailable native rows as blocked.

## M1. Host-free observers and negative controls

Reuse tests/workload_baseline.py, tests/preview_baseline.py,
tests/baseline_admission.py, tests/sweep_events.py, tests/listing_probe.py,
tests/baseline_record.py and the 3.2.3 verified case and receipt helpers. Add
only test-local observation of existing ports in isolated child processes.
Document test-only reuse in the developers' guide and repository layout. Never
add paths to structured or StatsD telemetry.

Tally.hook reports the first audit removal event before the operation can fail.
Preserve that historical series but independently time first confirmed member
unlink, completed group and completed whole removal. An event before a failed
unlink must not satisfy the positive witness. Also record time to measured
recovery, or null if never reached. Tally.watch_deletion_pass flips at the
first Reclaimer.reclaim. Count discovery, fallback admission, ordinary
inventory, whole rechecks, lease inspection, profile revalidation, process
snapshots and actual directory listings separately. Track calls by target
identity and phase. Check that every valid target has at most one ordinary
inventory and each invocation has one discovery pass. Reject unplaced audit
events. Compare a no-activity reader with actual planning on equivalent fresh
trees using the listing probe. Seed one extra inventory call and show the test
detects it, including a duplicate confined to one target.

Use pytest, pytest-bdd and Hypothesis to generate deterministic writer
histories and adverse orderings with injected process, clock and usage ports.
Reuse 4.2.1 fixtures. Require explicit event order, exact protected sets, full
outcome partitions, persistence and physical controls. Include a second
filesystem, a newly busy builder after planning, critical mode refusing a
writer, equality at the exit watermark, a partial unlink and failed usage read,
no further mutation on that filesystem, independent recovery and status 3.
Shrink to named regressions. Seed stale process reuse, missing lease checks, a
no-op positive control, missing terminal records, lost release and fabricated
recovery. Each planted defect must fail its own assertion. A timeout is
inconclusive.

## M2. Comparable workload and slow-group investigation

Use fresh children, the same audit hook, private config, fixed seeds and three
interleaved repetitions per comparable shape. Compare the exact candidate with
artefacts disabled, preview and enabled. Do not compare different modes as
equivalent. Use a controlled usage adapter at source level for repeatable
pressure histories and record actual host usage separately for installed
trials. Preserve unresolved status 3.

The historical records in docs/design/cleanup-baseline.json are observations on
kernel 6.6, XFS, 32 CPUs and 64 GiB. Reproduce the default 100 targets with 250
generated files each. The last phase 1 reference
50ec96478144ce7f010ee9116edf1e65ca89e8b2 recorded 1,001 planning listings, 101
process scans, 0.860, 11.408 and 1.149 seconds to first removal event, 32,768,
32,768 and 32,256 KiB peak RSS. Verify those values against the record before
reporting. These whole targets lack the required partial profile shape. They
cannot measure successful group throughput.

Also reuse the preview at f17bb0448edc63e5d7c59785ce033cb5e5f25b86, 300 targets
with 40 groups each across 25 trees. Preserve its four orders and counts of
14,426 planning listings, 12,000 planned or 11,000 preserved in vetoed cases.
Its historical CLI omitted --artefacts when preview was requested. Make opt-in
explicit before 5.1.1 and verify the intended case actually ran. The legacy
scripts append to tracked records. Use a separate scratch report until
measurements are reviewed, then publish a bounded versioned receipt under
docs/design. Never overwrite historical records.

Use [issue #80](https://github.com/leynos/rust-cleanup/issues/80) for shape.
326 of 423 folders were exclusively per-unit. Of 231,780 units in 320 profiles,
212,598 had fingerprint and out, 19,079 also had run, 103 were out-only. 248
profiles had the conditional lock and 72 lacked it. Use a small deterministic
proportional model with explicit minimum counts for rare cases, record the
chosen counts and include legacy and mixed profiles. Do not infer unit kind
solely from a run directory. Keep real run-script fingerprints, unsupported,
orphan and unknown entries. Generate isolated, shared and interleaved units,
active and queued neighbours, a cold whole tree and an independent retained
mixed-age target. Test 511, 512 and 513 positions, plus the independent run cap
at source level. Confirm busy and invalidated positions consume slots without
refill.

Measure successful outer lease acquisition through release, inner holds, time
in fresh inspection, target executable checks, revalidation and removal,
per-group attempts and completed groups per invocation and second, reason
histograms, total CPU and wall time, peak RSS, cold target completion, first
safe removal, build waiting and throughput versus an equivalent no-cleaner run.
Report each run, range and median. For each hold report max(0, elapsed minus 5
seconds), longest attempt, completed prefix and untouched suffix. Sampling and
instrumentation costs are separate. A confirmed unlink is no measure of
physical space freed. Report raw usage changes separately. Investigate extra
ordinary traversals before acceptance. If throughput falls short, profile fresh
process inspection first. The roadmap's 13 ms versus 0.5 ms is a prior
observation. Never cache a prior group's decision for a later one.

Replay two eligible groups, older first, with a six-second guarded check, three
successive identical invocations, and another independent unit that succeeds
each time on a fresh control. Model just below, at and above five seconds.
group_attempt checks the elapsed guarded inspection with strict greater-than.
group_batch checks the batch deadline with greater-than-or- equal before
dispatch. Measure time spent before the guard separately. Force a slow unlink
after a timely check too. The started removal must finish or report partial
failure. A younger group must never start past the limit. Repeat with a bounded
staircase of real manifest sizes and no injected delay, then controlled
contention. Report maximum actual check time, observation count, repeats,
skipped suffixes and whether the same leading group blocked every run. Preserve
the counterexample even if all native trials are fast.

## M3. Directed real Cargo and cleaner overlap

Trace the seven concurrency_cases in docs/design/combined-sweep-cases.json to
the exact 4.2.1 row and new witness below. Preserve unavailable real states as
unavailable. The two scripted guard controls remain synthetic.

| Case                        | Required observation                                    |
| --------------------------- | ------------------------------------------------------- |
| independent-target-progress | Active output remains and a separate eligible tree goes |
| shared-target-active        | Both old groups of the active target stay               |
| build-starts-after-planning | Acquired writer protection wins before mutation         |
| unknown-lock-protocol       | Unlisted lock preserves the profile                     |
| guard-state-unreadable      | An injected failed inspection preserves the group       |
| same-invocation-lock        | One sweep, one successful no-op                         |
| cancelled-batch             | Guard released and confirmed partial work reported      |

Reuse tests/test_cargo_witness_guard.py, tests/test_cargo_witness_running.py,
tests/test_cargo_witness_holding.py, tests/test_cargo_witness_clean.py and the
installed recovery matrix. Run one pilot on 1.100.1 and one on 1.99.1, then the
five certified rows, isolated and shared, with host, triple and custom profile
controls. Keep a full row ledger. Avoid a Cartesian expansion where a previous
installed case covers exactly the same claim and revision. Use acknowledgements
on pipes or unique sentinels, observed kernel locks, stable process identity
and bounded waits. Sleep alone proves no ordering.

1. Begin with an eligible whole tree and an eligible retained group in
   separate units. Start a real launcher before Cargo. Observe its shared lease
   before the writer or confirmed queue. In shared cases hold the first Cargo
   profile lock, observe the second client waiting on the same target with
   distinct process identities. In isolated cases use another target and
   observe real admission queuing independently. Verify both writer identities,
   their protected file sets and successful independent cleanup. Release
   barriers, verify ordinary build, check, test and a fresh no-change build,
   then reclaim the eligible control after drain.
2. Reverse ordering. Hold the actual cleaner after planning in a test-only
   instrumented child, start the writer and await confirmed protection. Resume,
   prove refusal, then repeat through unmodified installed commands wherever
   externally observable. Start the cleaner first under the exclusive lease
   too. A no-wait launcher must refuse before any writer marker, and a waiting
   launcher begins only after release. Probe a busy build lock separately from
   a whole-unit Cargo lock. Exercise required, conditional-created-late,
   replaced and unknown lock cases. Carry forward the uncooperative
   clean/rebuild witness as a separate guarantee.
3. Contend two cleaner commands using the same private runtime. While the
   first holds its invocation lock, require contention output and status 0 from
   the second, no scan or mutation by that process, then successful acquisition
   by a later command. Require a barrier confirming the first actually owns the
   lock during the second. Distinguish an instrumented timing witness from the
   installed command run.
4. Interrupt during queue, guarded inspection, after a confirmed unlink and
   while a writer is held. Test expected exit and partial accounting, release
   on every supported cancellation path and successful subsequent non-blocking
   acquisition after all surviving participants drain. Kill only case-owned,
   identity-verified processes in separate loss trials. Never infer an orphan
   exited because a launcher did. Check ordinary recovery after partial output
   and persistent refusal while a writer lives.

## M4. Buildlimits qualification and compatibility

First reproduce the historical matched pair without altering its pins. The
December 28 ibara receipt used Buildlimits #168 at the table revision with a
clean editable producer at #114. The companion's five cases passed in 11.66
seconds. The follow-up #125 matched sweep used its repair checkout at
f1aec750c10b91c4aced99cad93e9fcf3efa0bef plus a test diff with SHA256
e3a6e571103b2705569de05b0e07543006791e1c29cbce78e6c961aec3fdfab8. The committed
test diff from f1aec750 to the table head has the same digest. The two runtime
trees matched at 4a80ee5ff0c405af04a5b354385e88da43bb3a95. Two trials passed in
2.04 seconds. The writer was synthetic, the process and Cargo probes inactive
and the cleaner invoked in process. These are useful protocol controls only.

Use tests/test_lease_companion_systemd.py in the producer and
tests/test_lease_custody_systemd.py in the companion with verified
BUILDLIMITS_CONTRACT_ROOT, BUILD_LIMITS_HOST_ACCEPTANCE=1 and
BUILD_LIMITS_LEASE_LAUNCHER selecting the pinned clean editable producer for
the companion lane. The companion verifies exact revision, shebang and editable
metadata. A wheel cannot pass this check. Keep it intact. Require a separate,
reviewed wheel identity check for the integrated candidate and a matching
companion contract before claiming that pair. In particular the producer test's
_writer_command currently selects the checkout launcher. Explicitly require the
verified wheel launcher on its candidate path. Keep the earlier matched replay
available without substitution. Document consumer changes separately. Recheck
the #103 missing-stream and refused-launch paths with the real private
launcher. Legacy Cargo runs must pass through actual approved Buildlimits
wrappers. Check admission request, queue, grant, scope, compiler start and
drain correlated by the same request. Never substitute a fake adapter or token
return for an actual compiler admission.

Use the trusted strict adapter directly for the v1 trials in unique user scopes
and a private pool. Reproduce successful completion, supervisor death, launcher
or adapter loss, observer loss, cancellation, restart and dual owner loss.
Establish a pre-release refusal on incompatible protocol, missing
acknowledgement, malformed descriptors and unsupported nesting. Observe actual
open descriptors, independent exclusive flock probes, registry refusal, pending
link inode and cgroup.events identity and population. Prove an unrelated
detached cache job can drain without holding the strict lease or authorizing
release while a contained writer remains. Check the strict command bypasses
shared caches. Do not route an independent detached writer through v1.

For both whole and partial sweeps, with the fence present before planning and
arising after freeze, assert zero protected changes and actual removal of
matched controls. Verify the writer opens the same inode and retains the
expected contents. Audit planning's lease-custody-pending mapping,
artefact_preview._UNIT_STATES, group_batch._refusal and receipts. The surveyed
combined branch handled non-acquired unknown leases conservatively but did not
yet distinguish the separate producer branch's FENCED status. Do not silently
plan a fenced group or suppress a refusal reason. Preserve the wider unit veto
and existing telemetry contract. Seed a removed fence check and a no-op cleanup
to demonstrate both assertions fail.

On dual loss the kernel lock may be free. A surviving writer must still be
protected by the persistent fence. Verify its exit via pidfd, completion
marker, original scope emptiness and no surviving custodian. Only then perform
the fixture's checked manual recovery for its own matching pending links. Never
delete a lock, registry marker or unknown fence. Verify a new exclusive
acquisition and actual deletion by a later sweep. Exercise legacy default
launch with legacy and upgraded participants under their supported limits.
Never expose a v1 scope to a legacy cleaner. Test rollback by stopping new
strict launches, draining scopes and verifying no pending links before
restoring legacy behaviour inside the fixture.

## Validation, recovery and durable acceptance

Proposed files under tests are test_concurrent_cleanup.py for host-free
contracts, test_combined_workload.py for structural and cost evidence,
test_installed_concurrency.py and test_installed_admission.py for gated host
cases. Add a documented explicit selector and fail closed when required tools
or rows are missing. Keep unavailable native rows distinct from success. From
the clean candidate use the normal test environment and a private basetemp.
Illustrative commands after those files exist follow.

```sh
.venv/bin/python -m pytest -n 0 -q tests/test_concurrent_cleanup.py tests/test_combined_workload.py
export RUST_CLEANUP_CARGO_WITNESS=required RUSTUP_AUTO_INSTALL=0
export RUST_CLEANUP_CONCURRENCY=required
.venv/bin/python -m pytest -n 0 -s tests/test_installed_concurrency.py
.venv/bin/python -m pytest -n 0 -s tests/test_installed_admission.py
```

Require the 3.2.3 stage, revision, digest and host preflight first. The last
two commands are real host lanes. Start with a selected pilot, verify its
receipt and resource use and only then expand serially. Missing prerequisites
fail a required lane. Absent selectors skip ordinary developer runs. Do not
allow a local opt-in to leak into normal gates. Run make check-fmt, make
typecheck, make lint, make test, make audit, make markdownlint with spelling,
make nixie, relevant Act and mutation lanes, package and host-only checks
sequentially at milestones under admission. Unrun checks remain blocked. Follow
AGENTS.md for checkpoint and milestone pushes. Record exact checks, reviews and
integrated heads before restacking or merging.

In finally blocks release barriers, cancel and reap owned children, verify unit
and scope drain, lock availability, remaining links, and tree identity. Require
no owned unit left and successful verified teardown. Retain failed fixtures
that cannot be safely drained. Record exact ownership, expiry and recovery
instructions in the leased ledger. Never touch unrelated units or prior test
trees. Recreate a fresh fixture after any failed trial. Record failures,
retries and the reason for each rather than selecting fast runs.

Publish a bounded receipt in docs/design with the source and runtime tree,
wheel and tool hashes, consumer pins, OS, CPU and memory context, mount
identity and class, seed, matrix dimensions, commands, statuses, assertions,
accounting, contention, resources and teardown. Include skips and unsupported
rows, raw denominators and units. Keep host paths, process dumps, secrets and
unbounded logs out. Update design §§11.7–11.9, verification inventory,
developer and user limits, roadmap and release guidance only to the observed
boundary. A measured throughput shortfall alone does not change the default
gate in §11.6. A safety failure, unexplained planning traversal or missing
mandatory concurrency witness leaves 4.2.2 open.

## Surprises and decision log

The repeated slow leading check in 3.2.1 is a policy conflict. With the same
order, one batch per unit and a check longer than five seconds every time,
every invocation must preserve the prefix and suffix. Measuring no such group
on one host cannot prove progress. Keep the existing rule. Recommend an owner
decision on a bounded one-invocation preservation hint keyed to unchanged
manifest identity if field evidence warrants amendment. Such a hint needs
expiry, preview parity and persistent state rules. Rotation changes
oldest-first order. A longer limit blocks writers longer and cannot ensure
progress. Neither change is authorized here. Track this decision separately
from measured cost. Continue independent acceptance.

The strict v1 pair tests demonstrate refusal through durable custody after
physical lock loss. A stronger guarantee for arbitrary detached writers
requires separate agreement. Keep strict mode off for unsupported producers and
consumers. Publication and deployment remain owner-controlled.

## Evidence at planning time

On 28 December, GitHub reported all four PRs above open, and both producer and
consumer issues open. Rechecking the candidate at 75a2165f showed its test diff
digest exactly matches the earlier follow-up receipt. Retain that historical
observation separately from new qualification. A verified producer runtime tree
alone cannot prove a later combined binary respects fences. No repair of any
pending links from historical trials is authorized.

## Outcomes and retrospective

Pending implementation, host evidence, review and exact-head integration.

## Integration checkpoint and review dispositions

The isolated branch starts at #137 `e7ff40db`, runtime
`c3e80c3deea72f5a286e995a85b523b28b5657ba`. Host-free M1 can proceed on this
integrated source. The qualified UV header verifier is moving forward from #134
`698f2b45`; adopt that carry before installed observations. The 4.2.1 custody
join has three successful 158-case/29-control matrix receipts. Its source
systemd pilot passed two cases on Rohga using the exact original scope
descriptor; this is neither installed-wheel nor native Cargo evidence. M2–M5
acceptance remains dependent on the completed preceding qualification.

Prior independent design and observer reviews are retained in leased scratch
under `422-prototype/next-review.md` and `M2-review.md`. Their required wider
fence axis, sole-veto controls, live-name lock corroboration and preservation
of the original scope identity were implemented in #136 and #137. The review
allows a serial host-free observer pilot, and holds the live pilot pending its
external controller, independent witnesses and exact candidate admission. Carry
the prototype's negative controls and measurement corrections; none of its
simulated grant, resource, token or retirement observations qualifies a real
host. Retain this distinction in source tests and receipts.

The main producer PR #114 advanced to `e66fd391` after the original survey. It
is outside the selected runtime. Keep its original history and reconcile its
arm-receipt, descriptor and diagnostic changes separately through #125. Do not
claim current-producer qualification from an older matched pair. The consumer
suite still pins historical producer `5591bd3a`; never rewrite that assertion
to obtain a pass.

The user requested avoiding the unsupported Daybreak warning. Further connector
calls and agent launches are suspended for this execution. Existing review
evidence remains usable within its stated scope. Record additional review
requirements as open rather than claiming a fresh independent review. Use local
execution and authorized Git/SSH operations for implementation.

The local host has less than the 12 GiB native admission floor. Do not run
Cargo here until capacity admission is restored. Rohga's global four-slot pool
was healthy and fully held at the last observation. A private one-token systemd
harness does not provide permission to exceed that compiler budget. M4 must
obtain actual host admission and keep it through independently verified
retirement; a synthetic grant cannot supply that authority.

### M1a. Qualify the existing planning observer

Make this the first independently reviewable M1 milestone. Extend the existing
child-only listing probe rather than introduce another traversal or benchmark
framework. Observe both production inventory import sites, preserving the
original return values and collector calls. Attribute calls to full target
names, exercise both layout fixtures, and retain the original audit-listing
series and its constant-reader comparator. Seed one extra ordinary inventory of
only one target. Its call counter must fail the one-per-target assertion, and
the independent audit series must show precisely that target's additional
directory listings. Run the existing generated planning-selection property
alongside this control. Mutation confirmation, process freshness, grant and
retirement evidence remain later M1 milestones; M1a cannot complete 4.2.2.

The first focused run refused the new fixture before the planning boundary: its
private state directory did not exist. Create each test-owned state root before
execution; do not weaken the boundary assertion. The repeat passed all four
cases in 4.05 seconds, including both duplicate-walk controls and the existing
generated planning property. The bounded M1a ExecPlan records the later counter
repair at `8d773db6`, its eight passing local gates and hosted CI/Act checks on
28 December 2026. M1a is complete for that source arrangement. The wider M1–M5
programme remains open; skipped native lanes are not qualified.
