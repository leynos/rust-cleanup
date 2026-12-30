# Reconcile reporting with confirmed removal prefixes

Roadmap 3.2.2, PR131. Supplement the [existing plan](marathon-3-2-2.md) under
the owner's standing execution authorization. Preserve the original head
3c074b78ac913c4ed85cf0d026732777aa7cbdd5 and its inherited PR130 base
04f0d607249573b5fe8c75d9ed05d357350b16c9. Work in a separate linked checkout.
Require the integrated PR130 for the final source receipt. Keep the unresolved
slow-group decision visible through 3.2.1 and do not change policy here.

## Proof obligations

The original reporting projection partitions a bounded plan into executable and
outside-mode positions. On normal return, terminal identities must match the
executable population exactly. Compare full identities against an independent
fixture, including equal hashes in different targets and profiles. An equal
number of records alone cannot establish correspondence. Check the projection
and its caller separately. Preserve target counts, unpacking, the single
invocation lock, state, disabled operation and preview event silence. An
interrupted span describes only its filesystem's observed prefix.

A call can remove a path and then raise before reporting completion. A record
for that interruption is failed even with zero confirmed members. The original
second-filesystem fixture expects one member after the first unlink raises.
Distinguish this case from interruption after one returned unlink. Assert disk
state and confirmed count independently, untouched followers, released guards,
the original exception, bounded warning and span, including a failing sink.
Never reconstruct a confirmed count from the disk. Failed and preserved
positions cannot earn group completion or a byte credit.

Design sections 6, 11.5 and 11.8 supersede the inherited deferral of normal
usage observations. Preserve the PR130 getter after a potentially mutating
attempt without a normal watermark. Test unreadable usage, mode persistence,
another filesystem's progress and the interrupted span. Scope warnings and
summary events outside the guards. Reuse the existing projection, event, lease,
fixture and command seams. No new instrumentation or runtime dependency.

## Execution and recovery

- [x] EP-T1. Challenge this supplement and compare the original M1–M3
  receipts with the current source. Check integration assumptions, cap,
  pressure exclusion, mapping and independently counted outcomes. Advance
  independent test controls while the predecessor is qualifying.
- [ ] EP-T2. Adopt PR130 once its source is qualified. Verify ancestry and
  conflict resolutions. Run the real interruption, usage and membership
  controls. Kill wrong-count, false-completion, wrong-filesystem, missing
  warning and unconfirmed-member mutations in private copies with green
  controls. Compare generated histories and focused snapshots. Review the guide
  and event mappings. Restore only owned fixtures on failure.
- [ ] EP-T3. Run make fmt and inspect CodeScene, then make check-fmt,
  typecheck, lint, test with two workers under the shared lock, audit,
  markdownlint and nixie. Inspect exact hosted results and independent source
  review. Do not claim installed rebuild, default operation or deployment.

Inherited net change is 373 production lines, 988 test lines including
snapshots, 67 configuration and mapping lines and 71 non-plan documentation
lines. Reserve up to 100 more test lines for the two interruption boundaries
and identity controls, retaining the original production estimate and the
400-line module limit. Review further scope before expanding. Preserve both
original refs and record exact results in the leased execution ledger.

## Review 8207557641

The projection receives only the outside-mode count. Check ordered full group
correspondence where each filesystem still owns its executable positions, after
dispatch has released both guards. Use the existing records and offsets without
an additional retained index. Do not assert an unvisited tail on exception.
Reject a same-count substitution from a pressure-only filesystem, reordering,
extra and missing records. Test the pure projection separately. Compare the
full preview event stream, stage pairs for one and 512 real positions, bounded
fields and exact exporter labels. A bulk refusal cannot establish that normal
dispatch was reached.

Supersede the original M2 interruption wording. Before remover entry a refusal
needs no usage read. Once entered, interrupt the first unlink before it acts
and again after it acts. Both fail with zero confirmed members, with different
disk results. Interrupt the next call after the first returned for a one-member
prefix. These three composed controls, the actual guards, usage loss and
membership receipts await the integrated predecessor. Independent source
controls may use deterministic dispatch and synthetic records only.

## EP-R4. Dispatch at the batch limit

Review 8215851068 on the parent and reporting assessment 8215838975 distinguish
a single outer refusal from 512 real attempts. Review 8216298287 distinguishes
one inventory per invocation and one deletion pair per reached filesystem,
independent of position count. The current outer-refusal control establishes no
successful deletion.

- [x] Add one parameterized command test in test_group_events for one and
  512 eligible profiles. Use the existing fresh fixture, real registry, stopped
  clock, recording sink and normal sweep. Require one inventory and one
  deletion pair, exactly the independently expected completed identities,
  aggregate member totals and actual absence of every output and fingerprint.
  Keep existing detector events out of the pair count. No slow-path timing
  claim follows from the stopped clock.
- [x] Require a private premature batch cut to fail only the large case.
  Keep before and restored runs. Repeat focused event tests, CodeScene and the
  ordered seven gates. Carry the PR130 receipt correction once published and
  check unchanged exceptional accounting. Keep the additional test under 60
  lines. No change to runtime limits or event vocabulary is authorized.

## EP-R5. Check exact terminal members and competing delivery failures

At a31fcad1 the direct 511 cut failed only the 512-profile case between passes.
Eight event cases and the seven gates passed with 3,482 passes, 748 skips and
nine snapshots. The direct predecessor is still 34861c37.

Review 8217053372 asks how membership and interruption interact with the
delivery boundary. Preserve the existing bounded event sequence. Compare each
completed member path to the fixture's own output, two metadata files and
fingerprint directory. A record with four copies of one name must fail even if
all four real entries disappeared. Exercise a deletion finish that raises only
on the interrupted filesystem. Require the same original exception and the same
terminal prefix. Make a private fault that lets the finish error escape and
require those combined cases to fail between passes. Repeat both suites,
CodeScene and the seven gates after joining the qualified PR130. No new events
or historical byte-equivalence claim.

The join with PR130 at cbe729a4511159185e46379be6b452aa76cf3137 passed 81
focused checks including one snapshot. The four-copy fault failed the member
comparison. Letting the finish error escape failed the three combined cases out
of nine. All controls passed after restoration. The joined lint gate found a
changed family of nine type-only import blocks. Replace the eight-member
exception with this exact set. No executable logic is shared. Compare CodeScene
against PR130 because the staged merge also includes the parent's existing
changes to the interruption tests.

### EP-R6. Preserve secondary reporting failures

Review 8219431678 confirmed the member and competing finish controls at
e25acd75. The seven gates passed with 3,517 passes, 748 skips and nine
snapshots. The original fixture assumption above is historical. If the first
unlink took effect but raised, zero members are confirmed. A later unlink that
raises leaves one earlier successful call confirmed.

The Unit Architecture review identified three silent secondary failures. Each
exceptional path must re-raise the original object and append only the
reporting operation and exception class. Use the existing preserve_primary
contract. A normal finish failure remains primary. No change to telemetry,
group counts, usage or cancellation policy follows. Keep the PR130 join
separate until its updated gates finish.

- [ ] Assert the exact notes for inventory finish, deletion finish and warning
  delivery. Fail the interrupted summary calculation separately. Preserve
  first-exception identity and require exactly one bounded note per secondary
  failure. Run before repair. Confirm that actual effects, releases and
  untouched followers still match the independent fixtures.
- [ ] Replace silent suppression at the three sites. Limit the correction to
  20 changed production and 45 test lines. Repeat the focused tests, staged
  CodeScene and seven gates. Restore the previous code if the primary changes
  or a private message appears in a note.
- [ ] Separately clarify the names of truncation and inventory reporting,
  move the warning rendering to the existing reporting module and repeat the
  focused and full checks. Keep this refactor under 60 changed production
  lines. Recheck remaining delivery gates after the upstream join.

### EP-R6 prerequisite from the entry-point control

The first note assertions failed eight of twelve cases before repair and all
twelve passed with the three secondary handlers. The wider suite then failed 20
cases. Nineteen histories deliberately broke the warning sink and now had an
extra note. The static entry-point test detected a new dependency from the
launcher through artefact reporting to the remover. Discard that integration.
Never weaken the entry-point control.

- [ ] First move the existing preserve_primary context manager unchanged into
  errors.py. It depends only on contextlib and typing and is shared between
  independent failure boundaries. Switch all imports directly. Keep this a
  separate atomic change, with a 70-line Python churn limit. Require identical
  helper bodies and passing entry-point, interruption and recording tests,
  CodeScene and gates. No additional command reaches removal.
- [ ] Reapply the note controls through the neutral import. Include the
  already broken warning sink in the expected note sequence, keeping each other
  failure independently observable. Allow another 20 test lines for that
  adjustment. Repeat all affected suites and gates before adoption.
