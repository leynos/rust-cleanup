# Keep independent limits and saved modes through mixed recovery (4.1.2)

Reviewed 28 December 2026 on `marathon-4-1-2`. The immediate predecessor is
`marathon-4-1-1`, at the functional checkpoint and merge base
`56fe9b9ee5b2601df9ed4bf53884aad24d845ccb`. Its runtime tree is
`af82765a973da078a80a4c3e3f78658bd72d912e`. This contains the 2.2.1 settings in
PR #108 at `e63da3bd8155c201eb0fbe902a88870f21947657`. The 4.1.1 checkpoint
passed 3241 tests with 772 skips and detected all eight seeded recovery
defects. Reconcile its reporting base and test refactors before integrated
acceptance. The owner authorized this work. Change production only for a
demonstrated regression.

## Review findings

Use independent usage streams that raise `OSError` for initial loss. Inspect
the saved key, since a real run can save the document while leaving one key
absent. Verify an unrelated saved key survives. File enablement alone controls
preview during qualification. Exercise explicit removal separately. Never use
the shared dependency directory to simulate an owned output directory. Retain a
positive per-unit witness with the same layout. Exercise mode history from a
known prefix and test zero exit with pressure already latched. These controls
keep the expected result independent of the production mode selector.

## Purpose and prerequisites

Roadmap 4.1.2 discharges R3 and R7. An operator can change the time to live
(TTL) for whole targets without changing the age used for groups. Every
filesystem applies the shared recovery rule using its own measurements and
saved mode. A new invocation must read exactly the state the preceding
invocation was entitled to write. Preserve the separate target and group
reports, opt-in mutation, preview and rollback contracts.

Read docs/roadmap.md §4.1, docs/design-doc.md §§5, 7, 9.1 and 11.3–11.9, ADR
001 A1–A6, ADRs 002–005, docs/users-guide.md pressure, status and persistence
sections, and docs/design/combined-sweep-cases.json schema 2. Review the actual
4.1.1 plan, tests and fault receipts. The initial survey used marathon-3-2-2 at
02cf233f5c58799921169d24a8736ca786420be3 with in-progress reporting changes and
the reviewed 4.1.1 fault notes. Scratch is supplementary context only. No
installed or production behaviour was measured for this draft.

This task has no dependency on 3.2.3. A pressure test with injected usage
cannot certify installed Cargo recovery. The 4.2.1 join requires both 3.2.3 and
this task. Keep the ordinary command opt-in until 5.1.1. No new age, eviction,
pressure, retry, admission or release policy, native mount claims, schema
revisions, second cleaner, second inventory or service changes.

## Context and reuse

- rust_cleanup/config_loading.py load_config and artefact_config.py already
  resolve the file and CLI. cli_arguments.py and cli.py specify how opt-in
  reaches CleanupRun.prune_groups. In the surveyed checkout a duration alone
  cannot opt a real run in. Check both switches and the file on the integrated
  head. Reuse the loader and the command boundary in the existing 3.2.1
  combined command tests. Their Site.command helper assumes status zero.
  Observe the real return code for failures.
- planning.py Planner.open_plan fixes usage, selected mode and cutoff once.
  plans.py unmeasurable_plan and is_recovered distinguish an absent baseline
  from a failed reread. artefact_preview.py PreviewPlanner.freeze settles the
  shared budget before execution. A retained target must have real activity
  evidence. Supplying an activity_getter suppresses the group inventory.
- Reuse 4.1.1's scripted stream, real private LeaseRegistry, fixed time,
  explicit roots, XDG isolation, mixed fixture and trace checks. At survey time
  the candidate helper was History in test_group_pressure_faults.py. Confirm
  its final name. Use the injected identity port with distinct canonical mount
  points and the real st_dev, as conftest.synthetic_identity requires. The
  generic granted lease lacks unit identity. A false positive without any
  actual group removal fails acceptance.
- Reclaimer.record_outcome and persist_mode operate after both strategies.
  The sweep saves StateStore after all plans. tests/test_state.py exercises
  document validation, private replacement and missing state.
  tests/test_unresolved_pressure_state.py checks whole-only status 3.
  tests/test_sweep_histories.py, pressure_strategies.py and history_rules.py
  supply independent history checks. Keep those oracles independent and retain
  their existing domains. No duplicate scheduler.
- tests/test_combined_contracts.py CASES contains nine limit cases and nine
  age cases. tests/test_artefact_config.py already checks parsing over
  arbitrary TTLs. Use those records as inputs, then check actual outcomes under
  the combined sweep. Avoid reproducing the parser or counting successful
  parsing as successful selection.

## Proof obligations and limits

Fix invocation time T, accepted policy D in positive days and mode m per
filesystem. Whole activity a qualifies strictly when T minus a exceeds the mode
cutoff. A known group evidence maximum g qualifies inclusively when T minus g
is at least 86,400 times D. Include every fingerprint child's atime and mtime
and every owned directory mtime. Future times, unavailable evidence and
protection cannot grant eligibility. Equality differs between the two
comparisons by design.

A TTL substitution leaves the eligible groups of an otherwise identical
retained unit unchanged, provided its whole selection, all vetoes and run
budget inputs stay equivalent. This proviso matters. Shortening a whole TTL can
make a target or its unit unavailable for groups, and changing the eligible
population can displace another candidate under the global cap. Do not assert
equality of all plans across that change. Independently show the suppression
and its reverse on fresh fixtures. A different artefact age cannot change the
initial whole sequence under the shared inventory.

Fix already frozen positions and a usage stream for each identity. The
projection on B is invariant under a change confined to A's rereads or outcomes
if B has the same frozen positions and measurements. Induct over B's dispatched
operations using the 4.1.1 stop invariant. Keep the run-wide planning cap out
of this assertion by comparing small equal selections. Do not infer physical
independence of free space on aliased mounts. The shared invocation status can
change while B's state stays unchanged.

For a completed actual plan with valid readings, the next saved value is its
selected mode even if the final reading recovered or work exhausted. Initial
failure or a failed required reread leaves that key unchanged, including
absence. Dry runs never write the document. Initial unknown usage cannot
establish a missed recovery. A lost reread after measured pressure does. A
fatal save error may occur after mutations and has separate precedence. The
model assumes completed invocations, atomic replacement at the existing port
and no external edits to the private state.

## M1. Exercise TTL independence across actual selections

First replay all limit and age cases at the loader and CLI. Isolate selection
from wall-clock rounding by choosing one exactly representable integer second T
and applying ns timestamps to a disposable test tree. Pass that clock through
the existing run port. A wall-clock timestamp from a test module imported
earlier may straddle the boundary. For each mode include fresh fixtures for the
defaults 2h, 10m and 2m and custom 4h, 20m and 4m. Use the actual CLI options
--normal-stale-after, --pressure-stale-after and --critical-stale-after and the
corresponding TOML tables. Include a valid inverted duration ordering permitted
by the loader. No new ordering rule.

Use two independent targets and no unit overlap. One whole sentinel has a
newest ordinary output exactly at the whole cutoff, then one second older and
one second newer on separate fixtures. Confirm planned and actual whole paths.
The other target has current build.o activity within the shortest tested limit,
real locks and three distinct eligible-layout groups at D days minus one
second, D days, and D days plus one second. Never use a fresh lock write or a
planted marker as the sole reason for an intended whole cutoff. Observe the
inventory's actual activity and independently inspect timestamps. Recreate the
fixture after each destructive run.

Exercise 1d, the implicit 2d, file 3d, and CLI 7d overriding 3d. In at least
one paired comparison leave physical evidence fixed across age settings, for
example groups 1, 2, 3 and 7 days old. Moving timestamps along with D alone
cannot catch an ignored override. Also hold the day limit fixed while changing
only a mode TTL. Add independent atime-only, mtime-only and owned
directory-only renewal, empty-fingerprint and future-time controls. Check both
preview and actual path sets, group counters, target unpacking and remaining
members. Keep pressure readings above or equal to the exit until all expected
attempts have run. An early recovery hiding a wrong selection is a defective
test. Use the last attempt to recover or require status 3.

Add a third paired case whose activity falls between the two whole cutoffs. In
one run the unit is selected whole, in the other retained with stale groups. An
invalidated selected whole operation never restores descendants. Use the 4.1.1
shared-unit control and 3.2.1 invalidation fixture.

Reject 0d, 48h, bare numbers, booleans, conflicting switches, invalid shadowed
artefact tables and arithmetic overflow with status 2 and no selection or state
write. Assert a real explicit opt-in, file disable, --no-artefacts,
duration-only behaviour and dry preview separately. Keep a positive whole
deletion control when groups are disabled.

Seed defects on disposable copies. Inherit the mode TTL for groups, hardcode
2d, swap the two comparisons, ignore a CLI age override and let a duration
enable cleanup. Require an observation of a wrong plan, physical effect or exit
status for each. Preserve the failing assertions and restore the candidate
before gates. No artificial production change is required if the predecessor
already satisfies this verification task.

## M2. Qualify saved modes, missing usage and isolation

Use tests/test_mixed_pressure_state.py or a focused sibling to extend the 4.1.1
two-identity witness. Run real repeated sweeps with the same private state path
and a newly loaded store each time. Pin the JSON object exactly to version 1
with a filesystems map keyed by the canonical mount point, one NUL and decimal
device number. Compare parsed keys to independently constructed strings and
assert private 0600 mode. Retain an unrelated pre-existing key and distinguish
an absent key from an explicit normal entry. A real save can replace the whole
document while one key is unchanged. Compare that key semantically. For preview
assert document bytes, inode and mtime unchanged, or continued absence.

Exercise at least these histories. Give a new disposable candidate to the same
filesystem before every destructive step so that mode differences have an
observable consequence.

- Start absent at 97, read 94 after a whole deletion and 89 after a group.
  Begin the next invocation at 92. Persist critical after the first run and
  select critical again at 92. A second run deriving its mode without state
  would select pressure. Use a four-minute whole target to distinguish the two
  default cutoffs.
- Start in pressure at 77, recover at 74, then read 76. Pressure stays
  selected until a subsequent initial reading below 75. Contrast an absent key
  at 76. Cover critical to pressure at 89, critical at 90 and both initial
  entry equalities 80 and 95.
- Test custom thresholds and accepted non-nested exits, for example pressure
  entry 80 exit 75 and critical entry 95 exit 70. A previous critical mode at
  72 stays critical. Verify zero exit never recovers at zero. No invalid
  arithmetic below zero. Change thresholds between invocations and interpret
  only the saved mode through the new thresholds.
- Seed A normal, then enter pressure and lose its reread after a whole,
  successful group or partial failure. A keeps normal and has no later lease. B
  still removes an old group and persists critical even on status
  3. Repeat with A initially unreadable, A measured but exhausted at exact
  exit, and A recovered before the first group. Validate the distinct reasons,
  diagnostic exit flags, warning count, state and terminal event cardinality. A
  single initially unreadable plan alone returns 0 under the existing semantics
  and contributes unexamined targets without dispatch.
- Invert A and B's canonical sort order and swap roles. Hold B's planned
  identities and readings fixed. Compare B's ordered attempts, confirmed
  members, stop reasons, saved value and counters. Verify an active or
  uncertain critical writer keeps its unit. Rollback must still permit whole
  work. Mirror the state-failure control from test_state.py before replacement,
  require status 1 and inspect already removed members. A post-replacement sync
  error need not imply unchanged bytes.

Use Hypothesis for short bounded histories with two logical identities, zero to
four invocations and readings near each configured threshold. Include dry,
initial loss, reread loss, recovery and exhaustion. Use the existing
pressure_strategies.latched_mode over committed initial observations only while
configuration is constant. Never feed it final readings or discarded failed
invocations. Use explicit transition examples when thresholds change. Generate
TTL substitutions and compare normalized projections on fresh twins. Record
bounds and counterexamples in the verification inventory. Keep test filesystem
costs bounded and shrink on fresh independent trees. One fault at a time must
catch keying by device alone, persisting a downgraded mode, overwriting after a
failed read, ignoring prior state, writing during preview, or stopping B when A
recovers.

## Commands, scope and recovery

Start with the actual integrated names. Suggested new suites are
tests/test_mixed_ttl.py and tests/test_mixed_pressure_state.py. Use pytest-bdd
steps in the existing combined recovery feature for the CLI transitions. Use
real locks on supported disposable storage with synthetic usage. Never fill a
host or use a live build tree. No Cargo command is required for these policy
tests. Run lanes sequentially with leased logs and the repository's approved
test basetemp. No xdist for a directed interleaving.

```sh
git status --short --branch
git rev-parse HEAD HEAD:rust_cleanup
make build
.venv/bin/pytest -q tests/test_combined_contracts.py tests/test_artefact_config.py
.venv/bin/pytest -q tests/test_group_pressure_faults.py tests/test_combined_recovery.py
.venv/bin/pytest -q tests/test_mixed_ttl.py tests/test_mixed_pressure_state.py
.venv/bin/pytest -q tests/test_sweep_histories.py tests/test_state.py tests/test_unresolved_pressure_state.py
make fmt
git diff --check
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=2
make audit
make markdownlint
make nixie
make verify-contracts
```

Use the existing qualified retention and transition predicates. A search
timeout, skipped case or unavailable gate supplies no proof. Run changed file
CodeScene review and applicable Act, package, mutation or native lanes under
admission. Record exact command, status, resources and receipt for each
milestone. Keep every module within 400 lines. Add no new production port
solely to expose test internals. If common test helpers must move, document
their reuse and make an atomic refactor with unchanged behaviour. Update the
verification inventory and developer guide. Change user guidance only for a
demonstrated behaviour change. Document any real fix in the design and release
notes. Keep generated tables and snapshots reviewable.

Restore one known checkpoint at a time after interrupted work. Never replay a
destructive command to infer lost evidence. Preserve failed fixtures under
their own leases and remove only owned, checked successes. Product rollback
remains --no-artefacts or enabled = false. It restores no files.

## Progress and decision log

- [x] Surveyed the predecessor interfaces and reviewed the 4.1.1 proposal.
- [x] Review the planning checkpoint against the functional base.
- [x] Reconcile #132 at `c3f3e2098b132bbde308619e58599fc467bfa2a0`.
- [x] M1. Record execution, CLI, TTL and defect-control evidence.
- [x] M2. Record mode, state, isolation, generated and gate evidence.
- [x] Record PR base, assessed head, review and next eligible 4.2.1 join.

The main risk is confusing changes in selection with changes in day policy. The
independent retained witness and explicit crossing case separate these. A
second risk is assuming that logical identities prove separate storage. The
tests claim policy isolation only.

## Outcomes and retrospective

The focused suite ran at planning checkpoint
`53f0ef0f4a93fb6fc957a70bd83b7877e0c5ebc3` with the four mixed suites, feature,
inventory and configuration docstring changes present. All 67 mixed tests and
the shipped inventory check passed in 23.25 seconds. The single-worker process
took 24.35 seconds with 76164 KiB peak resident memory. All twelve injected
defects failed the intended checks. Six changed selection or consent. The
others conflated keys, persisted final usage or lost readings, ignored the
prior mode, saved during preview or stopped another filesystem. Each ran in a
fresh interpreter on disposable fixtures.

The 18 day and age rows include independent activity and an owned per-unit
output directory. Two logical identities shared a real device. The measurements
were scripted. Neither a separate physical mount nor a Cargo rebuild is
claimed. The following checkpoints supersede the initial gate status.

### Integrated check and review of PR #133

The first implementation at `74ba10cbc888e786e94d95a1902c50fd2f4903f3` passed
the eight ordinary targets listed above from `make fmt` through `make nixie`.
Two workers passed 3,319 tests and nine snapshots in 155.25 seconds. The 772
skips included separate host lanes. The audit found no known vulnerabilities in
audited packages and skipped the local project. The committed CodeScene delta
against the predecessor reported no issues.

The [assessment of PR #133][assessment] reviewed
`6771959c0bc35c8204c552c623cb04e70b936d8f` on #132 at
`846b2f8a18201b17c6e2459b840246800649bb88`. Both hosted checks,
`act-validation` and `lint-test`, succeeded at that head. The runtime tree
remained `b335ba3eb5465cf294fda424025bd3b53df2c7cb`. The review identified
three missing witnesses and the stale hand-off. The witnesses now exercise the
following cases.

- In every mode, changing only the day limit from 1d to 7d changes the
  retained group population. Both twins require the same two whole paths in age
  order against each private root. Their names sort in the opposite order. Both
  whole lease requests and deletions precede the retained unit.
- Each of six source outcomes in both mount orders uses one identical
  sibling expectation. At 97 the first group completes. At 90 the second still
  runs. At 89 the third stays intact. Compare ordered hashes and eight relative
  member paths, physical effects, the recovery reason, saved mode, one outer
  lease and the critical deletion stage's five counters. The source never
  selects critical, so the mode identifies the sibling event.
- Start with only the unrelated key, select pressure at 82, complete a group
  and lose the reread. Require status 3 and the same exact key set and file
  permissions after saving. This case runs independently of generated draws.

Run the four mixed suites and shipped-contract checks serially on fresh private
trees. The review controls change one in-memory binding per pytest process.
Reverse the frozen whole candidates only at 7d, reverse confirmed members on
the sibling, inflate its member count by one, or write a missing mode after a
failed reread. Each fails its corresponding assertion. The old fixed-age and
sibling assertions admitted the first three defects.

The review repair keeps the existing generated domains. The TTL property uses
twelve examples and two explicit boundaries. The history property uses twelve
examples of up to four invocations, plus one directed four-turn example. Each
volume contributes at most one whole candidate and one group per turn. Neither
property uses real disk pressure.

With `UV_PYTHON=3.14`, `make verify-contracts` exited 0 in 132.17 seconds with
89,648 KiB peak resident memory. CrossHair 0.0.118 on CPython 3.14.10 with Z3
5.5.0.0 confirmed 33 required conditions, refuted the seeded error at 80 and
reported the impossible precondition as unmet. The limits were 60 CPU seconds
per condition, 30 per path and 600 wall seconds per module within 1,500 seconds
overall. These checks concern the bounded predicates.

The reviewed test blobs are `ede109e329126982f4ce947676a130c54b4534d4` for TTLs
and `97c9dafc090789fc1b34a15c3ef645070310a1ac` for state. The following command
passed 92 cases, exit 0, in 23.39 seconds overall with 74,940 KiB peak resident
memory. Use a fresh private base for each run.

```sh
.venv/bin/python -m pytest -n0 --basetemp "$base" -q --tb=short \
  tests/test_mixed_{ttl,pressure_state,histories,policy}.py \
  tests/test_verify_contracts_shipped.py
```

The repair repeated the ordinary commands with `UV_PYTHON=3.14` and two pytest
workers. Formatting, type checking, linting, testing and auditing exited 0. The
test gate passed 3,323 cases and nine snapshots, with 772 skips. Its elapsed
time was 127.70 seconds and peak resident memory was 150,892 KiB as measured by
GNU time. The private test base was removed after both workers stopped. The
same audit exclusion applied. `cs delta --staged` found no issues. After
recording these results, `make fmt`, `make check-fmt`, `make markdownlint`
(including spelling) and `make nixie` all exited 0.

The next integration point is 4.2.1 with 3.2.3. Check the new PR head and its
hosted checks before merging. This verification does not qualify an installed
command, concurrent Cargo or deployment.

[assessment]: https://github.com/leynos/rust-cleanup/pull/133#issuecomment-8140182237
