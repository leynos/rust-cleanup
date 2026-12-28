# Report group and member outcomes without changing target counts (3.2.2)

Reviewed 28 December 2026 against #130 at
`a04964311bcde11eb7338942360f41fde8f0bd5b`. The existing fixed sequence and
batch refusals supply all the inputs. No reporting milestone changes the
slow-group policy under discussion in 3.2.1. Reconcile that decision before
closing this dependency or enabling combined operation by default.

## Purpose and contractual basis

Roadmap 3.2.2 depends on 3.2.1. An operator can tell how many whole targets
were removed, how many retained groups were eligible, what completed or failed,
how many member paths went and which groups were protected. An interrupted or
partial run cannot claim a complete group, a measured byte saving or an
unattempted removal. Existing callers that unpack two integers continue to see
target directories only.

Read design §§7.3, 11.5, 11.8, 11.9 and 12.4, ADR 001 as amended, ADRs 002–005,
the 1.1.2 disposition contract, 2.2.2 preview contract and 3.2.1 execution
plan. Use the existing emitter, target receipts, human renderer, status
precedence and event privacy boundary. ADR 003 makes the exporter a consumer of
the journal vocabulary. The additive operations come from design §11.8, never
from a second instrumentation path.

No change to candidate eligibility, root selection, mutation, time or usage
checks, hold boundaries, retry policy, command defaults, target receipts, state
schema, pressure recovery, external runtime dependencies or deployment. The
package and Cargo qualification lane is 3.2.3. The recovery extension is 4.1.1.
No policy decision is needed for this slice.

## Context, findings and reuse

- `PreviewPlanner.freeze` returns a FixedSelection after GroupBudget.finish.
  It contains the one ArtefactPreview, plans, original candidates, unit map and
  invocation. The projection retains planned GroupDisposition records and
  compact preserved counts by reason, skipped_entries, unexamined counts,
  estimated_bytes, disabled_mounts and judged_at. There are deliberately no
  per-group objects for the uncapped population already preserved.
- `_CleanupSweep._process_targets` currently assigns the preview only in dry
  mode. A real run constructs `GroupExecution` and the final CleanupOutcome
  copies only its records. Thus all planning refusals and unknown inventory
  counts disappear from real results. A run with no attempts can look clean.
  The normal-mode gate in `GroupExecution.reclaim` also skips pressure and
  critical plans. A raw count of all frozen positions overstates dispatchable
  groups in that mixed-mode case.
- `group_batch.run_batch` binds an outer lease, preserves stopped followers
  with a reason, and records the withheld suffix after releasing the lease.
  `group_attempt.attempt_group` owns the callback on attempts, even on a
  propagating exception where a record is possible. `GroupExecution.record`
  appends before rereading usage. Obtain reporting from that one stream.
  Duplicating it from the return value would count attempts twice. Do not emit,
  format member names or perform I/O inside the callback or either guard.
  Complete the existing usage reread before reporting results.
- `artefact_contracts.GroupCounts.from_dispositions` already rejects duplicate
  (target, profile, layout, hash) identities, counts actual member paths and
  distinct affected targets. It counts PLANNED only as a state. Never
  concatenate planned and terminal sequences. `GroupDisposition` allows a
  FAILED record with or without a reason. A refusal before removal can be
  PRESERVED with REMOVAL_FAILED. Do not infer the state from its reason.
- `CleanupOutcome.artefacts` is dry-run only. Keep `group_records` for
  execution. Leave scanned, deleted, `__iter__`, planned_deletions,
  protected_targets, protection_reasons and FilesystemDiagnostics target-only.
  Preserve existing field order, constructor defaults and equality for legacy
  construction. The current `render_groups` reports len(records) as planned and
  omits member totals, affected targets, planning refusals and warnings.
- At survey time sweep.py had 399 lines, sweep_telemetry.py 398,
  observability.py 397, artefact_contracts.py 392 and artefact_preview.py
  373. `group_execution.py` had 72 lines, diagnostics.py 344 and
  render_artefacts.py 230. Keep every code file at most 400 lines. Do not grow
  the near-full modules by scattering counter logic among them.

## Decisions and proof sketch

Let P be the ordered frozen positions. Let H be the histogram of old groups
preserved during planning. Its population is disjoint from P by construction.
Let N be those positions of P whose original filesystem plan can execute in
this milestone. In dry runs represent P as PLANNED. In real runs N is the
normal-mode subsequence. Report other positions as a separate number of
eligible groups outside this run's supported modes. They are not attempted or
completed and must not be silently recast as lease or inventory failures. After
4.1.1 this boundary changes to the accepted measured-recovery contract.

Let R be the terminal stream in execution order. On normal return R has the
same group identities, in the same order, as N. Each has exactly one of
COMPLETED, FAILED or PRESERVED. Each fixed slot is consumed once even when the
guard or outer lease refuses. On interruption only the known prefix can be
asserted. A completed member contributes one per removed directory entry,
including completed members of failed attempts. Count each touched target once.
Preserved and failed groups without removals affect no target. A hard-linked
pair contributes two member paths if both names went. Neither logical size nor
unlink count establishes freed storage.

Proposed result API, subject to final naming in 3.2.1:

- A small immutable `ArtefactReport` in a grouped reporting module, returned
  as an optional keyword-only field on CleanupOutcome. Use None for a disabled
  strategy or an invocation abandoned before selection. Dry and enabled-empty
  cases remain distinguishable. Reuse GroupCounts for terminal or dry-run state
  counts. Retain scalar `initially_planned`, `outside_mode`, `skipped_entries`,
  planning-preserved and unexamined histograms. Keep member detail in the
  existing records only. Projection can expose totals through properties,
  without duplicating path arrays or the whole selection.
- In preview, initially_planned is len(P), planned state count equals len(P),
  completed/failed/member paths are zero and affected targets are the distinct
  planned targets. In real runs initially_planned is len(N), terminal planned
  state count is zero, outside_mode is len(P) minus len(N). Real affected
  targets use the existing GroupCounts rule on R. Human text and counters
  should distinguish initial plan size from a remaining PLANNED state.
- Total preserved equals sum(H) plus count(PRESERVED in R), never plus
  unexamined targets, skipped entries, every member in a refusal or merely
  recent groups. Preserve planning and execution reason breakdowns separately.
  Retain disabled mount names only for the human report. Report logical byte
  estimates only when explicitly labelled as the plan's estimate, never as
  measured recovery. Keep estimates out of event fields.
- Example oracle: five positions in N, two COMPLETED on A with two and one
  paths, a FAILED removal on B with one path, two PRESERVED, three planning
  refusals, seven skipped entries and one unexamined target. Real totals are
  five initially planned, two completed, one failed, five preserved, four
  completed member paths and two affected retained targets. The sum of the
  terminal states is five. The preservation total includes three outside that
  sum. The independent target pair can still be (4, 1). Add another position on
  a critical filesystem to prove that the unsupported mode adds only to
  outside_mode.
- Compute from the existing fixed data and callback stream. Avoid another
  inventory, second budget finish, re-sorting, filesystem probes or a copy of
  all planned records on output. Prefer reusing the execution partition and one
  projection of each completed filesystem. Do not rescan an expanding list for
  every filesystem. Do not retain an unbounded identity set for discarded
  groups. Validate identity correspondence in tests, and never use a hash alone
  to join records.

## Review controls

Preserve the planning histograms before the fixed selection goes out of scope.
Render only when a report exists. An abandoned scan cannot imply a known zero
plan. Do not report the estimate for P as an estimate for N. Zero-progress
removal failure is PRESERVED. Its followers may copy the reason. Warn once
about that cause, without inflating failed attempts.

Exercise an interruption on a second filesystem after an earlier success. Its
span consumes only that filesystem's known prefix. Test a complete attempt
followed by lease release failure. Warnings, formatting and event sinks must
run outside both guards. An exception in a sink must never replace a primary
exception during unwinding. Compare event counts at one and 512 positions only
for the two new operations. Existing detector events can scale with fresh
inspections.

The normal watermark is absent. Leave measurement of attempts that reach the
removal port and preservation after lost usage to 4.1.1. Its partial failure
control needs a follower in a different profile to distinguish recovery from
the same-profile stop rule.

## Milestone 1. Library projections and accounting

Red first. Use the mixed fixture in test_combined_reclamation.py and a
handwritten stream with the oracle above. Demonstrate that the predecessor
drops H on a real run, that two failures in one target do not double-count it,
and that planned and terminal records cannot be reduced together. A missing
import alone is insufficient red evidence. Reuse the GroupCounts oracle in
tests/test_combined_properties.py and add a separate property over small
interleaved histories with independent set and list comprehensions. Exercise
identical hashes across both layouts and different profiles, duplicate terminal
identity rejection, no-output refusal, reasonless failure, empty enabled
invocation, no candidate, mixed modes, interrupted prefix, and legacy
construction and unpacking.

Implement the pure projection in rust_cleanup/artefact_reporting.py if the
final predecessor has no equivalent. This module owns projections used by
library, CLI and telemetry only. Document its reuse in the developers' guide
and repository layout. Let GroupExecution retain the small planning summary it
needs and expose the final projection alongside its existing records. Thread it
through _CleanupSweep without changing discovery, admission, single-inventory
or persistence order. Move any required pure orchestration refactor to a
separate atomic checkpoint. Use the existing recorded planning refusals, not a
fresh traversal of the tree after mutation.

Acceptance: a complete normal run conserves every position and the independent
oracle above. A preview has planned groups only. Disabled mode and every
existing target counter are unchanged. A summary with no actual groups still
distinguishes a protected or unreadable inventory from an empty one.

## Milestone 2. Human output and interrupted progress

Keep `render.render_outcome` and existing target lines. Extend
`render_artefacts.render_groups` to take the actual report and terminal
records. Reuse `PHRASES`, `_ranked`, `_group_path`, `_size` and `render.shown`.
Produce a short group summary followed by completed member paths and affected
retained targets. Separate planning refusals, execution refusals, failures,
unknown targets, skipped entries and unsupported modes. Do not display a second
dry-run forecast on a real run. Show members actually removed in verbose mode,
including confirmed partial progress. A failed operation leaves a warning on
stderr even with status 0. A preserved follower carrying the first failure's
reason is not a fresh failed operation. Prefer aggregate warnings per cause and
make a refusal before removal visible. Use the existing human escaping on each
path-bearing line for strict ASCII, undecodable bytes, control characters and
embedded newlines.

An interrupt escapes _process_filesystem before CleanupOutcome construction. Do
not rely on the normal renderer to report it. Wrap the group execution
boundary, after whole reclamation and outside both leases, with a finally or
exception path that closes its aggregate span and reports a bounded progress
warning from the callback records captured so far. Preserve the original
exception and the existing outer receipt and state unwinding. A
KeyboardInterrupt before the first unlink can produce a PRESERVED/CANCELLED
record. A confirmed unlink followed by interruption produces FAILED/CANCELLED
with the confirmed prefix. If a record cannot be delivered because recording
itself is interrupted, name only observed progress. Do not synthesize
completed, failed or preserved records for an unknown tail. Preserve the
existing documented repeated-interruption limitation. An unknown usage reread
still withholds the remaining positions, and unresolved pressure remains status
3. Fatal invocation failure remains 1, invalid configuration 2, otherwise 0
under the existing precedence.

Red controls include a failure after a known unlink with a second untouched
member, a refusal before any unlink, cancellation during guard inspection, an
exception while reporting an earlier result and interruption between two
batches. Use production attempt code, scoped synthetic trees, real membership
checks and the integrated failing helper from 3.1.2 when available. On each
failure prove both guards were released and the exception propagated. Check
summary and warning lines with semantic assertions before accepting focused
Syrupy snapshots. Patch out the warning, replace FAILED with COMPLETED, count a
pending member, omit a partial path or print an unescaped name. Each mutation
must fail its intended control.

## Milestone 3. Aggregate journal and StatsD boundaries

Respect §11.8's explicit preview promise and
`test_a_preview_changes_no_state_event_or_access_time`. Dry runs keep their
previous event stream, and whole-only or disabled invocations emit no new
operation. The new operations are additive for actual combined cleanup only.
Preserve all existing tokens, counts, tag sets and meanings.

- `artefact_inventory` occurs once around the combined freeze. The finish
  reports `groups_planned` for N, `groups_preserved` for H, `entries_skipped`,
  `targets_unexamined` and `groups_outside_mode` if needed. Do not invent
  per-filesystem planning histograms from the invocation-wide preserved
  summary. Inventory duration includes the shared pass and is not an extra
  walk. Document that spans overlap the sweep.
- `artefact_deletion` occurs once per reached, enabled normal filesystem
  group stage with positions. On finish include groups_completed,
  groups_failed, groups_preserved (execution only), completed_member_paths and
  affected_retained_targets. Bracket the stage once even on outer refusal. No
  records per guard, attempt, target, profile or member. No terminal records
  for skipped stages. Stages with positions but no confirmed completions must
  still expose a truthful finish.
- Use existing lifecycle start/finish, correlation, dry_run=false, mode
  where applicable, monotonic Span and existing bounded outcome tokens. Use
  failed for any failed group or exceptional stage and incomplete for
  incomplete evidence as appropriate. Do not convert every safety refusal into
  an error. Report an interruption with outcome failed and a known prefix only.
  An independently unresolved filesystem still uses the existing recovery and
  sweep outcome. Existing target `failed`, `deleted` and `protected` must not
  acquire group semantics.
- Reuse SweepTrace/EventPort and EventEmitter, stable operation literals
  and a fixed counter allow-list. No paths, member names, hashes, raw
  exceptions, reasons as dynamic keys, environment values, device identifiers,
  byte estimates or unchecked nested data. Use a dedicated artefact event
  helper only if required for file size. Keep the vocabulary in
  observability.py by a small separate atomic extraction or a colocated
  constant set, respecting the module line limit. Extend the independently
  written tests/telemetry_vocabulary.py in the same milestone. Do not derive
  expected vocabulary from production.
- `statsd_lines.render_statsd_lines` already validates exported finish records
  and omits correlation. Keep exporter tags limited to outcome, mode and
  dry_run. Add one mapping for every new numeric field in
  examples/statsd_exporter/mapping.yml using its existing glob, `*_total`,
  `honor_labels` and `*labels` pattern. Test that the inventory and deletion
  preservation series do not overlap in meaning. Document the two counts
  required for total preservation. Preserve EventEmitter's 10^12 bound, tests
  rejecting invalid counters, existing fail-soft exporter and disabled-export
  stderr. Do not invent telemetry if a field exceeds bounds.

Acceptance: one inventory pair and at most one deletion pair per reached
filesystem, independent of group count. One correlation and nonnegative
duration on every new finish. Metadata-only or failed inventory is not
presented as a clean successful empty pass. No additional dry-run events. Every
new metric has its exact matching mapping and the existing label set.

## Test and review split

Keep each milestone independently reviewable on the same logical task PR. Use a
separate pure extraction checkpoint only where necessary. Initial estimate is
330–470 production lines, 580–840 tests plus compact snapshots, 60–100 mapping
lines and 90–150 documentation lines. Review actual churn against the
predecessor and revise the plan before exceeding the available scope. Do not
spread a single contract over multiple independently mergeable states that
break the emitter or mapping gates.

1. Projection and properties. Add tests/test_artefact_reporting.py with the
   literal oracle and small generated histories. Extend the existing
   combined-reclamation BDD assertions via its Site.outcomes fixture and
   `tuple(outcome)`. Keep existing tests/test_combined_properties.py as the
   lower-level independent disposition oracle. Include cap, global budget,
   lease veto and mixed-mode controls from test_artefact_preview.py.
2. Rendering and cancellation. Add tests/test_artefact_run_output.py and a
   focused snapshot for success plus partial failure. Use existing
   test_artefact_preview_output.py, test_cli_printed_paths.py and
   test_cli_snapshots.py conventions. A separate interruption file should
   exercise real GroupExecution, injected attempts or filesystem faults,
   interrupted records and synthetic usage progression. Preserve existing
   target receipt assertions. Do not mock the entire projection.
3. Events and metrics. Add tests/test_artefact_events.py using RecordingSink,
   EventEmitter and a stopped clock. Reuse test_observability_sweep.py for
   boundary pairing and test_observability_secrecy.py for adversarial text. Pin
   a compact normalized finish record with semantics. Extend
   test_telemetry_properties.py, test_statsd_mapping.py and the existing StatsD
   rendering/metrics suite. Mutate one field name, a new path leak, missing
   finish, duplicate emission, changing dry-run events and correlation leakage
   separately. Prove the same two batches with 1 and 512 positions produce the
   same event cardinality.

## Verification, handoff and recovery

Run each new test against its predecessor or seeded faulty implementation. Use
the repository-managed Python, two admitted pytest workers at most and a
private relatime basetemp. Schedule real host-process tests away from other
build witnesses. Capture all gate outputs and exact candidate SHA in leased
scratch. Run in order at each production milestone:

```sh
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=2
make audit
make markdownlint
make nixie
```

Use make fmt and review its diff before the gates. Run CodeScene on changed
Python files. Include Act, mutation, package and host-specific lanes when
applicable. Record actual skips and blockers. Update design §§7.3 and 11.8,
users' guide examples for standard output, stderr and metric queries,
developers' guide, repository layout and release notes. Keep names fixed and
avoid guarantees about measured freed bytes. Reconcile the latest exact 3.2.1
head, reviews, gates, plan, branch and base before publication. If a projection
is unsafe, keep the mutation layer disabled for qualification, revert the
offending reporting checkpoint, retain the failing witness and continue
independent work. Never rerun destructive operations to reconstruct lost
telemetry.

## Progress, decisions and limits

- [x] Surveyed M2 fixed and runtime paths, group contracts and telemetry gates.
- [x] M1 projected the missing-lock refusal and pressure-only cases. The
  predecessor had no projection on either real run. Dropping the planning
  histogram failed the independent total of five preserved groups.
- [x] M2 verified human reporting and interrupted partial-progress evidence.
  Four missing interruption warnings and three output controls failed on M1.
  All 13 focused tests passed after implementation. Five defective renderers
  lost warnings, misstated counts or member paths, or printed a raw name. Each
  failed at least one semantic assertion.
- [x] M3 exercised the new events and exporter mappings. Six controls failed
  without events. The 512-position refusal compared identities as well as
  counts. A broken inventory finish retained the original interruption. A
  successful deletion finish that interrupted its caller initially lost the
  progress warning. Moving the handler outside the span preserved the completed
  prefix and delivered the finish once. Recheck the integrated predecessor and
  full gates before acceptance.

No requested safety change or owner-only decision was identified. Adding
structured preview events would contradict §11.8 and its existing regression.
Adding persistent path-level group receipts would expand §12.4. Neither is
required. If requested separately, decide the compatibility, retention, privacy
and rollout implications before adoption. Existing event and warning channels
suffice for known interrupted progress, without claiming a complete journal
under process death.

After M2, CodeScene identified complexity in the projection and generated
oracle. Extract the stream validation and the test-only affected-target
calculation independently. A differential check against `bf75a4ad` agreed on
7,728 projections or error messages, including malformed state combinations,
repeated identities and excluded positions. This is a finite comparison over up
to three positions. The inputs contain typed group records and mappings outside
the qualified symbolic domain.

The M3 run on `a939900c` passed 3,199 tests with nine snapshots and 772 skips.
All ordinary gates passed. CodeScene found no new issue against `a0496431`.
Sweep mean complexity fell from 4.78 to 4.44, still above four. The follow-up
integration includes the updated nested-target and mount evidence from #130 at
`3a4a40b2`. The retained-target command remains opt-in. The 3.2.1 overrun
question and installed rebuild qualification remain open.
