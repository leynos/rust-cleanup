# Integrate supervised lease custody before concurrent qualification (4.2.1 and 4.2.2)

Integration plan, 28 December 2026. The owner authorized execution within the
accepted decisions. This document records a rehearsal and a plan. No merged
candidate, installed launcher or host acceptance is claimed here.

## Purpose and success

On a shared host a supervisor can die while its writer still runs. A pending
custody link must preserve the entire reclaim unit even if the kernel shows no
current holder. A user must see why cleanup refused it, while independent stale
output can still be reclaimed. Demonstrate that behaviour in both Cargo
layouts, at planning and at exclusive acquisition, under critical pressure.
Then identify the exact candidate to use for roadmap 4.2.2.

## Progress

- [x] 2026-12-28 05:44 UTC. Inspected the rehearsal, proposed matrix and
  concurrency plan. Identified a masked refusal and missing sole-veto rows.
- [x] Reviewed the proof and controls and verified the incoming refs on
  28 December. Expert challenge added the blocked marker, canonical unit,
  absent lock, readiness and pinned consumer controls below.
- [x] M1. Merge PR #103 and preserve launcher output and descriptor safety.
- [x] M2. Merge PR #125 including PR #114 and integrate refusal into both
      strategies.
- [x] M3. Requalify the expanded matrix, directed cases and CLI boundaries.
- [ ] M4. Bind installed and companion evidence and hand off to 4.2.2.

## Conformance basis

Read docs/contents.md, docs/roadmap.md, docs/execplans/marathon-4-2-1.md, the
incoming plans, design §§9.1, 11.5–11.9 and 12, ADR 001 A1–A3, ADR 002 with its
27 December custody addendum, ADRs 003–005, the user and developer guides,
repository layout and scripting standards. There is no separate terms of
reference. Reconcile the agreed neutral contract in
[rust-cleanup issue #70](https://github.com/leynos/rust-cleanup/issues/70#issuecomment-8107523732)
and
[Buildlimits issue #138](https://github.com/leynos/buildlimits/issues/138#issuecomment-8112683086)
with RFC 0004 and the actual companion source before certification.

Survey pins follow. Record superseding heads, reasons and review outcomes.

- 4.2.1 planning checkpoint `5197326880133ca38e6515b4fc345c463a339a95`
  was followed by PR #135 at `e7e891bdb83ca570366dc05270e76d6e6736e8a3`. The
  clean serial replay passed 142 cases and 29 controls with unchanged witness
  and membership digests. The published predecessor PR #134 now has two more
  documentation commits at `e9ad153d5961de3751440d6210c281526251c351`. The
  suite also predates the 4.1.2 test revision `92d3c441`. Reconcile both with
  the next guard carry. Repeat affected checks after the integrated source
  changes.
- PR #134 `302026a687a01f533eab615edf5995c68c97ac5d` shared runtime tree
  `b335ba3eb5465cf294fda424025bd3b53df2c7cb` with 4.1.2. The custody merge
  changes the runtime and invalidates transfer of wheel evidence.
- PR #103 `fix-lease-printing` at `add5c19d501f902a39c472069bdd6525b6c164be`
  and PR #114 `issue-70-resource-lease-handoff` at
  `5591bd3aec3970001877e83fd81cdf458f140aae` target main.
- PR #125 `marathon-114-repair` at `75a2165fc0a916d7ee47e3e3ab4ba3c4744be956`
  targets PR #114 and includes its history and two witness repairs.
- Buildlimits PR #168 reference `41cce933ff2d6cf107541a4a6d93c86009a7f78a`.
  Pin the actual tested consumer, adapter, interpreter and configuration.

## Constraints

Use branch marathon-4-2-1-custody in an isolated git donkey worktree, targeting
the immediate 4.2.1 suite PR #135. Coordinate existing owners and check remote
bases, heads, reviews and required checks. Preserve both parent histories. No
force push, squash, cherry-pick, rewrite or edits to the incoming refs. Exclude
PR #117, PR #124, plugin changes, new defaults, publication and rollout. The
Python 3.14 cleaner remains usable without Buildlimits. Keep one invocation
lock, one inventory and one measured budget per filesystem. Preserve the
whole-target rules, fixed plan, held guards, exclusions and failure accounting.

Use renewable git scratch leases for evidence, private test resources and
recovery patches. Keep build output under its own worktree. Record admission,
expiry, ownership, mount, space and concurrency before each lane. Never use a
real agent tree, production service, shared registry or host configuration.
Bound every wait, time out closed and reap supervised children. Respect managed
build admission and serialize Cargo and host lanes.

## Tolerances (exception triggers)

Pause the affected merge if heads move, PR #114 ceases to be an ancestor, an
unreviewed protocol appears or an incoming branch includes unrelated scope.
Reconcile the new graph before continuing. If already included, document
ancestry and run its controls without fabricating a merge. A missing host
capability, uncertain writer, leaked descriptor, unidentified link, unsafe
root, exceeded resource budget, failed gate or incomplete receipt blocks that
claim. Preserve evidence, stop destructive work there and continue independent
checks. Escalate any proposed weakening of refusal or new handoff convention.

## Risks

A free kernel probe can conceal pending custody. An old fixture can collapse
that state into uncertainty. Pair coverage can hide an ineligible subject. An
incompatible adapter can launch work without a durable handoff. A stale wheel,
private checkout import or unrelated successful sibling can falsely suggest a
pass. Require independent identity, operation and outcome evidence for the
exact subject, phase and executable throughout.

## Surprises & discoveries

The mixed rehearsal used base `56fe9b9ee5b2601df9ed4bf53884aad24d845ccb` and
tree `4e9a41055f78971b421c55bc083a98cbc30edb52`. Its joint6.patch digest was
`1b732f649aa9901985bd04f7daff75dd8ba11855aa934f015c87705f297fb455`. It included
PR #117 and PR #124. Consult the join review and patch for conflict intent
only. Its early focused run failed two tests. A custody test patched the removed
`_say` hook and the verification inventory omitted the printing property. The
isolated PR #125 run of 302 tests and 84 documentation and contract checks used
Python 3.15.2. Repeat on the joined baseline.

The pure projection rehearsal also found zero planning FENCED rows otherwise
capable of mutation. Add directed counterfactuals even if every generated pair
passes.

The projected 101 rows retain only 23 of the original 89 identifiers. Compare
semantic obligations for all prior levels, preserve the identities of the 53
directed tests and bind the revised matrix manifest to the exact tree. Verify
every hard-coded template by the operation it must reach. A matching count
alone cannot establish continuity. Require all 1,214 original execution pair
classifications to agree before accepting the additional levels.

## Decision log

- 28 December. Land launcher robustness before the custody merge. Integrate
  PR #114 through PR #125 to retain both repairs and a single ancestry path.
- 28 December. Represent FENCED separately at planning and late acquisition.
  It is a reclaim-unit refusal. Cargo profile guards have no such outcome.
- 28 December. Keep the matrix extension separate from merge resolutions.
  Require direct tests in M2 so every intermediate commit remains safe.

## Proof sketch and review questions

Let P be the fixed set of eligible groups after whole-target selection.
Descendants of selected wholes never enter P. A planning fence removes every
group of its unit from P. Subsequent observations can only reduce P, so
clearing that fence cannot add work. A late fence prevents the outer claim and
therefore prevents every inner guard and removal for that unit. A refusal
cannot earn a completed group, freed bytes or a post-removal usage read.
Preserve other reasons in their existing precedence. Independent work can
advance until actual recovery or unavailable usage stops that filesystem.

Challenge the proof with a disappearing fence, a late link between inspection
and acquisition, an alias, a same-unit sibling, a second fence, an invalidated
whole, an independent unit and a failing usage read. Verify that a successful
probe never acts as a held lock. This argument relies on cooperating custody
and the documented filesystem boundary. It makes no universal race claim.

## M1. Preserve launcher robustness

After review, put this plan in docs/execplans/marathon-4-2-1-custody.md. Commit
and push the planning checkpoint with `[skip ci]` last in its body. Start
clean. Freeze full object IDs after fetching and comparing PR heads.

```sh
git fetch origin
suite=$(git rev-parse origin/marathon-4-2-1)
printing=$(git rev-parse origin/fix-lease-printing)
handoff=$(git rev-parse origin/issue-70-resource-lease-handoff)
repair=$(git rev-parse origin/marathon-114-repair)
git merge-base --is-ancestor "$suite" HEAD
git merge-base --is-ancestor "$handoff" "$repair"
git merge --no-ff --no-commit "$printing"
```

Check the merged launcher fills missing standard descriptors before parsing or
opening locks. Preserve raw unit bytes through stdout.buffer when present,
print-only behaviour, broken pipes, closed streams, diagnostic failures, exit
codes and refusal markers. Reproduce the old defect with the incoming printing
tests on an isolated predecessor. Keep the property
`lease_printing.units_are_written_as_their_own_bytes` in the independently
recounted verification inventory. Run the milestone gates below, record the
tree, commit the true merge and push it before M2.

## M2. Integrate custody and refusal

Recheck pins. Run `git merge --no-ff --no-commit "$repair"`. Keep M1 output
handling alongside argument preflight, `_resolve_and_run`, batch acquisition,
descriptor selection, flag rollback and `_withhold`. Check both duplication
entries, package inputs and dependencies. Resolve documentation semantically.
Do not import rehearsal inventory totals, extra roots or unrelated fixtures.

In test_lease_custody.py patch `lease_refusal.write_diagnostic` with its
message and stream arguments. Require independent exclusive reacquisition
inside the diagnostic callback after a failed offer. Delaying release until
after the write must fail. Test closed standard descriptors, refusal status
collisions, duplicate aliases, failed flag changes and no leaked descriptors.

With refusal reporting enabled, prove real exclusive reacquisition before the
marker write can block, then again at diagnostic entry. Check that neither
successful legacy nor v1 execution inherits the refusal channel.

Use the existing registry, inspection, planning and batch ports. The exclusive
cleaner claims only the canonical reclaim unit. Shared writers also lock the
distinct exact candidate and fence those descriptors. Bind same-unit
observations to the unit passed by the batch. A missing lock is free at
inspection. An existing valid lock and unreadable kernel table give UNKNOWN. No
observation authorizes removal. Require an actual non-blocking exclusive claim,
followed by the link count check. Test a busy descriptor with extra links,
where the explicit fence takes precedence at acquisition. Inject descriptor
metadata failure. Confirm that every descriptor closes and that no protected
deletion follows. Preserve interruption propagation. Never infer ownership from
a PID, heartbeat or token return.

Map `PROTECT_LEASE_CUSTODY_PENDING` in artefact_preview._UNIT_STATES between
held and unknown lease reasons. Map FENCED explicitly in group_batch._refusal
and tests/lease_support._REFUSAL_ANSWERS. Exercise the literal enum before the
fix. Require `LEASE_CUSTODY_PENDING` rendered as `lease-custody-pending` and
the bounded whole counter `protected_lease_custody_pending`. Keep target,
leftover, group and member totals distinct. Update combined-sweep-cases.json,
contract tests, semantic snapshots, exporter mapping, guides and design.
Recount properties from the integrated tests. Run direct controls and gates,
then commit and push the second merge. Verify PR #114 ancestry again.

## M3. Extend the matrix and prove non-vacuity

Add FENCED to planning lease and late outer axes in matrix_contract. Split
outer refusal from guard exclusions in matrix_pairs. Review early vetoes,
usage-loss feasibility and independent test_matrix_review enumeration. Update
matrix_trace, matrix_subject, matrix_receipt origin checks, stop assertions,
directed IDs, schema, serial manifest and process controls. Preserve the
ordered whole, group and read timeline and outside-root witness. Use the
existing helpers. Any new private fixture must document its scope and reuse
after a repository search.

If the surveyed 16 axes persist, expect the raw product to rise from 67,184,640
to 119,439,360 and raw pairs from 1,214 to 1,311. Predict 1,053 feasible and
258 excluded, subject to independent review. Derive actual counts and reasons
before regenerating tests/matrix-nodes.txt. Audit the previous 89 generated
rows, 53 directed cases and 29 process controls by identity. Never infer
reachability from setup or accept count drift by refreshing hashes. Refusal
plus lost reread needs another acting unit after refusal. Losing the
whole-target reread would prevent all late claims on that filesystem.

For **each** legacy and per-unit layout use critical pressure, stale known
outputs in retained targets, eligible age and mount, a recent independent
`build.o`, no active writer, available guards and sustained pressure through
all required attempts. Assert initial eligibility independently. Pin output,
fingerprint and sibling identities.

Keep pressure at or above exit until both units are observed. Isolate the two
same-unit groups from unrelated refusals. Planning produces aggregate counts
and no terminal records. Compare both identities against the fixed plan and
surviving files. Late refusal requires two exact terminal records and a FENCED
result without a handle. Prove release by exclusive acquisition. A shared lock
can succeed while a fence remains.

- Planning sole veto. Create a real private custody link on the canonical
  registry inode and prove no kernel holder. Verify a pending reason for both
  eligible same-unit subjects. Clear the owned fence after planning. Neither
  subject may be added, guarded or removed. A fresh invocation must reclaim the
  eligible subjects after successful exclusive acquisition.
- Late sole veto. Plan both subjects free, then link before the real outer
  attempt. Verify attempted acquisition, refusal, terminal preservation of both
  subjects and zero inner guards, removals or associated rereads. Release after
  refusal and require the same frozen result and fresh success.
- In both cases require actual removal of an eligible independent control
  during the refused invocation and preservation of a protected sibling and
  eligible outside-root control through replay. Bind observations to exact
  operations. A disabled remover, ignored fence, UNKNOWN substitution, replan
  after release or borrowed sibling success must fail independently.
- Cover two owned links where dropping one still refuses, exact-path aliases,
  busy and uncertain observations, dry preview, selected whole invalidation,
  strict threshold equality, unresolved status 3 and filesystem isolation.
  Record actual registry evidence separately from injected histories.

Build private HOME and XDG configuration, state and runtime paths. Derive
fallback fixtures from builtin_scan_roots and independently check the current
declaration of ~/.lody/repos and ~/Projects. Exercise explicit config and
positional replacement, `roots = []`, absent roots and no home widening. Use
controlled thresholds. Assert actual mode, counts, effects, opt-in
`--artefacts`, dry immutability and whole-only `--no-artefacts`. Rebind root
expectations after a separate PR #124 join. Do not assume its diagnostics.

## M4. Qualify compatibility and hand off

Keep legacy the default. Exercise supported old and new legacy pairs with their
documented limits. Require explicit `--lease-handoff v1 -- ADAPTER` only with a
verified direct matching adapter and contained uncached writers. Refuse nested
neutral offers, strict plus legacy markers, malformed or mixed descriptors,
unsupported negotiation and fallback before writer start. Never offer through
Cargo, a shell, cache or unknown launcher. Arbitrary executables cannot be
assumed to detect an unsupported offer.

Use `test_lease_companion_systemd.py` on the clean integrated producer.
Buildlimits at `41cce933` pins its own `tests/test_lease_custody_systemd.py` to
editable `5591bd3a`. Keep that result as a historical baseline. A consumer
replay needs a separately reviewed pin. Do not override the revision assertion
or claim the consumer suite qualified the wheel. Verify the companion
interpreter, editable module roots, adapter shebangs and private one-token pool
before the producer run. Check BUILDLIMITS_CONTRACT_ROOT,
BUILD_LIMITS_HOST_ACCEPTANCE and BUILD_LIMITS_LEASE_LAUNCHER against the pinned
test requirements. Preserve checkout and shebang verification. Record that
checkout path separately from a freshly installed wheel and its actual command,
imported modules, digest and exact source. Re-run 3.2.3 installed regressions
on the new tree.

The historical consumer harness uses two tokens. Its cached drain row installs
runtime units and reloads the user manager. Keep it separate from the producer
pilot. Prevent admission of another job while the harness artificially
replenishes a token during supervisor loss. Bound waits from outside the
harness and preserve custody if that bound expires.

Require a fresh populated scope, original read-only cgroup.events descriptor,
synced unique links before armed acknowledgement and no start on missing
acknowledgement. Verify real exclusive refusal during writer and observer loss,
actual scope emptiness and eventual release. Reconcile retained links after
uncertainty. Carry real admission, queued Cargo, cancellation, detached cache,
simultaneous deaths and resource measurements into 4.2.2. Keep its acceptance
open until the installed and participating processes are witnessed.

## Verification plan

Use private basetemps. Run focused launcher, custody, handoff, planning,
preview, group batch and pressure tests serially, including
test_lease_workflow.py::test_sweep_after_custodian_loss. Record red and green
controls. Run the serial matrix on M3 and the final candidate with a new leased
parent, reviewed source context and absent output directory.

```sh
export MATRIX_SOURCE="$evidence/context"
test -s "$MATRIX_SOURCE"
export MATRIX_OUTPUT="$evidence/result"
make verify-matrix-controls
make verify-matrix
```

Verify the independent exit, source context before and after, exact node set,
all phases, operation origins and published receipt. Reject skipped rows, stale
or pending-only results, premature reads and altered provenance. For each
milestone run the repository gates sequentially with admission.

```sh
make fmt
git diff --check
git diff --cached --check
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=2
make audit
make markdownlint
make nixie
make verify-contracts
```

Review staged CodeScene deltas and applicable package, mutation, Act and host
lanes. Record missing checks as blocked. Compare the final staged tree to the
tested one. Verify each merge's first and second parents, remote tip and
required checks. Push immediately after each commit. Merge milestones must run
CI. Keep review repairs scoped. Open the numbered PR against the actual
predecessor with links, findings and limitations. Recheck the exact integrated
head before ordinary policy permits merging.

## Recovery, teardown and rollback

Abort an unresolved local merge only after saving evidence and checking
ownership. Never reset shared work. On interruption stop new launches, cancel
supervised work and verify children, observers, custodians and late entrants
have drained. Verify the original scope empty or removed. Retain uncertain
fences for explicit reconciliation. Match private links by recorded device and
inode before removing only owned fixtures. Check remaining link counts and real
exclusive reacquisition. Record teardown, elapsed time, memory, space and
residual paths. Allow read-only enumeration inside a private fixture. Never
remove or reconcile links by pattern. Check expected names and descriptor
identities.

For rollback stop new strict offers first. Keep the upgraded cleaner while any
v1 participant or link may remain. Drain, reconcile and prove release before
reverting both ends in coordinated order. Disabling artefacts alone leaves
whole cleanup active. Do not run an old cleaner against pending custody.
Preserve independent safety repairs and use reviewed forward repairs or reverts
with the same gates. No live rollback is authorized here.

## Outcomes & retrospective

Pending. Record actual parents, tested trees, PRs, source and wheel hashes,
consumer versions, admission, platform, commands, negative controls, counts,
failures, teardown and remaining limits. Update the ledger, guides, release
notes and roadmap only to the witnessed boundary. Hand off the exact joined
revision and unresolved host evidence to 4.2.2.

### Launcher controls on 28 December 2026

The planning checkpoint was `f3a6e8c8`. Before merging, the incoming command
tests ran with the unavailable helper import omitted. Fifteen failed and one
passed. The non-UTF-8 path raised a Unicode encoding error. The standard
descriptor cases saw missing or wrongly bound descriptors. After merging the
pinned printing branch, all 27 launcher tests and all 21 verification inventory
and runner tests passed in 19.05 seconds. The inventory now includes the
byte-preservation property. These tests use the worktree environment and a stub
Cargo command. They do not qualify the installed wheel, strict handoff or
concurrent Cargo.

### Integrated refusal checks on 28 December 2026

The real merge of the printing branch is `c39b0fa4`. Before mapping custody
into partial planning and batch refusal, the preview, sibling and late refusal
controls failed. A fourth failure exposed a removed diagnostic hook. After
repair, 270 focused tests passed, including an exclusive reacquisition at both
the marker and diagnostic boundaries.

A second investigation found that a successful exclusive lock could name a
moved file. The old code also propagated a metadata read error. Four new tests
failed on that implementation. Review required both the held and named inode to
be owned regular files with positive link counts. Require identity before
checking for a fence. The new tests hold an independent descriptor to the
original inode and acquire it after refusal. A symlink to that same inode must
fail. The revised lock, lifecycle and custody tests passed 56 cases before
adding the combined busy and fenced regression.

PR #136 at `787659af72f2b5a78fa18ca5f44ac13ba5fc123a` joins `c39b0fa4` and
`75a2165f`. All eight gates passed with 3,691 passes, ten snapshots and 810
skips. The bounded search confirmed 33 clauses. CodeScene reported no new
warnings. The next merge carries PR #135 at
`780f848e31d0c4af7fd23668d18955a2e1b1d294` before adding custody rows. The
upstream guard revisions and pending counter combined cleanly. Condense the
custom deletion comment to keep the sweep within 400 lines.

The joined duplication scan also flagged two pressure fixture sequences.
Require the failed-reread case to prove both fingerprint children and the
output exist before invoking cleanup. Reuse the existing atime-safe check. This
rules out a vacuous absence assertion if fixture creation changes.

### M3 observations on 28 December

The guard merge `823307d2` passed all eight gates with 3,744 passes and 810
skips, plus 33 bounded clauses. The staged
[custody matrix](../design/combined-matrix-2026-12-28.md#pending-custody-after-the-guard-merge)
passed 158 cases and 29 publication controls. Review added a successful handle
and unit check and observations of the outer shared container. The separate CLI
cases cover the current two roots. Rebind them when joining #124. A simulated
five-root declaration cannot qualify that merge.

After improving the fixture diagnostics, the second run again passed all 158
cases and 29 controls with the same membership and pair evidence. The published
receipt records this second tree. The test-only survivor projection removes an
expected whole subtree by exact name and slash prefix before applying the
expected member list. It grants no production authority.

The restarted host uses strictatime on the session temporary filesystem. Two
legacy differential cases returned revalidation-changed because listing the
unexpected fingerprint directory renewed its access time between manifests.
Both remained protected. Check the structural veto on the actual held listing
separately and allow the earlier changed-evidence refusal. All 28 differential
cases then passed. This does not authorize removal of a directory found in
fingerprint metadata.

M3 completed on the staged runtime after all eight gates, 3,786 passing tests,
810 skips, ten snapshots and 33 bounded confirmations. The third serial matrix
replay again passed all 158 cases and 29 controls. M4 remains open. Installed,
live companion and concurrent writer evidence need the joined runtime and the
current #114 compatibility review.

### M4 partial receipts and verifier carry

The installed wheel from `854e88a4` passed identity, 46 reference and 18 corpus
cases, followed by 17 real-Cargo workloads: 160 commands, 146 confirmed
removals and 15 rejected receipt corruptions. The owned stage was verified
absent. The compact evidence is
[the installed custody Cargo receipt](../design/installed-cargo-custody-2026-12-28.json).
The same wheel passed all four old/new legacy launcher pairs and seven
unsupported negotiation refusals. Eight installed decisions prove actual
independent reclamation and subsequent reclamation after the original lease is
released. All 11 case trees were retired. See
[the compatibility receipt](../design/installed-custody-compatibility-2026-12-28.json).
These are installed local witnesses, not a systemd pair or a concurrency claim.

Forward-merge #135 `fa08bc88`, including #134's exact quoted UV header
recognition, before the installed supervisor repeat on the roots/properties
join. Keep its original scope-inode witness. M4 remains open until that
separate installed boundary and its negative controls complete. Retain the
historical consumer pin and keep newer #114 source changes outside this
receipt's claims.

## Revision 2: carry the repaired current producer

The original producer has advanced through separate #140 and #125 without
rewriting its history. The candidate #125 head is `39fce73d`, runtime
`e81018ff`, with a new repaired source/wheel companion receipt. The core
combined branch remains at `cb70631c`, runtime `3a581210`. Do not transfer the
producer-only acceptance to this combined binary. Its latest exact-candidate
assessments and the present plan challenge must clear before integration.

- [x] M2r. Forward-merge the frozen #125 candidate, preserving both histories.
- [x] M3r. Reconcile every generated property row and repeat the combined
  matrix, sole-veto controls, bounded contracts and ordered local gates.
- [ ] M4r. Qualify this exact combined checkout and installed wheel against the
  matched private consumer, with source/runtime/wheel refusal controls and
  independently verified retirement. Repeat applicable installed compatibility
  and Cargo rebuild boundaries; leave unavailable native lanes blocked.

Use the existing arm receiver, diagnostic boundary, close-failure properties
and receipt from #125 rather than reimplementing them. Retain this branch's
stronger `lease_inspection.exclusive_status` call after actual flock
acquisition. It requires the held descriptor and live registry name to identify
the same owned regular inode with positive links before fence classification. A
busy holder, missing/replaced name, symlink, unavailable metadata or pending
fence must still preserve the unit. Do not replace that call with the
producer-only hard-link count check. The existing moved-name, metadata,
same-inode-link and independent reacquisition regressions must remain red
against the prior defective code.

Resolve conflicts by responsibility: keep combined group/pressure paths and
stronger guard logic; adopt producer-owned custody/diagnostic/receiver changes,
original witness and their focused controls. Retain both developer-guide
additions and exact historical receipts. New producer property rows must enter
the central verification inventory, including their bounded synthetic histories
and distinct real-descriptor witnesses. No new port or abstraction is expected.
If one becomes necessary, sweep existing helpers and record its scope first.

Before mutation save the clean head, frozen incoming head and source identities
in leased evidence. Perform a no-commit merge, inspect every conflict and
production delta, then run focused custody/guard and property/inventory suites.
Repeat all eight ordered gates, bounded predicate searches and the actual
matrix commands from the existing receipts. Negative controls must prove the
stronger guard survives; a successful producer-only run cannot substitute.
Commit and push only validated milestones. Do not repeatedly move descendants
while this layer is under repair; restack bottom-up after a stable
qualification.

M4r uses disposable owned trees and the established private Python-writer
consumer harness. Keep the original scope descriptor, identity, writer and
cold-control assertions. Label preflight acquisition separately from the
sweep's own held guard. No native host-pool grant, detached writer or scheduled
service claim follows. The global native retirement contract remains blocked as
documented in #142; it is not authorization to attach the private supervisor to
the host compiler pool. Native gates need actual admission and resource floors.
Do not publish, repin, install globally or deploy this candidate.

## Revision 3: incorporate the integration design challenge

Response `8157068139` requires four clarifications before execution. The
exclusive-status check follows the actual attempt, including BUSY. A valid busy
inode with an extra link yields FENCED; invalid held/live identity or
unavailable metadata yields UNKNOWN. Either refusal returns no lease. Preserve
independent reacquisition, moved-name and same-inode symlink controls.

### Reproducible companion replay

Complete retained historical sources are published with per-file SHA256 and
byte counts in the
[helper artefact](https://github.com/leynos/rust-cleanup/pull/136#issuecomment-8157121569)
and
[controller artefact](https://github.com/leynos/rust-cleanup/pull/136#issuecomment-8157122443).
These are the actual earlier qualification helpers, not a new harness inferred
from receipt summaries. Extract only into this task's leased evidence, verify
every file digest, and retain the original copies. The repaired producer
receipt also records their original and adapted hashes. Do not execute
historical host paths without rebinding them to newly owned fixtures.

Permitted adaptations are explicit candidate/evidence/worktree paths, frozen
source/runtime/wheel expectations, combined CLI availability and additional
pre-worker runtime-pin validation. Preserve original scope/writer/control
assertions, private-pool and wire conventions. Record each old/new helper hash
and reason in an adaptation manifest; inspect every semantic diff. Any
necessary lifecycle change requires a revised plan and qualification, not a
hidden patch.

Use candidate-managed Python 3.14 for all controllers, including collection;
the existing matched consumer `41cce933` uses its own Python 3.15 environment.
Retain reference framework `240f46dc` only for metadata validation, never as
the subject. The build stage and archived exact wheel remain inside the
candidate's own qualification worktree. Run the adapted owned controllers in
this order:

```sh
"$candidate_python" -I "$task_evidence/prepare.py"
"$candidate_python" -I "$task_evidence/run_controls.py"
"$candidate_python" -I "$task_evidence/run_pair.py"
"$candidate_python" -I "$task_evidence/collect.py"
```

The controller must reject wrong source, runtime and wheel pins before any
worker or case starts. Require their distinct failure messages and zero worker
observations; do not count an unrelated import failure. Keep original failure
logs, unit names and exact source/runtime/installed import pins. The collector
uses the matched consumer's manager environment and an independent
`systemctl --user list-units --no-legend --plain --all` query over every exact
owned unit name. Require no returned units, absent case/external runtime trees,
no pending links and stage identity match before retiring only that stage.
Archive and rehash the exact wheel first. Retain any undrained owned fixture.

This companion witness qualifies whole-target protection, cold-control deletion
and later recovery. It substitutes active-build and Cargo-lock probes. It is
not live combined-group mutation evidence. Group custody remains covered here
by the combined matrix and directed source controls; later concurrency
qualification must supply a separately named live group witness. Preflight
lease observations remain distinct from the sweep's acquired guard.

### Failure and recovery obligations

| Boundary                                     | Could a writer have started?               | Retained evidence                                                            | Recovery prerequisite and blocked claim                                                                                        |
| -------------------------------------------- | ------------------------------------------ | ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Preparation fails before arm                 | This offer has not authorized one          | Any owned links whose cleanup fails, open owned rights and primary error     | Verify no accepted writer, owned identity and actual cleanup; failed attempts establish no release                             |
| Arm acknowledgement uncertain                | Conservatively yes                         | Original scope handle, pending links and controller failure                  | Verify the original scope and writers empty before identity-checked recovery; no successful handoff claim                      |
| Scope unreadable or unknown                  | Yes                                        | All pending links and original scope descriptor                              | Preserve until original scope emptiness is established; never substitute a new path or heartbeat                               |
| Fence removal fails after verified emptiness | Writer lifetime has ended for that scope   | Failed owned links and first removal error                                   | Reverify scope and link identities before targeted retry; no retirement claim while a link remains                             |
| Received-right close fails                   | Rejected arm has not authorized this offer | Unclosed owned right and original validation error with bounded cleanup note | Verify actual descriptor state and close only owned rights; attempted close is not confirmed closure                           |
| Flag restoration fails before exec           | Workload is refused                        | Owned descriptor identities and attempted rollback                           | Verify flags or retire owned descriptors before reuse; no restored-state claim from a refused setter                           |
| Both owners die after arm                    | Yes, a contained writer can survive        | Durable fence, original scope and writer-exit evidence                       | Upgraded cleaner preserves until verified original writer exit and scoped manual recovery; kernel lock survival is not claimed |

Concurrent cleanup or diagnostic failure must not replace the original
validation or fence exception. Cleanup-only errors propagate. Retain strict
mode refusal for unsupported detached/shared-cache configurations and drain all
pending custody before rolling back to an older cleaner. Native host-pool
retirement remains blocked as stated above. These clarifications implement the
reviewed safety boundary; they do not ratify new scope or deletion authority.

The current-producer merge resolves four conflicts by responsibility. Keep
combined telemetry counters, symbolic/installed guide sections and the stronger
marker-before-diagnostic release test. Exercise its new actual socketpair
failure through the producer process port, retaining both marker and diagnostic
reacquisition assertions. Keep producer child reaping and exact fenced refusal.
Both original group-attempt and held-removal source files remain
byte-identical; registry/inspection changes are documentation only and the
strong acquired/busy status adapter remains in place. The first focused
custody, descriptor and registry selection passes 71 tests.

The central inventory initially rejects three incoming rows, as intended. Add
the two bounded close histories and the original-scope observation history,
with their distinct synthetic and real boundaries. Source-level group custody
remains matrix evidence; the incoming whole-target companion receipt does not
qualify this new runtime. Repeat focused strong guards and inventory, then all
ordered gates before committing M2r. M3r and M4r remain open.

M2r passes all eight ordered local gates with 3,845 tests, 810 explicit
optional or native skips and ten snapshots. CodeScene is clear. The 71-case
initial selection and 22-case strong-guard/inventory selection both pass.
Restoring only the prior descriptor-only fence classification makes the
existing live-name substitution regressions fail; exact current bytes were
restored. This confirms that the incoming simpler guard did not replace the
combined safety boundary. Only this progress documentation changes after the
complete source run. Verify source identity and repeat documentation gates
before publishing the merge. M3r still requires the actual clean-head matrix
and bounded searches; M4r still requires new combined source/wheel receipts.
Earlier receipts remain historical and neither live group nor native admission
is qualified here.

M3r passes at clean source `e119e851`: 158 actual matrix cases, 29 publication
controls and 33 required bounded confirmations. The
[current-producer matrix receipt](../design/combined-current-producer-matrix-2026-12-28.md)
binds source/runtime/tests, exact published payload, log digests and owned
temporary-root retirement. The checkout remained clean. Only durable receipt
and progress documentation change afterwards. Repeat documentation gates before
publishing this milestone. M4r and all native/live-group/service boundaries
remain open; source fixture evidence does not transfer across them.

Hosted M3 CI `52342808612` rejects the generated matrix case identifier
`68afe55c9420` as spelling. The prior local spelling run preceded staging the
new JSON, so it did not inspect that payload. Add one exact identifier pattern
to `typos.local.toml`, regenerate the committed configuration and stage new
documents before the repeated gate. Preserve the published matrix bytes. The
hosted mount witness and all six pinned Cargo lanes pass at `43cadc74`,
including 1.99.1 and 1.100.1; those are source witnesses, not installed or
concurrent-admission acceptance. Source/runtime/tests remain unchanged for this
spelling-only repair. Repeat applicable formatting and documentation gates
before the repair push; retain the failed CI evidence.

### M4r source-wrapper preflight repair

The first combined companion attempt stops before any worker or case starts.
The built wheel and source/runtime/wheel refusal controls pass. The editable
source launcher uses UV's quoted shell trampoline because its private
interpreter path is long; the older companion helper only accepts a direct
header. This is a qualification-helper restriction, not a failed custody case.
Retain the failed lane log and incomplete marker, verify no worker receipts or
case trees and independently claim the controller lock before retiring only
that marker into the excluded-attempt evidence.

Reuse the already qualified `installed_wheel._uses_interpreter` predicate from
reference `240f46dc` for the helper's header. Keep exact byte comparison of the
entire remaining launcher body. This accepts only the existing certified direct
and bare/quoted trampoline grammars, never arbitrary shell content. Add owned
text-only controls for all supported headers and foreign interpreter, extra
flags, environment expansion, trailing command and body substitution. Execute
none of those synthetic scripts. Record old/new helper digests and this limited
adaptation; the original witness, consumer and lifecycle helpers stay
unchanged. Repeat the three pre-worker pin refusals, then use fresh private
case roots for the checkout/wheel scenarios at frozen source `b5f3283e`. The
stage contains only the previously verified private environment and wheel, so
keep that archive pin and verify stage identity rather than rebuilding to hide
the first failure. Retain all excluded logs and independent final retirement
evidence. No native Cargo, actual host-pool or live-group claim follows from
this repair.

The repaired preflight passed all eight text-only header controls and repeated
all three wrong-pin refusals before any worker. The current combined checkout
and wheel then passed both normal completion and owner-loss cases. The isolated
producer Python 3.14 collector verified all twelve owned transient unit names
absent, external runtimes and case trees removed, exact wheel archived and
owned stage removed after identity checks. Fourteen checkout observations are
validated independently; removing scope observations from a copy fails that
validator. Retain the excluded first preflight and its physical-lock recovery.
The
[current combined custody receipt](../design/combined-current-producer-custody-2026-12-28.md)
binds source `b5f3283e`, runtime `c46dbe31`, consumer `41cce933` and the
wheel. M4r remains open for installed compatibility and actual Cargo rebuild
acceptance. These four Python-writer whole-target cases do not satisfy native
or live-group concurrency qualification. Only documentation and receipts change
here.

A separate fresh installed wheel at the same source/runtime passes the eleven
legacy/negotiation cases: eight actual removals, four held-lease protections
and seven explicit refusals, preceded by all three pin controls. Wheel
verification repeats after the lane; exact archive, case and stage retirement
are recorded in the compatibility receipt linked from the current combined
custody guide. No compiler or transient supervisor was started by this lane.
M4r's installed compatibility repeat is satisfied; its installed real-Cargo
acceptance remains open. This receipt-only checkpoint preserves both wheel
digests separately.
