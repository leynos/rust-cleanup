# Simplify generated baseline oracles (1.3.3, 1.3.4, 1.3.5)

## Purpose and accepted scope

Refactor the inherited generated-test oracles on #114 at
`e66fd3910074bc60c924b91fbb99b1c890362c27` without changing their assertions,
strategies, bounds or independent expected behaviour. The adoption into #125
exposed five CodeScene failures. Keep this atomic refactor separate from the
custody repair. Original #114 remains unchanged; #125 will adopt this successor
only after its own qualification. No cleanup runtime or product policy changes.

The numbered baseline tasks are already marked complete on this producer. Their
implementations remain the subject of this maintenance slice; their completion
marks are not permission to weaken coverage or expected results. The combined
successor must reconcile the generated inventory separately.

## Progress

- [x] Freeze the current producer and reproduce the CodeScene findings.
- [x] Commit this planning checkpoint after documentation gates (`b0302a9b`).
- [x] Challenge the bounded refactor and preserve independent oracle semantics.
- [x] M1. Refactor and qualify all five affected test modules.
- [x] Reconcile the exact PR head, assessments, CI and formal review state
  (1 January 2027; see the final reconciliation).
- [ ] Obtain formal approval of the final head.

## Evidence and bounded ownership

The staged adoption reports these findings:

- tests/history_rules.py: classes has complexity 16, `_carry_out` 11 and
  `_account` 9; module mean 6.58. The file is already 398 lines.
- tests/test_sweep_histories.py: `_Histories._history_classes` has complexity
  10.
- tests/test_sweep_isolation_properties.py: the isolation property has
  complexity 9.
- tests/test_scan_root_properties.py: selection accounting has complexity 15.
- tests/test_config_properties.py: `_assemble` has two nested conditional
  blocks.

Own exactly these modules, any coherent test-only helpers extracted from them,
and the documentation of that reuse. Preserve all prior test data, negative
controls and named regressions. Import-only duplication may use an existing
considered exception after checking the actual matching regions. Behavioural
logic must be factored, not suppressed.

## Proof sketch and review challenge

The old and new oracles receive the same generated facts and must report the
same outcomes, accounting errors and coverage labels. Keep three boundaries:
production decisions, independent expected decisions, and observations of what
actually occurred. Never call a production retention or pressure predicate to
replace an independent expected rule. Never derive expected coverage labels
from the new observer's own output.

Extract coherent responsibilities: recovery stop classification, per-filesystem
accounting and observed-history labels. Keep planning, attempt and outcome
rules explicit. Root selection still preserves first-declared order, accounts
for every duplicate/nested declaration and checks fixed-point and CLI parity.
Config construction still represents each source layer independently; preserve
its exact text and override precedence. Isolation still compares a joint sweep
with independent sweeps and retains its original event labels.

Challenge whether any helper changes evaluation order, loses an assertion,
derives its oracle from production, turns an event label into a vacuous test,
or introduces another filesystem traversal. Check exception and mutation
behaviour before treating a function as pure. Further agent launches remain
suspended under the user's instruction to avoid the unsupported warning; record
the available independent review and outstanding limitations honestly.

## Implementation and acceptance

Commit the planning checkpoint first. Preserve the exact original modules in
leased scratch for a bounded differential qualification; do not commit a second
implementation. Use structural comparison of old/new pure classifier and
accounting results on records produced by the existing property suites. For
mutating model functions compare separately copied model state, after
confirming they do not operate on the real filesystem. Compare config outputs
structurally and retain exact TOML text. Count comparisons and require every
selected wrapper to run. Seed one changed result to prove the comparator
rejects it.

Run the four original property suites, their named examples and coverage-floor
checks before and after refactoring. Their Hypothesis strategy bounds and event
vocabulary remain unchanged. Preserve shrunk counterexamples as named tests if
one exposes a real semantic difference. A timeout, empty comparison count or
unexecuted path is blocked evidence, not a proof.

### Plan revision 2: independent challenge

CodeRabbit response `8151035970` examined the frozen files and requested these
qualification refinements. This is planning scrutiny, not implementation
acceptance. Include the shared consumer `test_sweep_interruptions.py` before
and after: preserve its eight rounds of 200 examples and the history suite's 18
rounds of 50 histories with 20 steps.

Compare read-only rule wrappers `_lease_reason`, `_at_planning`,
`_before_removal`, `_observed`, `_account`, `predict`, `judge`, `_late_class`
and `classes` on identical inputs. Compare `_plan`, `_attempt` and `_carry_out`
on separately copied outcomes, including return values, entire resulting state
and exceptions. Classification methods `_history_classes` and `_latch_classes`
need separate copies of `first_seen`, `kept` and `unread`; preserve the unread
pop/update even after an unavailable first reading.

Record comparisons per wrapper and meaningful branch. Include malformed copied
accounting records with changed removals, failures, duplicates and counters.
Plant changed results through the actual comparison path for each distinct
result shape. Keep these bounded observations separate from the original
assertions and coverage floors.

Check reason precedence, unavailable readings, strict watermark equality,
rereads after successful and failed attempts, protected targets without
rereads, normal mode, remaining order, saved mode and dry runs. Compare labels
on the same recorded observations, including failed first readings and rereads,
recovery after failure and recovery with candidates remaining.

Capture configuration settings before `_assemble`, preserving exact TOML and
table order for all four sources. Capture root declarations, canonical names
and selections without another scan: retain order, multiplicity, containment,
fixed points, explicit parity and both 100-example bounds. For isolation retain
the joint-before-individual order, every `_Seen` field, three event labels,
named example and 30-example bound. Differential agreement is bounded evidence;
it does not establish a theorem over arbitrary filesystem histories.

Keep all code files below 400 lines. Document extracted helpers in the
developer guide and repository layout. Run staged CodeScene and every ordinary
gate in order: formatting, check-fmt, typecheck, lint, test with two workers,
audit, markdownlint/spelling and Nixie. No native Cargo, user manager, live
agent target or managed resource pool is involved in this slice.

## Recovery and review

### Plan revision 3: qualify the second root property

Responses `8151964071` and `8152022303` found no inspected source defect but
could not establish a separate differential comparison for the descendant
extension property. The original comparison covered its ordinary test run, not
a replay of its original assertion and event. Extend the harness to capture
that property's existing before/after selections, replay its original assertion
and event without another selection, and record counts separately for both root
properties. Force the extracted deep-nesting predicate false and require both
property comparisons to fail through their ordinary paths.

Publish the bounded comparison harness and final log excerpt in the assessment
conversation, with their digests, so the reviewer can inspect imports, copied
state, exception comparison, source stability and negative controls. Keep the
reference implementation in leased scratch, pinned to the original Git tree.
Add focused named controls for strict watermark equality/unavailable precedence
and duplicate ending multiplicity; reuse the existing diagnostics fixture.
These preserve model safety boundaries rather than duplicate production rules.
Repeat the final differential qualification and all gates before the repair
milestone. Earlier differential evidence remains bounded to its actual scope.

The revised Python 3.14.10 run passes 22 tests with source digests unchanged.
It compares the selection property's original assertions/events 102 times and
the extension property's original assertion/events 101 times, including 53
descendant-event observations. Forcing the extracted deep-nesting predicate
false fails both original property comparison paths. Six strict recovery cases
and the duplicate-ending regression pass independently. All seven affected code
files score 10.0. The revised receipt records these counts and control digests.

### Implementation qualification, 28 December 2026

Extract recorded coverage labels into `history_labels.py`, retaining existing
consumer imports. Factor actual accounting projections and interruption
application without importing a production decision. Separate local root event
classification and deep containment, configuration file construction, and
isolation event reporting. All six affected code files score 10.0 in CodeScene.
The 15 original assertions are structurally unchanged across the extraction;
this is a guard against lost assertions, not a semantic proof.

The five original suites pass 15 tests. The final bounded differential run on
Python 3.14.10 also passes all 15, checks source digests before and after, and
compares every named wrapper, including late-change labels. It compares whole
post-call state for mutators and stateful classifiers, exact TOML, original
root assertions and event sequences, and isolation event sequences on the
existing observations. It makes no additional sweep or root traversal.

The [receipt](../design/property-oracle-equivalence-2026-12-28.json) records
per-wrapper and branch counts. Directed cases cover unavailable first usage,
strict equality and lease reason precedence. Malformed copied records compare
changed removals, failures, duplicate endings and counters. Each comparison
requires matching, non-empty errors; it does not independently assert each
intended diagnostic. Changed results of seven shapes are rejected by the same
comparison assertion. The initial baseline used Python 3.15; it is
supplementary. One failed harness extraction and intermediate comparisons are
excluded from final qualification. Full repository gates remain required before
the implementation milestone push.

All eight repository gates passed: 2,135 tests, 544 explicit optional/native
skips and five snapshots. The initial repeated-field duplication allowance
became unmatched after factoring and is removed. Repeat the gates on that final
configuration. Sharing the expected and production outcome classes would couple
the model to its subject; no behavioural logic is suppressed.

Use the repository scratch sidecar with renewable expiry for reference modules,
comparison logs and recovery patches. Keep build/tool caches in this worktree.
Close only owned fixture handles and restore temporary adapters in their owning
context. Retain ambiguous failures for inspection. Never delete another agent's
scratch or rewrite an original branch.

The dependent draft targets original #114 until it merges. Include the plan,
exact reference head, equivalence evidence and remaining limits. Push every
checkpoint immediately with its marker; the completed M1 commit runs CI. No
roadmap completion, default change, release publication or deployment is added
by this maintenance work.

The final comparator tags dataclass/enum schemas and distinct container kinds
within the frozen reference versions. It compares structural model values, not
arbitrary class implementations or exact scalar type identities. Five planted
type substitutions that the prior normalizer collapsed now fail the same
comparison assertion. The final bounded run passes 22 tests. Shared model
helpers remain explicit assumptions, and ordinary exception comparison does not
establish behaviour for arbitrary invalid types or cancellation.

On 28 December the repaired source passed all eight gates: 2,142 tests, 544
explicit optional/native skips and five snapshots. The added module
documentation names the coverage-floor consumers and independence boundary.
Only receipt/progress documentation changed after that complete source run;
repeat its documentation gates before the milestone push.

### Revision 4: state the scalar comparison limit

Response `8153183304` confirmed the root repair and source/test preservation
but correctly rejected the claim that normalization ignores only module
aliases. The unchanged harness follows Python equality for numeric scalars and
mapping keys: `True`/`1` and `1`/`1.0` can compare equal. Dictionary iteration
order is also not a compared contract. Record those observations as limits, not
successful type qualification. Keep ordered sequences and exact rendered TOML
in the compared contract. The five type-substitution controls cover only their
named container/schema distinctions.

Narrow the supplementary qualification claim to bounded structural value
equivalence. Do not weaken any original assertion, strategy, coverage floor or
production contract. The unchanged scalar-producing source expressions remain
subject to inspection, and ordinary type/schema gates remain required. In
particular, `test_telemetry_properties.py` independently rejects boolean
counters and non-boolean dry-run values. This refactor comparison does not
replace those production-facing tests or claim a universal type theorem.

### Revision 5: distinguish mutation counts from diagnostic coverage

Responses `8154019155` and `8154077769` found no source defect, but the
comparison counts do not independently establish each intended diagnostic.
Retain them as counts of matching, non-empty error comparisons after four named
mutations. Do not claim per-diagnostic coverage from these counts. No harness,
source assertion, input strategy or original type check changes.

## Restack on the published predecessor

The seven commits of this slice were replayed unchanged from e66fd391 onto #114
at 6f69d580. The receipt names e66fd391 as its reference, which the published
predecessor no longer contains. Its five reference digests match the same files
at 6f69d580, and its seven source digests match this branch, so the recorded
comparison still describes these sources.

The slice was then replayed onto #114 at 86f78d31, which sits on newer main.
One conflict, in the repository layout, kept both additions. No source that the
receipt digests changed in that replay.

The slice was replayed once more, onto the squash of #114. Six of the receipt's
seven source digests still match this branch. `tests/test_config_properties.py`
does not, because main added day-unit and artefact-setting properties to it.
This slice's change there is unchanged, and the body of `_assemble`, the
function it compares in that file, is the one the comparison ran against apart
from the line building its expected values, which now has a wider annotation.

The published comparison was then run again for that file alone, unchanged,
against the same reference. The receipt records it under `later_runs`, apart
from the earlier counts: 103 `_assemble` comparisons agreed, 45 of them on
inputs with a day-unit duration, and a planted shadowing fault failed the
comparison. It does not compare the artefact layers, which this slice did not
refactor.

## Final reconciliation, 1 January 2027

At ad207248, on main at 45644c5e:

- the local format, lint, type, audit, Markdown and diagram gates passed, and
  the suite passed with 2,615 tests and 515 skips, with a 180-second limit on
  each test because the host was heavily loaded;
- the `lint-test` and `act-validation` checks passed;
- assessment 8282304764 found no confirmed implementation defect, and asked for
  the receipt to be rerun or limited and for this reconciliation;
- the formal approval given at 4b0951a6 was dismissed by the later push, so
  this head has none.

These results belong to ad207248. The commit that records them changes only the
receipt and this plan.
