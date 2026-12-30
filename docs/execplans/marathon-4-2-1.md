# Verify interacting policies and adversarial sequences (4.2.1)

Reviewed on 28 December 2026. The owner authorizes execution. Record the
planning checkpoint before editing tracked tests. Keep fixes to production
behaviour separately reviewable, with a failing test and the appropriate
qualification reruns.

## Purpose and prerequisites

Roadmap 4.2.1 verifies R4 and R9 and exercises R1–R8 together. The operator
needs disjoint previews, faithful affected-target and member reports, and the
same safety boundary under critical recovery, even when the evidence changes
between planning and removal.

The base is #134, the 3.2.3 qualification branch at
`302026a687a01f533eab615edf5995c68c97ac5d`. Its runtime matches #133 at
`6771959c0bc35c8204c552c623cb04e70b936d8f` and includes the 4.1.1 dispatcher
from #132, `846b2f8a18201b17c6e2459b840246800649bb88`. Target that immediate
qualification branch. Preserve its ancestry and check reviews and remote bases
in the ledger. Re-run all affected cases after an upstream runtime or harness
change. Keep the native qualification gate separate from implementation of the
deterministic harness. No completion or default change follows from a synthetic
success alone.

Read docs/roadmap.md §4, docs/design-doc.md §§5, 7, 9.1, 11 and 12, ADR 001 as
amended, ADRs 002–005 and the 3.2.3, 4.1.1 and 4.1.2 ExecPlans. Reconcile
docs/design/combined-sweep-cases.json schema 2, the Cargo lock matrix and the
access-time evidence. Keep the inner guard distinct from the outer lease. Check
all seven concurrency cases against actual test IDs and mark each as parser,
injected, native or installed evidence.

No product switch, extra traversal, new lock or admission convention, disk
filling, external mutable tree, weaker veto or deployment. Real Buildlimits
custody, queued native writers, cancellation and scale are 4.2.2 boundaries.
Keep 5.1.1 activation and the installed 5.1.2 service lane separate.

## Review, rehearsal and open findings

The scratch rehearsal used 4.1.2 runtime tree
`b335ba3eb5465cf294fda424025bd3b53df2c7cb` and CPython 3.15.2 on XFS relatime.
The separate serial CLI run passed 119 test IDs in 53.55 seconds. Another 15
unit and doctest items passed. The source receipt digest was
`edcd2f04c8ed4a0b9e71e5aac5a51cb912451cb9622590217a11a58e6282d55e`. Keep the
lease and receipts in the execution ledger. All 37 private temporary trees were
removed. These are feasibility observations only. A new reviewer must challenge
the updated checker, contract exclusions and scenario oracles on the integrated
head. No independent sign-off or full gates are implied.

- The original pairwise run placed initial loss in all four real priors
  and only the absent dry prior. Add explicit dry normal, pressure and critical
  witnesses for the eight-case cross. Keep separate IDs for directed rows. A
  fallback mode during initial loss earns no measured mode credit. A persisted
  key can remain absent through a real state save.
- All 89 interaction rows request `--artefacts`, including dry runs.
  The `default` group factor means two days. It says nothing about consent.
  Separately run `test_mixed_policy.py` against the same source. File
  enablement alone permits preview in qualification. File enablement or an age
  option alone cannot consent to mutation. Check an absent setting, file false,
  explicit override, rollback, bad file ages, invalid CLI and contradictory
  flags before touching an eligible whole sentinel.
- On the surveyed base there are three registry outcomes. Reinspect the
  #70/#114 and #125 work with Buildlimits #138 before freezing the schema. If
  the join exposes an additional refusal such as a fenced tree, model and
  observe it independently at inspection and acquisition, with no descendant
  attempt. Never merge that evidence into unknown by default.
- The prototype held fingerprint and output times equal. Check independent
  file atime, file mtime and owned directory mtime dominance, equality, future
  and unavailable evidence. A partial listing is a scripted refusal. Link
  independent real read-failure and mount evidence separately. Record
  conflicting and disabled answers and a final change after native planning.
- Direct changes to observations falsified a false guard acquisition,
  restored descendant, fingerprint-first order, extra confirmation and charged
  refusal. These controls check the assertions only. Keep tested faults inside
  the owned boundary and report the distinction from a production mutant. Check
  setup failure, xfail, duplicate reports and missing teardown as well as the
  observed skip and interruption failures.

## Independent review revision and tolerances

The independent review on 28 December challenged eight specific claims. The
pre-change proof obligations for the second rehearsal follow. This revision
does not imply the reviewer has approved the result.

1. Let E be the reviewed complete node list, C the collected list and R
   the phase map. Require equal counts and equal sets E = C = keys(R), no
   duplicate node, and exactly one ordered passing setup, call and teardown per
   node. A repeated suffix from another file is a different node. Omit one
   directed case while retaining all matrix IDs as a control.
2. Schema 2 requires E and C, phase counts, source context, observed rows,
   outcomes, per-level evidence origin and coverage. Bind the Git head, dirty
   state, runtime and test trees, OS, interpreter, plugin versions, mount,
   admission scope and command to checked adjacent evidence. Require the actual
   successful serial process exit and stable before/after facts.
3. Mark injected, derived and real observations separately. Pair credits
   inherit both endpoints. Real shared leases and exclusive lock contention are
   distinct from synthetic unavailable answers. No host equivalence.
4. Record file origin, actual flags, merged policy and CLI status separately.
   Keep consent probes independent of the opt-in product. Exercise the three
   missing dry initial-loss triples.
5. Build a second feasibility oracle from complete stage histories. Each
   legal prefix ends in a refusal, removal or measurement stop. Product
   independent choices only within that history. The union of co-reached pairs
   must equal the checker set. Every excluded pair lacks a completion across
   all histories. Mutating one exclusion alone must fail that equality.
6. Compare normalized selected parents, group identities, owned roots,
   counts and use times from the two actual mutating freezes. Verify local
   record equality against each original selection before comparing rights.
   Different fixtures have distinct device/inode receipts.
7. Interrupt before the first unlink, immediately after the kernel mutation,
   and before the second unlink. Require the exact known prefix in each, the
   original exception and released locks. Preserve the predecessor boundary in
   test_group_refresh.py's
   test_lost_reading_and_broken_sinks_keep_cancellation. A failed delivery
   cannot prove that a downstream sink received a record.
8. Preserve the concurrency map below. Require real external witnesses in
   4.2.2 even where a scripted answer exercises the same policy branch.

| Contract ID                 | Witness                                                          | Boundary                                                                    |
| --------------------------- | ---------------------------------------------------------------- | --------------------------------------------------------------------------- |
| independent-target-progress | test_only_the_younger_unit_can_determine_recovery                | Real competing lock or injected refusal                                     |
| shared-target-active        | test_program_veto_across_profiles                                | Scripted executable, native A6 in test_a_real_program_is_seen_until_it_ends |
| build-starts-after-planning | test_only_the_younger_unit_can_determine_recovery                | Late shared lease and occupied profile, real Cargo in 4.2.2                 |
| unknown-lock-protocol       | test_combined_matrix with unlisted protocol or unsupported guard | Disposable names and missing lock                                           |
| guard-state-unreadable      | test_only_the_younger_unit_can_determine_recovery                | Injected listing error                                                      |
| same-invocation-lock        | test_main_skips_cleanup_when_another_invocation_holds_the_lock   | Injected CLI lock, actual competing sweeps in 4.2.2                         |
| cancelled-batch             | test_interrupt_inside_remover                                    | Directed interrupts and native releases                                     |

Historical test sizes on `74ba10cbc888e786e94d95a1902c50fd2f4903f3` were 193,
234, 353 and 333 lines for mixed histories, policy, state and TTL. The pressure
fault module already uses 399 lines. The prior rehearsal reached 387 lines for
sequences and 348 for observers. Retain the 400-line limit and isolate helpers
by role. No additional runtime code, dependency, build lane or budget increase.
Keep the original 89 rows and the bounded forest sample unchanged. Add three
dry triples and two post-unlink controls as directed observations. Revisit the
counts and baseline at integration and retain earlier receipts.

## Existing seams and reuse policy

Use `Lab.command` from tests/test_mixed_policy.py, the private `History`
registry and independent usage streams from test_group_pressure_faults.py, and
the real state reader with `_seed` and `_check` from
test_mixed_pressure_state.py. This exercises the in-process CLI, invocation
lock and status 3. Do not drive one row with the older helper that runs an
extra preview. Record every consumed reading against the expected mount. Reuse
`write_unit`, `ORDER`, `states`, `_everything`, profile-guard races,
held-directory fixtures and attempt helpers. Pin timestamps after creation.
No-atime reads preserve judged file evidence.

No equivalent covering-array harness appeared in the predecessor tests or
scripts. Check again on the joined tree. Keep the generator, independent
checker, scoped test observers and serial pytest receipt under tests/. Document
scope and reuse in the developer guide, repository layout and verification
inventory. No new runtime library. Keep modules below 400 lines. Split existing
helper refactors into separate atomic checkpoints. Capture the original freeze
result once, with no replay for instrumentation.

## Proof sketch and acceptance boundary

For factors i and j, a legal pair is one admitting at least one complete,
contract-consistent scenario. Coverage of that pair requires an executed
passing row with both values established by independent observations. A planned
fault after an earlier veto is an unobserved event. Record the available inputs
and the reached execution stage separately. 'Not reached' may corroborate a
negative assertion but cannot satisfy a live guard or reread requirement.
Publish the raw product, feasible pairs, exclusions by reason, witnessed pairs
and missing pairs separately for the input and execution projections. No
percentage can conceal a missing required pair.

Let W be the original whole selections and G the frozen group records. For
every g in G its target and all its modelled member paths are outside every
selected whole subtree. No group shares a withheld reclaim unit in the same
filesystem plan. Every actual group disposition corresponds to one fixed slot,
with no duplication of (canonical target, profile, layout, hash). A veto can
only shrink the set of attempted removals. Invalidating a parent never grows G.
For actual complete groups check the entire expected closure including owned
empty directories. For failures check the confirmed prefix and the actual
surviving complement. Whole removals use the whole-target oracle, including any
documented holding path on failure. A hard-linked retained alias can lose a
link but must retain bytes and identity. No predicted size demonstrates
recovery.

For preview require no payload mutation, no state save, no deletion calls, no
exclusive group claims and no new artefact events. An invocation lock or
explicitly documented diagnostic work is a different boundary. Compare
fingerprint times and owned directory mtimes. Require dry target counts to
remain planned target counts. Do not require identical actual completion after
a guard refusal, a time budget stop or measured recovery.

## M1. Define and independently qualify the matrix

Use a versioned factor description, deterministic row IDs and named
constraints. Use the following baseline. Keep prior and selected mode separate
so every legal pair is required. Record the reading that realizes each
selection using design §5's table, independently of production helpers.

| Factor                | Values                                                       |
| --------------------- | ------------------------------------------------------------ |
| Prior mode            | absent, normal, pressure, critical                           |
| Measured selection    | normal, pressure, critical                                   |
| Whole TTL             | default, custom with visibly different cutoffs               |
| Artefact TTL          | default 2d, explicit 1d, file 3d, CLI 7d overriding the file |
| Whole activity        | strictly stale, exactly at cutoff, recent                    |
| Group evidence        | older, equal, recent, future, unavailable                    |
| Ownership             | free, active, uncertain                                      |
| Layout                | legacy, per-unit                                             |
| Access policy         | strict, coalesced, disabled, unavailable                     |
| Planning lease        | free, held, unknown                                          |
| Planning protocol     | required present, required absent, unlisted                  |
| Invocation            | dry, opt-in real                                             |
| Outer execution claim | acquired, busy, unknown                                      |
| Inner guard result    | acquired, busy, unsupported, unknown                         |
| Removal result        | success, refusal after entry, confirmed partial failure      |
| Usage                 | known throughout, initial unavailable, reread unavailable    |

Use separate directed rows for conditional locks absent and present, late
creation, mode hysteresis equality, rollback, malformed settings, active writer
arrival, replacement and cancellation. Cover both TTL sources with the
precedence controls from 4.1.2. Additional values are allowed only with
acceptance witnesses. Never silently collapse active and uncertain, or held and
unknown.

With the 16 axes above the raw product is 67,184,640 assignments and there are
1,214 two-axis level pairs across 120 pairs of axes. These are arithmetic
inputs before constraints. They are not observed coverage. Keep a revised count
with any change to the level lists.

The rehearsal has 12 setup axes. Remove mode, usage and the three late stages,
then add known or unavailable initial usage. All 622 setup pairs were observed
from 414,720 possible inputs. A configured script for an unreached port earns
setup credit only. Observe file and CLI precedence from both actual inputs and
separately resolved settings. Label real lease inspection, explicitly injected
answers and stat-derived evidence.

Of the 1,214 raw execution pairs, 991 were reached and 223 excluded under one
whole sentinel and one retained group per filesystem. A total of 299 had one
witness. Five exclusions combine a refused late claim or guard with a lost
reread. Require a separate two-unit witness for each. The younger unit owns the
reread and earns no credit for the older subject. Thirty-seven outer claims
yielded 29 acquisitions and 14 acquired guards. Removal outcomes included four
successes, four first-unlink failures and six partial failures. Eleven lost
rereads followed a whole operation and four followed a group. Recalculate every
figure on the integrated suite.

Generate in stages to avoid enormous Cartesian materialization. A single
manifest can have base inputs and nullable observations for later stages. For
each pair start with the two requested levels and complete the rest using
independently documented feasible defaults. A deterministic bounded search with
early constraint checks can find witnesses. Prefer a greedy reuse of rows
covering multiple outstanding pairs with lexical tie breaks. Deduplicate
identical rows and order by a stable identifier. Do not let a timeout imply
impossibility. If a row cannot be produced require a named contract exclusion
or fail. No random sampling in place of coverage.

The checker must enumerate the requested axes and raw pairs independently of
the chosen rows. Give it a small explicit table of impossible classes and
rationale from the design, with reviewed witness completions for every
remaining pair. Check the generator against exhaustive enumeration on a tiny
reduced model. Neither the selected rows nor the cleaner's output may define
its own denominator. Check duplicate IDs, duplicate assignments, unknown
fields, dropped levels, stale schema and missing observation keys. Store a
compact manifest and a reviewed coverage receipt under docs/design, with the
source/contract digest, command, stable row IDs, counts by factor pair,
directed IDs, exclusions and execution status. Keep long traces and raw logs in
leased scratch. Independent check on exact observed rows must fail if one
unique witness disappears.

### Constraints used for coverage

- Keep independent whole-only and retained-group sentinel targets in
  separate units on the same filesystem where needed to cross a whole activity
  level with a real downstream group. Label which target each factor describes.
  In a same-target scenario whole selection suppresses every group. Whole
  removal may proceed even when partial layout or access evidence is
  unsupported. Assert that separately.
- A dry run can observe planning evidence but cannot reach a mutation-time
  claim, inner guard, removal or post-mutation usage read. Missing initial
  usage yields no measured selection, groups, or acquisition. A persisted
  fallback mode in diagnostics cannot count as a measured selection. Cross
  initial loss with every prior mode and both invocation kinds.
- Use an actual query trace for each observation. No executable group
  under a planning veto, failed initial inspection, recent or unknown age,
  disabled access evidence, missing required lock, unlisted protocol, withheld
  unit or run cap. A pre-existing absent required lock prevents planning.
  Exercise unsupported inner acquisition separately by changing the lock after
  freeze. A successful free probe never earns acquired guard coverage.
- A refused outer claim cannot exercise the inner guard. A refused guard
  cannot exercise removal. The integrated plan supersedes the original
  pressure-only reread rule. An entered group remover can lose a reread in any
  mode. A real whole attempt can supply such a reread even if all groups are
  protected. Label the source of that failure. For a pair involving a reached
  group and failed group reread require a group attempt on that same row.
  Normal whole-target attempts have no reread. Classify each loss by observing
  its position relative to actual operation entry. Inferring it from the row
  label can hide a premature reread.
- Preserve ordinary fixed selection, cap and unit order. A completed whole
  operation intended to precede a group must leave usage actionable. Use an
  equality reading deliberately. A recovered or failed whole may suppress every
  group and earns no inner execution credit.
- A single unit cannot have both an active owner and an independently
  witnessed successful removal. Keep the unit-level pair impossible and add a
  separate cross-unit positive. Never transfer evidence from a sibling to
  satisfy the vetoed unit's factor. Document any cell whose factor is physical
  setup only and report reached outcomes separately.

Negative controls must drop one unique pair, omit an entire factor, repeat an
ID, swap a recorded level, count an uncalled guard and label a skipped row
passed. Each defect must fail for its intended reason. The rehearsal
independently enumerated 24,576 reduced assignments and found 296 feasible
pairs. Compare those exact sets as well as counts. Review each exclusion
against the actual ordering and design. Sharing axis names is acceptable. Keep
the checker independent of the projector, generator and cleaner. Read actual
status at the CLI boundary. The scratch receipt copied the expected status
after an equality check in Lab.command. Preserve that assertion and retain a
direct observation in the final receipt. Validate the observed prefixes, reads,
warnings and mode transitions before summary publication. Include a
guard-dispatch count, since repeated observations of the same level can hide
additional claims. Verify that a failed fixture setup, early skip or filtered
pytest run on any host, including an unsupported one, cannot produce a complete
receipt. Keep unbounded input logs out of source.

## M2. Execute each feasible row and directed sequence

Use pytest on disposable labelled targets. Build the expected sets from fixture
ingredients before the cleaner runs. Reuse the 4.1.2 independent prior-state
examples and whole cutoff comparisons. Include checkable fingerprint children
and owned-directory times. Compare target tuple, selected mode, both
thresholds, planning refusals, terminal disposition sequence, exact attempts
and confirmed member paths, affected targets, warnings, state and status. Count
reads and lease boundaries as well as files. Test both planning and rejection
paths with an untouched outside sentinel. Assert conditional lock and writer
protection even in critical mode. Unreadable or unsupported evidence cannot be
treated as a successful comparison with the upstream cleaner.

Instrument usage, ownership, mount classification and faults via existing
ports. In simulation record requested and observed atime separately. The
production attempt rechecks its own mount after planning. A synthetic planning
classifier alone cannot establish the mutation-time answer. Keep a positive
native control with no overridden guards or remover. Synthetic strict/coalesced
results never certify native mount semantics. Use CmdMox for command
boundaries, real OS locks for exclusion and the 3.2.3 pinned installed/rebuild
receipt for the actual Cargo layout. Use one serial pytest run for the
deterministic execution coverage receipt. Do not let parallel worker state,
collection-only or a smoke subset generate a passing full manifest. If output
is produced by a dedicated opt-in lane, make the default suite still verify the
static contract and directed rows.

The first rehearsal published from the last pytest hook. A later hook could
still fail the process. A second control showed that a failed unlink after
publication could leave a misleading receipt. Use a fresh exclusive directory.
Stage pending evidence after complete passing setup, call and teardown for
every expected ID. Publish with one final exclusive hard link only after a
successful process exit. Keep the pending link in leased storage. Never consume
that name as a completed receipt. Check the final pytest process exit
independently. Require trusted plugins, no optimization, no retries, no
deselection and a stable before/after source fingerprint. Refuse reused
directories, zero tests, xdist and collection-only. Check exact test module
paths as well as row names, levels and observation keys. Include harness and
fixture digests, runtime and tests trees, selected interpreter, platform,
explicit command and exit. A stored manifest cannot certify itself. Keep
mutable logs and failed attempts in leased scratch. Retain a bounded reviewed
summary in docs/design with the successful command, digests and denominators.

Run named pytest-bdd scenarios across both layouts when applicable, using the
existing command boundary to avoid a second test scheduler.

1. **Critical and a new writer.** Freeze a retained mixed plan at 97.
   Introduce the writer before acquisition, then in a separate case after the
   outer claim but before the inner check. A real held shared lease or profile
   lock prevents mutation. Preserve an unknown inspection too. A different unit
   must still reclaim a known old group and recover at 89. Release all planted
   holders and exercise the protected row positively on an independent run.
   Include a running executable veto across profiles. The rehearsal crossed
   five late refusals with loss and recovery in a legacy fixture. Repeat
   applicable interleavings on the per-unit layout. Test the absent conditional
   lock and introduction while held separately.
2. **Partial failure reaches recovery.** Enter removal under both guards,
   unlink one known output, fail before fingerprint deletion and read 74 from
   82. The failed group has one confirmed path. An otherwise eligible later
   profile and another unit stay intact without a new lease. Require recovered
   status 0 and an operation warning. Replay from a fresh fixture with 75 and
   another reading to prove continuation, then with a lost reading to prove
   unresolved status 3. A second filesystem still works.
3. **Invalidated parent.** Select a whole target containing old groups and
   give its wider reclaim unit a retained sibling. Change activity or replace
   the parent before revalidation. Check no replacement loss, no release of
   descendants into G, no fallback claim on the sibling, and real independent
   progress. Compare the dry plan and terminal effects. Reuse the existing
   combined_reclamation scenario in the pressure and critical variants.
4. **Guard and interruption.** Cover late conditional lock creation,
   a required lock lost or replaced after planning, a changed manifest, a
   hard-link change and a new atime or mtime under the guard. Inject
   cancellation before and after the first confirmed unlink. Check release by
   reacquiring the registry and every required lock, propagate the original
   exception, and report the known prefix only. Keep one positive control per
   fault family. Trace the seven concurrency cases to actual directed or
   earlier tests. A synthetic writer cannot substitute for a real queued Cargo
   or Buildlimits participant in 4.2.2.

Seed a guard bypass on a disposable mutant, restore a descendant plan, reorder
fingerprint removal, charge a refused attempt or count an unconfirmed member.
Require precise failures, with no actual process or tree outside the disposable
ownership boundary exposed to a mutant. Where a harmful mutation could escape
that boundary, mutate the recorded input or oracle fixture instead and state
that limitation.

## M3. Generated safety and evidence reconciliation

The scratch property paired eight bounded deterministic examples and two
explicit controls, using two fresh forests and four commands per example. Only
the positive used the original classifier at attempt time. The other injected
disabled access after preview. Strengthen this by comparing each mutating
command's own frozen identities before drawing the monotonic conclusion.
Compare relative targets, profile, layout, hash and closure. Do not infer fixed
selection from a previous dry run. Include partial failure in the generated
domain or document its separate directed proof.

Add bounded Hypothesis tests over fresh private trees. Generate a small forest
of related and unrelated target paths, component-prefix lookalikes, nested and
shared reclaim units, legacy and per-unit groups with repeated hashes across
layouts or profiles, unknown roots, hard-link aliases and changes after
preview. Use an independent path-component oracle and a fixture-provided
manifest. Every removed path must be owned by an executed operation and no
group may lie under an originally selected whole target. Compare final
filesystem evidence against the exact allowed complement, including partial
failures, source sentinel, unknown siblings and final outputs. Test that
strengthening a veto cannot grant deletion in that unit. Hold the rest of the
frozen plan fixed for that implication. A globally displaced budget candidate
could otherwise make a naive monotone claim false. Keep examples bounded and
deterministic, preserve shrunk regressions and list the domains in
docs/verification-inventory.md.

Reconcile the final recorded pair denominator and witness IDs with the actual
candidate. Review full evidence for the installed wheel, native lock/removal
witnesses, mount matrix and recovery reruns. Do not claim a wheel was tested
through checkout-only fault injection. No requirement to run every synthetic
pair through a real installed mutation follows from the roadmap. A host-only
observation needs its own actual receipt. If code changes after a
qualification, record the exact diff and rerun affected lanes before marking
the task complete.

## Execution, gates and recovery

Use an isolated worktree and the existing managed Python environment. Capture
source and working-tree fingerprints before and after the lane. Set `evidence`
to a fresh directory under the current leased task. Give each pytest command a
private approved basetemp. Use the reserved two-worker capacity only for
ordinary gates. The receipt is single-process. Adapt test names, full node IDs
and plugin path to the final tracked integration. Generate the context file
before running the serial lane. Record the Git head, dirty state, source and
test trees, command, runner scripts, platform, mount and admission scope as in
the scratch wrapper. Bind its SHA-256 to the receipt. Compare context again
after the run and verify process exit independently. Recheck receipt controls
against the final plugin revision.

```sh
git status --short --branch
git rev-parse HEAD HEAD:rust_cleanup HEAD:tests
make build
.venv/bin/python -m pytest -n0 -q tests/test_matrix_contract.py tests/test_mixed_policy.py
.venv/bin/python -m pytest -n0 -q tests/test_mixed_ttl.py tests/test_mixed_pressure_state.py tests/test_mixed_histories.py
.venv/bin/python -m pytest -n0 -q tests/test_profile_guard_races.py tests/test_group_pressure_faults.py
.venv/bin/python -m pytest -n0 -q tests/test_combined_reclamation.py tests/test_group_survival_properties.py
export MATRIX_SOURCE="${evidence:?}/context"
test -s "$MATRIX_SOURCE"
export MATRIX_OUTPUT="${evidence:?}/result"
make verify-matrix-controls
make verify-matrix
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

Run the exact 3.2.3 installed commands under its controlled admission when
requalification is needed. Record CPU, elapsed time, memory, worker count,
space and teardown. Pilot small rows before setting a resource budget. Use
scoped code-health review and applicable Act, mutation, package and native
gates. Missing tools, unexecuted tests and skipped checks are blocked evidence.
No new symbolic proof harness is justified for a finite coverage checker. Use
the existing predicate qualification and record bounds and limitations.

At each milestone preserve the exact manifest and attempt logs, report failed
rows with stable IDs and maintain a named regression for any new defect. A
timed-out or interrupted run has no complete coverage receipt. Discard
incomplete aggregate output, retain its raw evidence and rerun in new
disposable trees. Never retry destructive work to infer outcomes. Restore the
prior reviewed test checkpoint if harness changes are unsafe. Keep rollback
explicit through --no-artefacts or enabled = false.

## Second rehearsal receipt, 28 December 2026

After the review revision the same clean checkout passed 127 serial cases in
17.20 seconds, including the eight additional cases described above. The schema
2 receipt has digest
`2fea91d2f4a2adcec5f69b12e0482e36dc106d6e4122c227f02931cfa9021ca6`. It binds an
unchanged adjacent context and 127 reports per phase. The independent histories
admitted exactly the 991 same-subject pairs. All eight initial-loss triples
were witnessed. The two added after-unlink interruptions each confirmed a
one-member prefix. Both forest commands were compared on their actual frozen
selections. Serial controls used synthetic reports inside this process. Re-run
external process controls on the joined candidate. No predecessor integration
or host acceptance follows. The one private test directory was removed after
recording the exit.

## External controls and final rehearsal

The revised transfer on #133 used Python 3.14.10. All 27 process controls, 127
matrix and directed cases and 16 contract, inventory and documentation checks
passed. An injected early zero exit failed the Make transaction. The formatted
receipt digest was
`b46d3641aa2040ed81a0243cd25ff7d9246e8ee73324c5a52e7348d908f32f62`. This was a
scratch rehearsal. Repeat on the joined source using the project runner.
Validate the property inventory against its current count before adding the
generated forest comparison.

## Integrated review and required revisions

Two independent reviewers found that a flat list of pressure readings can miss
a premature read. Require one ordered timeline containing actual whole and
group attempts, mount, subject, confirmed losses and returns as well as usage
calls. Check the actual predecessor of a failed reread. A control that moves a
reread ahead of its removal must fail even when final status and measured
values agree. Limit the observer to these tests. It must delegate to the real
attempt paths and leave every guard in place.

The original outside file is inside the scan scope. Add an independently
eligible sibling beyond every selected root, pin its names, identity, contents
and times, and test a deliberately widened scope. Keep both the inside and
outside controls. Extend the late-refusal and partial histories to both
layouts. After releasing a temporary restraint, repeat the formerly protected
case and require a real positive control. Recalculate the exact node manifest
and report denominators after the additions. An injected classifier or writer
cannot establish real mount, lock or writer acceptance. Require the actual
installed and native witnesses separately.

Reject an existing receipt directory or dangling link before launching pytest.
A previous failed run can leave pending evidence, and a version query can exit
successfully before plugin configuration. Test exactly that sequence at the
Make boundary. Neither the earlier pending bytes nor the final path may change.
Exercise an mtime-only disturbance and observe both leases at the revalidation
callback. Include an explicit critical invalidated-parent example, with the
expected refusal reason per fault.

When integrating #125, qualify the pending custody fence at planning and late
refusal. Explicitly map the new lease state in the wider veto and the batch.
Clearing a fence cannot expand a frozen plan. Require an affected sibling and a
reclaimable independent unit. Update the finite matrix and count at that join
before running 4.2.2. The present base does not expose that state.

## Progress and decision log

- [x] Surveyed roadmap, accepted design, contract cases and 4.1.1 review.
- [x] Review scratch evidence and identify uncovered combinations.
- [x] Receive independent review of the integrated exclusions and consent.
- [ ] Reconcile both integrated prerequisites and qualify the actual base.
- [x] M1. Review constraints and independently verify coverage accounting.
- [x] M2. Execute the full interaction suite and directed witnesses.
- [ ] M3. Prove generated scope checks and reconcile candidate receipts.
- [ ] Record gates, PR base and exact head, reviews and 4.2.2 handoff.

The main design risk is a green pairwise report based on unused settings. Keep
witnesses tied to the observed stage and the same named subject. A second risk
is unlimited product expansion. Construct constrained rows from pair
completions and validate the independent finite denominator.

## Outcomes and retrospective

The [first integrated receipt](../design/combined-matrix-2026-12-28.md) records
622 setup and 991 execution pairs, 53 directed cases and 29 process controls.
The two-worker failure led to a serial-only report payload. The direct
refusal-channel import keeps the existing lease test visible to the pinned
analyser when pytest adds its required report parameter. The integrated
predecessor, native evidence and custody join still require reconciliation
before closure.

### Forward carry of installed qualification

The 28 December carry of #134 at `698f2b45` includes the source and installed
Cargo receipts and the quoted UV header verifier. Its first full test run
passed 3,620 cases and skipped 808, but failed the legacy directory refusal
assertion on the session's strict-atime temporary filesystem. Adopt the already
reviewed test-only correction from #136 at `854e88a4`: independently assert
structural refusal from the held listing, while accepting that an earlier
manifest comparison can conservatively report changed evidence after a
directory listing renews access time. This preserves the structural negative
control and changes no production predicate. Repeat all eight gates before
pushing the carry. Keep installed systemd and concurrent-Cargo evidence open.
