# Exercise journal confirmation failure boundaries

Status: IN PROGRESS. Roadmap 3.2.3 / 4.2.1 qualification prerequisite. Parent:
PR146, exact source e354ba319e203361d41f70f99efcd7f816db45ea. This is a small
test-only successor; the actual Podman pilot remains PR147.

## Purpose and observable outcome

Strengthen three focused controls requested by source assessment 8189098978: a
file/directory-sync failure after prior confirmation in the same controller, a
malformed retirement generation, and lease expiry during history inventory. The
unmodified journal must pass, while representative seeded defects fail. No
engine, account, container or systemd command is introduced or executed.

## Conformance basis

Preserve the accepted protocol in marathon-podman-capability.md and assessment
8188446016. Existing source passes all seven gates, 4,407 tests and thirteen
seeded controls; 8189098978 finds both original defects addressed subject to
its stated assumptions. The new controls strengthen the admitted journal scope
without changing ADR 001 A1-A3, ADR 002 or product behaviour.

## Context and reuse

Change only tests/test_managed_podman.py and
tests/test_managed_podman_recovery.py. Reuse their private task/intent
fixtures, real kernel flock and actual owned metadata operations. Extend the
existing parameterized sync faults rather than adding another injection
framework. Product and journal helper bytes must remain identical to the parent.

## Constraints

Keep the parent journal's 900-line own-change ceiling intact by placing these
additional controls in a small qualification successor. Do not drop tests or
raise that parent's budget. Test-created files remain isolated and private.
Never use real agent targets or host account/service commands. Use Python 3.14
and serial full pytest with two workers. Preserve every failed control log and
restore exact source bytes after each seeded defect.

## Verification plan

I1: a failed new retirement cannot reuse an earlier in-memory confirmation.
Prepare actual intent/creation and successful retirement under one held lock,
then fail the next generation's real file or directory fsync. Admission must
remain unresolved. Seed omission of confirmation revocation; the new cases must
fail. Keep continuing-error/reopen observations separate.

I2: a malformed retirement generation cannot become an empty successful
history. Write a known retired attempt, corrupt only its owned generation, then
reopen. Parsing/validation must refuse. Seed bypass of historic retirement
validation; the new case must fail.

I3: admission must read the lease clock after potentially slow history work. An
injected history callback advances the trusted clock before returning.
Admission must refuse without writing intent. Move the lease check before
history in a seeded fault; only the delayed-history control should reject it.

The existing library behaviour is expected to pass the added tests; this is a
coverage change, not a newly claimed product fix. Seeded red/green controls
substitute for a fictitious failing baseline. Real metadata fault injection and
the deterministic clock remain distinct from native writeback/crash proof.
Truthful observations, stable private root and ordinary successful filesystem
operations remain explicit assumptions. No new formal proof is introduced.

## Milestones

EP-J1 commits the plan and reconciles a focused independent source challenge.
Standing owner authorization permits immediate execution after substantive
findings are addressed.

EP-J2 adds the three focused controls, executes their positive/seeded-negative/
restored histories, verifies helper-byte identity against the exact parent, and
runs all gates. Publish the logical test-only PR against PR146. The actual
runner may adopt this qualified successor; no physical pilot claim follows.

## Commands and acceptance

Run pytest on the two focused modules, then the repository gates in order: make
check-fmt, make typecheck, make lint, make test PYTEST_XDIST_WORKERS=2, make
audit, make markdownlint and make nixie. Serialize full pytest with the
existing marathon-full-pytest.lock. Inspect CodeScene content. Stage new files
before spelling; record exact source and test revisions plus all failures.

## Tolerances

Against e354ba319e203361d41f70f99efcd7f816db45ea, allow 70 net executable test
lines, zero configuration changes, and zero non-plan prose lines. ExecPlans are
excluded. No new module or helper abstraction is planned; each existing file
stays under 400 lines. An actual source defect, missing fixture seam or larger
change stops the affected scope for an explicitly reviewed plan revision under
standing owner authorization.

## Progress

- [x] 2026-12-29: reconcile parent source verdict and create isolated worktree.
- [x] 2026-12-29: EP-J1 checkpoints and challenge 8189567204 reconciled.
- [x] 2026-12-29: EP-J2 controls implemented; five fault/restoration histories
  match final bytes and all seven integrated local gates pass.
- [x] Inspect current integrated hosted checks and whole-plan assessment.

## Risks

A test that fails only because of an earlier pending guard is vacuous for
confirmation revocation. Keep the successful first confirmation in the same
held controller and assert it is revoked after the actual injected fault. The
clock callback is a deterministic port history, not measured slow I/O.

## Surprises & discoveries

The source assessment clears original cached-retirement/stale-clock findings
but requests these additional direct histories. Keep its root-durability
integration prerequisite assigned to the real runner in PR147.

## Decision log

Use a small test-only successor to preserve the original review boundary and
all requested controls. No product API, persistent format or safety policy is
changed. Do not claim mutation resistance from code reading alone.

## Outcomes & retrospective

Pending execution and independent qualification. The real pilot, hosted
provenance, Cargo, Buildlimits and managed-service roadmap obligations stay
open.

Revision 2026-12-29: scope the three requested direct controls as a bounded
qualification successor without enlarging the journal parent.

## Reconcile challenge 8189567204

Before injecting each next-generation sync fault, confirm the first retirement
under the same held controller and assert pending is empty. After the actual
expected error, assert confirmation is revoked and begin refuses a different
valid attempt without creating its intent. A reopened controller is a separate
observation and cannot substitute for that same-controller assertion.

Malformed history covers truncated JSON and well-formed JSON with an invalid
closed-record shape. Reopening itself must raise the parsing/validation error;
a later unresolved refusal would be vacuous. Separate mutations bypass all
historical validation and the retirement contract alone, so both paths have an
appropriate counterexample.

Install the history wrapper only after controller entry and a known valid,
resolved retirement. Advance the clock just before that wrapped history call
returns. Moving the lease check before history must fail because new work is
admitted; no unrelated pending guard or duplicate token can supply the failure.
Run each mutation separately, retain exact failure assertions and restore
helper bytes before gates. The seventy-line test ceiling remains sufficient.

Revision 2026-12-29: adopt all four challenge requirements and make successful
preconditions, same-controller authority and distinct failure paths explicit.

The expanded focused suite passes 38 cases against the unchanged journal. Own
changes are 51 net test lines across the two existing modules, within 70; no
product, helper, configuration or new module changes exist. Five actual seeded
controls separately omit confirmation revocation for next-file and
next-directory sync failure, bypass history parsing, bypass only the closed
retirement contract, and move the lease check before valid history. Each
produces one intended failure, with passing positives before and after and
exact helper restoration. Their assertions show retained old authority,
unvalidated controller entry, and actual failure to refuse expired admission.
No failed control is credited as crash durability or a container witness. The
receipts are retained in leased
guard-review-dec29/podman-journal-extra-controls. Full local gates and source
completeness assessment remain pending.

All seven local gates pass on Python 3.14.10: 4,412 tests, 810 optional skips
and 13 snapshots, plus formatting, typechecking, lint, dependency audit,
Markdown/spelling and Nixie. CodeScene has no introduced finding. Product and
journal/serializer helper bytes match the exact predecessor. The source
milestone is implemented; published-candidate completeness, current-head CI and
ordinary review remain pending. The actual pilot and root durability
integration requirements remain with PR147.

### Assessment repair: preserve baseline partitions

Assessment 8190687605 accepts the new arrangements but identifies replaced
baseline partitions. Restore retirement file/directory sync faults after
reopening with recovery=True, alongside the same-controller cases. Restore
empty-history held-clock expiry alongside valid-history before/history cases.
Use the existing parameter tables and context handling; keep helper bytes
unchanged, the 70-net-test-line ceiling and all file-size limits. Run the
focused cases, verify their distinct arrangements and repeat all gates before
requesting a candidate-bound reassessment. Existing seeded controls remain
evidence for their prior exact test bytes; rerun against the repaired bytes.

The hosted coverage failure in three existing capability CLI tests is a
separate interpreter-arrangement defect inherited from the parent. Track it
independently and retain the locked-interpreter guard; do not weaken product
admission to obtain a passing test. Current hosted CI is failed, not green.

Revision 2026-12-29: restore baseline partitions requested by the whole-plan
assessment while preserving the added non-vacuous controls. Completion remains
pending repaired qualification and the independent inherited CI correction.

Baseline repair results: 41 focused cases pass, including both original
recovery-mode retirement-sync partitions and empty-history clock expiry. All
seven local gates pass on Python 3.14.10: 4,415 tests, 810 optional skips and
13 snapshots. CodeScene reports no introduced finding. The final tests add 59
net lines against the parent, below the 70-line ceiling. All five seeded
controls were repeated against these test bytes, each failing one intended
assertion with positive runs before/after and exact helper restoration.
Receipts: guard-review-dec29/podman-journal-baseline-controls/receipt.json.

The unchanged inherited hosted interpreter arrangement remains failed and is
assigned to the independently reviewable PR149 at the earliest PR142 boundary.
This repair checkpoint does not claim hosted green or whole-plan clearance.

### Adopt the qualified journal/prefix predecessor

The combined journal predecessor is PR146 at
63de082781c85a09d4c17351848832ea6e8e3e7d, now based on qualified PR149
ca1e6276cf44ef3755bacee2a3eaef26968b5b68. The journal, contract and serializer
exactly match previously cleared e354; incoming capability tests and snapshots
exactly match ca1e. All seven integrated local gates pass 4,408 tests, 810
optional skips, 16 snapshots; CodeScene is clear. Exact CI 52572394706, Act
52572394876 and installed-cargo 52572394820 pass. These results are not
physical/native or branch-instrumentation qualification.

The independent prefix defect that blocked this test-only successor is thus
repaired at its earliest predecessor. The baseline scenario findings in
assessment 8190687605 were restored at 69fcf4e5: recovery-mode sync failures
and empty-history clock expiry coexist with the new same-controller, malformed-
history and delayed-clock controls. Those test bytes and all journal helper
bytes must remain identical during this adoption. Five existing actual seeded
controls retain their qualified hashes; compare them, not just counts.

After a focused plan challenge, forward-merge that exact PR146 head once and
run all seven gates, using the authoritative marathon ledger's one full-pytest
lock and two workers. Verify inherited capability CLI/snapshot bytes and own
journal test/helper identities; inspect CodeScene. Publish the integration
milestone, inspect its actual hosted checks, then renew the whole EP-J1/J2
assessment with current base/head/plan. Keep the 70-net-test-line own limit,
zero configuration and zero non-plan prose; no new module or abstraction. The
physical runner will adopt the qualified control layer later.

Revision 2026-12-29: reconcile the inherited CI repair and stronger predecessor
before requalifying this whole test-only plan. No engine/account/service or
container fixture is dispatched, and no physical pilot completion is claimed.

### Integrated qualification checkpoint

Plan challenge 8194552157 confirms the adoption is sound within its stated
inspection limits. The forward merge of exact 63de0827 was clean. The two own
test modules match 69fcf4e5 byte for byte; the journal/contract match e354 and
the inherited private-CLI coverage test/snapshot match ca1e. Own executable
change remains 59 net lines against the actual immediate predecessor. Compare
the final hashes to all five retained fault receipts before assessment. New
local and hosted evidence must name this integrated candidate; no passing
predecessor check is transferred. Physical pilot and native crash durability
remain open in PR147.

The integrated local candidate passes all seven gates: 4,416 tests, 810
optional skips and 16 snapshots. The five retained controls each pass before,
fail with the intended defect and pass after restoration. All journal/test
SHA-256 values match their final integrated files; no rerun is represented by
that comparison. CodeScene and exact-head hosted results are checked separately
at publication. The source and control records live in the leased
marathon-qualified-dec29 evidence area, with original receipts preserved in
guard-review-dec29.

## EP-J3. Requalify the journal tests after coverage integration

At b0955d4e4844cdeb9ebde76071866bb135a84095 on PR146 revision 63de0827, CI
52580230546, Act 52580230538 and installed recovery 52580230682 passed.
Assessment 8195135155 identified no further EP-J1 or EP-J2 gap. It did not
independently repeat the mutations. The requested pre-merge checks were
unavailable in 8195305781. Preserve the previous authority boundary.

- [x] Join the published PR146 successor containing PR149 at 7f5f9088.
  Compare both owned test modules byte for byte with b0955d4e. Compare journal,
  contract and serializer with the parent and with 63de0827. Reconsider the
  failure schedule if any executable input differs. Preserve the predecessor's
  generated inventory and interpreter repair.
- [x] Run the journal and recovery cases, refusal CLI and inventory check.
  Retain the five private controls as historical observations only. Require the
  original refusal on simulated failed synchronization, including the cached
  restart, plus the successful confirmation control. Repeat CodeScene, the
  ordered seven local gates, hosted checks and whole-plan assessment. Keep the
  shared lock for full tests. No command here may create accounts, control
  services or touch a shared engine. Leave PR147 separate.

### EP-J3a. Shorten the descriptor comparison before the join

The first rehearsal preserved both test modules exactly and passed 68 focused
cases. The actual PR difference against 6e46d85a failed CodeScene. The
synchronization test reached the 70-line threshold. Before joining, replace the
repeated device and inode reads with os.path.samestat on the descriptor and a
single stat of each named item. These private files are stable during the
injected callback. The standard predicate compares the same pair and does not
change the set of injection sites. Keep this a separate test-only refactor.
Exercise all synchronization partitions and repeat the seven gates. For EP-J3
compare against this corrected revision and verify that the only change since
b0955d4e in either test module is this comparison. No production change or
additional helper is needed.

### EP-J3 dependency reconciliation

Review 8215792920 requested a check of the changed dependencies. The incoming
PR146 at 6e46d85a22539128c8a412720652096624f40dbf includes 7f5f9088. Compared
with 63de0827, the journal, contract, serializer, installation helpers, lease
lock, bounded reads, errors and durability code match. Both owned test modules
match dcd31348. The reclaim module adds a diagnostic mapping and imports its
reason constants. The syntax tree of LeaseStatus is unchanged and the journal
uses only its ACQUIRED member. The parsed project configuration differs only in
duplication exceptions. The lockfile matches. These changes do not alter the
synchronization schedule. Repeat the original positive and refusal tests. The
historical mutation results stand separately.

Before integration, dcd31348 passed all seven local gates with 4,445 passing
tests, 781 skipped and 16 snapshots.

The joined tree passed the input comparison and all 68 focused cases. CodeScene
found no issues against PR146. All seven gates passed with 4,700 passes, 786
skips and 16 snapshots. These are source and journal tests. No managed pilot or
service ran.

## EP-J4. Expose synchronization scenarios and the inventory boundary

At 8a996ab9 all three hosted jobs passed including CI 52723423989. Assessment
8216888072 found no further functional gap. The Unit Architecture row in
8189493298 requests explicit scenarios and an independent clock seam.

- [x] Replace suffix decoding with explicit record, recovery, prior
  confirmation, synchronization phase and exception fields. Preserve all eight
  histories and their order. Keep the first confirmation and refusal on the
  same controller, and retain the restart check.
- [x] Remove the pending-method patch. Advance the injected clock after real
  directory enumeration. A clock call counter alone cannot distinguish a single
  read before inventory from one after it. In a private copy move the read
  earlier and require only the delayed case to fail. Repeat file and directory
  durability controls and all journal cases. Check that no expired attempt
  directory exists. Repeat CodeScene and the seven gates. Preserve the previous
  source and receipts if any scenario loses coverage. This remains test-only
  and cannot grant pilot admission.

## EP-J5. Observe the end of retirement validation

At d5618f91 the eight sync histories and three expiry controls passed. The
seven gates passed with 4,700 tests and 786 skips. Omitting each sync broke
four histories. Moving the clock before enumeration broke the delayed case.
Review 8217725789 identifies an interval that control leaves open.

- [x] Retain the scan control. In a fourth case advance time only after the
  real retirement validator accepts the last record. Use the same resolved
  history. No new intent may exist. Stay within 70 net test lines.
- [x] In a private copy retain enumeration but sample the clock before record
  validation. Only the fourth case must fail between passing runs. Repeat the
  focused journal tests, CodeScene and seven gates. Keep the original test and
  stop if the scenario needs a production change. No pilot is authorized.

### EP-J5 results

At 74798ba8f11e1d69e7adebd2bf3aec3c8614d7eb the 42 focused cases passed.
Omitting file or directory synchronization failed four of eight cases each.
Sampling before enumeration failed the two delayed histories. Sampling after
enumeration but before validation failed only the new history. All controls
passed before and after each private change. CodeScene and all seven local
gates passed with 4,701 passes, 786 skips and 16 snapshots. Hosted CI
52735089762, Act 52735089713 and installed recovery 52735089772 succeeded.
Assessment 8218600470 identified the outstanding progress marks. EP-J3a
supersedes the original byte comparison in EP-J3 as recorded above. These
results establish journal behaviour only. Managed pilot admission remains
separate.
