# Bind the pilot inspection to observed engine evidence

Roadmap 3.2.3 and 4.2.1. Follow PR150 at
9572027f2a9b10e9dbbd851d30b31304e7154cf8 and the
[ordered pilot split](marathon-podman-runtime.md) under the standing
authorization. Preserve ADR 001 as amended and section 11 writer veto. Use only
the private disposable Podman route for service fixtures. This slice tests the
inspection contract before native admission. Keep command dispatch closed. Do
not configure the host, inspect a shared engine store or start any service.
Publication, rollout and any new recovery protocol are out of scope.

## Proof sketch and premises

A successful controller transition is necessary but insufficient. A spent,
incomplete or metadata-only chain cannot make an attempt reusable. For one
trusted live session, insist on each phase's fresh release, matching observed
bytes and original worker retirement. The ordered prefix must extend exactly
once. Replacing any intent, producer, engine, image, container, receipt or
original boundary breaks the link even if all later values are internally
consistent. Final inspection uses a fresh worker, after complete creation and
lifecycle evidence. Its own empty scope establishes nothing about earlier
workers. Retain and check all original handles through confirmation. A failed
start or missing creation identity remains pending. No callback digest,
name-only absence, heartbeat, stale receipt or client success proves
retirement. Treat uncertain observation as failure, including on interruption.

Version-specific containment of actual helpers, mount isolation and available
delegation are external premises. Fail closed without a separately reviewed
native witness. Do not turn simulated observations into a physical admission.
No universal same-user or filesystem guarantee follows from these checks.

## Milestones and falsification

- [x] EP-I1. Reconcile the existing bounded byte readers, command catalogue,
  journal, inventory, worker and phase contracts. Challenge input provenance,
  the interpretation of absence and the retention of original handles. Specify
  closed normalized facts per phase. Keep raw engine output out of receipts.
  Require exact integers and identifiers, bounded input, no ambiguous fields,
  no duplicate keys and known local private store facts. Exercise truncation,
  trailing payloads, changed source, network, mounts, privilege, conflicting
  engine and changed image. Test that a valid independent fixture is accepted.
- [x] EP-I2. Couple observations to the actual supervised exchange and receipt
  bytes. Validate the entire progression against original independent intent
  and grant under live exclusion. Reject callbacks returning a digest, swapped
  or replayed reports, changed worker facts and incomplete phase sets. Inject
  failure after writing each transition. Never restore an earlier authority.
- [x] EP-I3. Require separate fresh bounded exact-ID inspection and every
  original handle including inspection. Deny ambiguous exit, error, wrong
  object, delay, lost reply, nested or populated scope and replacement. Demand
  the full chain at the final confirmation boundary. Keep synthetic tests
  incapable of physical handover. No worker dispatch from stored evidence.
- [ ] EP-I4. Seed omitted checks in leased copies between passing controls.
  Run make fmt, staged CodeScene, make check-fmt, typecheck, lint, test with
  two workers under the shared lock, audit, markdownlint and nixie. Record
  exact sources, skips, failures, review and hosted outcomes. Preserve pending
  state on failure. Close only owned descriptors and private test peers. Retain
  six new modules, 1400 code lines including tests, 80 configuration lines and
  150 non-plan prose lines as upper bounds. Reconcile any necessary scope
  increase before implementation. Keep each module within 400 lines.

Only test infrastructure may reuse these observations. Prefer the current
helpers. A new parser is justified only for the closed pilot payloads with
independent expectations. Never expose a general Podman execution API or couple
the cleaner runtime to the qualification harness.

## Input and lifetime review

PR150 review 8211165483 accepts both release controls within probe scope. The
CLI remains closed. The journal checks local file shape and hashes bytes. Its
reader cannot validate a phase observation against a trusted outside
expectation. Reuse the existing byte limit and identity vocabulary. Reject
duplicate JSON keys before constructing a mapping. Bind exact serialized
observations to the worker, attempt, immutable input, engine and previous
phase. Require a canonical interpretation of each bounded payload. Unknown
versions or partial reports stay pending. Do not use the worker's identity
claims to construct the expectations against which they are checked.

Test real connected peers with disposable normalized data and separate
authority. Exercise a valid creation followed by changed mount, image, identity
and runtime facts, a completed lifecycle with a missing original handle and a
stale inspection replay after a context change. Interrupted creation without a
complete identifier never earns absence. A new inspection cannot revoke an
earlier failure. Preserve the 64-attempt and eight-generation limits and
reserve the entire active history. No cold reconstruction or automatic
recovery. Actual isolation, helper containment, live service readiness and
installed execution still need native witnesses.

## Review 8211215793

The controller owns the live session, exclusion, release ticket, fresh
per-worker channel and original handles across phase callbacks. Its verifier
reads one bounded packet directly from the released peer. Derive attempt,
phase, source, previous receipt and worker identity from those live objects.
Compare expected private store, version and configuration against the
administrative inventory and independently observed engine facts. Compare image
inputs against immutable source and recipe pins. Retain observed outputs
separately and recheck by full ID. Verify creation against the durable original
record before each later use. A loader supplied with a valid digest or an
acknowledgement cannot enter this path.

For this source experiment pin the synthetic response to local rootless Podman
5.8.9 and its private store identity. Use only the complete original container
ID with the
[container exists command](https://docs.podman.io/en/latest/markdown/podman-container-exists.1.html).
The installed 5.8.9 manual agrees with the documented status convention.
Require normal termination with status one, empty stdout and stderr and
complete transport. Status zero means present. Status 125, timeout, missing
reply, signal, truncation or other ambiguity refuse confirmation. Require this
contrast under independently changed expected store and engine facts even with
a self-consistent message. No claim about builder residue follows.

Require earlier original retirement before inspection, retain the fresh
inspection worker through its own retirement and repeat the full prior boundary
and chain checks afterwards. Exercise delayed original activity after an
apparent absence. No boolean journal retirement write is available to the
verifier. Use a separate synthetic result with no admission authority. Real
exclusion requires independent evidence of all work-creating helpers and store
stability through confirmation. The journal lock covers cooperating controllers
only. Missing evidence or a lost owner leaves responsibility pending. Test an
exhausted earlier generation and failure after durable creation before
accepting any later transition.

## First source contrast

The new tests initially failed collection because the comparison module was
absent. The 31 source cases now pass. Use exact canonical agreement for the
single synthetic absence response. A strict expected packet avoids parsing any
fields supplied by the reporter. Reuse the worker peer and packet checks,
journal generation count and contract identity checks. The 1024-byte packet
limit is tighter than the receipt file bound. The positive control is a real
same-process local socket pair with independent fixture data. It exercises
neither a released worker nor a manager. Keep EP-I1 open for the remaining
phase facts and transport challenges.

## Normalized phase facts

The first phase suite had 28 failures before the new input and output types. An
independently prepared set of five synthetic reports now pins exact field names
and values. Keep the selected storage, runtime and architecture values local to
this fixture. Dynamic package and repository identities must come from
separately collected manifests. The fixture supplies all eventual outputs to a
pure projection. It cannot predict them in an actual workflow.

A valid absence packet followed by a conflicting reply passed the old reader.
Require EOF as well as one exact packet. With Linux credential delivery enabled
for that final read, even a zero-byte packet reports truncated ancillary data
when the buffer has no ancillary space. Both extra-reply controls now pass.
This is a dedicated, single-use test channel. Keep all account and service
actions disabled.

## Composition review 8211741367

At 77e51447 all seven gates passed with 4627 tests, 810 skips and sixteen
snapshots. The 61 packet cases include an empty sequence packet followed by a
conflicting report. The second lint repair records just the repeated call to
the existing worker peer check in the reader and handshake control.

Preserve the worker release path. Keep a duplicate of the controller endpoint
until the same child reports after acknowledgement. Require bounded EOF,
original child exit with a successful status and positive original retirement.
Use real connected children and retained handles. Challenge missing and extra
reports, a held peer, truncation, ancillary data and stale bindings.

Consume each step before dispatch. Recheck independent engine and image facts,
the live administrative inventory, exact chain prefix and original handles
before each release and after retirement. Only the controller derives a result.
Include failures after every durable phase and after the original creation
record. Require the same pending attempt and no later dispatch. Reject a
reconstructed chain even if its stored bytes are valid.

Inspection consumes the final opportunity. Require a fresh invocation and
generation with capacity across the entire active history. Recheck the full
earlier set and inspection worker after the absence response. Challenge delayed
population, cancellation, missing original handles and a reused invocation. No
retirement generation may be written even by a passing synthetic run. The host
engine and actual work creators remain unqualified.

## Connected reporting controls

Extend the existing test connection factory to accept the reporting test
client. The child runs the existing probe on a duplicate and then sends the
report. The controller keeps its own duplicate and compares the report after
the worker release consumes the original endpoint. This ties it to the same
connection even when the child exits before comparison. Use a bounded pidfd
poll and a non-reaping wait on that same original direct child.

An early swallowed-error test failed only because the child had not yet exited.
Waiting for the actual successful exit exposed the missing refusal. Invalidate
the plain acknowledgement until the report and worker exit both pass. All 82
exchange, channel and comparison cases now pass, including a retained endpoint
timeout, extra and empty packets, ancillary data, failed child exit, a wrong
predecessor and changed engine facts. Full composition and an independent
disappearance check are still required.

## Live series and failure controls

The exchange checkpoint at 23d8928a passed all seven gates with 4638 tests, 810
skips and sixteen snapshots. The joined reader owns the callback that derives
the result. The child factory supplies only the worker and socket. Require the
child exit PID to match the bound process. Retain independent pins, original
workers and exact receipt hashes across all five phases. Allow inspection only
on the full prefix with no existing retirement. This is the first generation of
a new supervised attempt. Never adopt a previous one. A failed phase or any
inspection consumes the opportunity.

In the rehearsal, all 16 series cases passed, including six interrupted
publications and delayed companion activity after the apparent absence. A
further control exhausted an earlier confirmed generation. Checking only the
pending set incorrectly admitted the new worker. Check all known attempts in
the live reader and at worker admission. The added control now refuses before
startup. All 28 connected exchange and series cases passed together on the
working tree. Retain the original host and native qualification limits. No
physical journal retirement is exposed by the series controller.

## Original handle join

At 886f8fff all seven gates passed with 4655 tests, 810 skips and 16 snapshots.
The independent private replays rejected swallowed errors, extra empty replies,
lost earlier capacity, skipped final worker checks and changed input facts.
Every selected fault failed between passing original and restored controls.

Join PR150 at c27e728f. Its real descriptors invalidated an integer-only test
assumption. Both delayed companion cases failed to inject work. Select the
actual worker's companion slot. All six confirmation cases passed in the
rehearsal. Check the registrations before polling, before consuming exit status
and before publishing the observation. The first test double omitted the
evidence keyword and failed prematurely. After forwarding it, loss of a
registration immediately after readiness reached the forbidden wait. The
corrected exchange refused before that call. Keep the ordinary retirement
checks for earlier workers, and require pending intent after failure.

## Review 8212985611

- [x] EP-I5. Establish the ordering of the supervised acknowledgement and
  report before EP-I4. A child already knows the ticket. A queue containing
  ready, observed and the correct report could predate release even if the
  child subsequently read the release and exited cleanly.

Send a fresh, fixed-width controller identifier only in the release packet,
after observing readiness and checking the grant. Require an exact echo on the
acknowledgement and on both kinds of supervised report. Include the identifier
in the compared bytes and resulting phase digest. Keep the entire exchange
bounded and one-shot. Preserve the independent identity pins and close the
spent connection on error. Use standard-library generation, with no new
credential or external service. The echo establishes packet correspondence for
cooperating peers. It cannot attest that the underlying facts were collected at
a particular time.

Exercise a real peer that queues the old complete sequence before reading
release. Also exercise a correct acknowledgement followed by an unbound report,
a wrong echo and an ordinary successful exchange. Retain exact message, EOF,
lost reply, controller exit, replay, status and interrupted publication
controls. Require the original pending attempt, no receipt and no retry on each
failure. Repeat the private omission controls and local gates on the final
worker. Allow 1500 net code lines within the existing modules for these
additional protocol and process controls. No engine command, host test or
change to the cleaner.

## Correspondence and next worker join

EP-I1 through EP-I3 exercise the bounded reader, live prefix and independent
absence checks. At 205ef4de all seven checks passed with 4665 passes, 810 skips
and sixteen snapshots. The next join carries the directory lifetime correction
from PR150 at 09f17064.

The first early-peer control inadvertently reaped the child. It therefore
failed at the wait boundary and could not establish a protocol defect. With the
wait status left intact, both a completely queued response and a report without
a release identifier were accepted. The corrected controller generates sixteen
bytes after readiness. Both the acknowledgement and the final packet must carry
those bytes. The positive exchange still passes.

At `dd87f3653bd2997026e479c8fbfe1b90ae72446b` formatting and all seven checks
passed with 4671 passes, 810 skips and sixteen snapshots. Staged and
predecessor CodeScene checks were clear. In separate exports the seven controls
rejected a missing echo, an unbound report, swallowed failure, an extra reply,
missing historical capacity, omitted final revalidation and different
independent facts. Every control passed before the fault and after exact
restoration. The resulting code change against 09f17064 is 1400 net lines in
six new modules and two updated ones.

EP-I4 remains open. Carry the reviewed explicit admission command from PR150 to
both ordinary phases and the separate inspection before the next hosted run.
Recheck refusal before starting a worker and preserve the consumed dispatch
after an initial validation failure. Repeat the connected controls, gate
sequence and proof assessment. No physical engine was invoked.

- [x] EP-I6 before the final EP-I4 assessment. Review 8213510672 on PR150
  identified a callback retaining a refused admission. The private regression
  reproduced it. Adopt the explicit begin command for both ordinary and
  inspection dispatch and in the connected exchange control. In the real series
  inject capacity refusal just before starting each kind of worker. Restoring
  capacity must leave no new child, no new receipt, pending intent and no
  retry. Check the positive connected exchange with the revised registration
  command. Use the same bounded inspection protocol and the existing series
  fixture. Do not expose a native route.

### EP-I6 integration receipt

- [x] Join fa5f9eba. Keep the independent release echo and the persistent
  registration refusal. The inventory now contains 128 generated functions.
  Refusal before either worker start failed both controls before the change.
  Updating only ordinary dispatch left inspection failing. Both pass after
  moving explicit admission ahead of both starts. Pending state survives
  capacity restoration and neither refused worker starts.
- [x] All 305 focused cases passed, including inventory discovery. Replay
  detected each of the seven EP-I5 faults between passing runs with exact
  restoration. The net test change against fa5f9eba is 1431 lines. EP-I4 still
  requires ordered gates, hosted evidence and review. No engine ran.

### EP-I7. Confirm signalled exit and durable refusal

Review 8214770792 accepts the inspected admission paths and requests a
connected signal case and direct receipt and retry assertions. At 9d6c842e all
seven gates passed with 4708 tests, 781 skips and sixteen snapshots. Keep the
original EP-I4 limitations.

- [x] Extend the existing sender in the private connected test. After sending
  a valid bound report, terminate only that sender by its own signal. Require
  the exact failed-child diagnostic and confirm the signal from its joined exit
  status. The normal non-zero exit remains a separate case.
- [x] Every refused exchange must preserve the pending attempt, leave its
  receipt absent and reject a second dispatch before its callback. A history
  check alone cannot establish these facts. Use a callback trap and the
  existing owned receipt directory. Keep the positive completed exchange. In
  private exports plant acceptance of a signalled child and unexpected receipt
  creation. Require the named failures between passing runs. Preserve the real
  socket, process, deadline and teardown paths. Run the same gates and renew
  review. No manager, service or engine is involved.

### EP-I7 control results

All sixteen connected cases passed. The sender delivers a valid report before
raising SIGTERM in its own process. The controller must reject the exit at the
child-status check and the joined child must have the corresponding negative
exit code. The test checks the absence of the receipt by name, including a
dangling link, and the second dispatch cannot reach its callback. Three private
faults accepted a signalled child, wrote an unexpected receipt or called the
retry. Each failed the intended assertion between passing original and restored
runs. No physical worker was involved.

## EP-I8. Bind creation to the compared packet

Review 8215896715 found an ambiguity between EP-I5 and the older full-ID
requirement. Both apply. The durable journal must still name the complete
container ID. The supervised creation phase must also retain the digest of the
compared packet, including its release identifier, so a different echo changes
the next phase's predecessor. An ID alone cannot represent both facts. No other
phase needs two values.

- [x] Join PR150 at ab748fc4 without rewriting its history. Reuse the live
  exchange and keep its result alongside the container ID in a private typed
  creation result local to the phase and series modules. The existing
  single-string callback cannot distinguish two 64-digit values. Refuse
  incomplete supervised creation and creation results at any other phase. Keep
  unsupervised journal fixtures separate. Do not change the permanent journal
  format, relax retirement or infer physical authority.
- [x] Exercise an actual connected child. Independently observe the compared
  creation digest and verify the phase bytes and subsequent chain. Change only
  the release identifier in a controlled comparison and require the digest to
  change. Check missing evidence and failed publication with the attempt still
  pending. Reproduce the original omission before repair. Repeat the focused
  suite, CodeScene and seven gates. Retain the prior EP-I7 result on e86c971a
  with 4709 passes, 781 skips and 16 snapshots. A native pilot and service
  remain outside this test-only qualification.

Review 8216251263 requires two independent observations. Bind the creation pair
retained by the live admission at exchange completion to the pair returned by
the series. Compare both before journal publication. Require the actual
serialized phase bytes to include the packet digest as well as the ID. Use two
otherwise identical receipt inputs with different release identifiers to check
the lifecycle predecessor. Inject altered results and a failure before the
receipt write alongside the existing two publication failures. Each invalid
result or interruption must leave the series spent and pending.

## EP-I9. Carry an altered result through the live series

EP-I7 and EP-I8 at 922762ac on ab748fc4 passed all seven gates with 4,718
tests, 781 skips and 16 snapshots. Hosted CI, Act and installed recovery
passed. The connected creation test originally failed for the missing report.
After repair the test independently reconstructed the compared packet and
changed the release bytes. Neither result establishes physical retirement.

Review 8216957387 found 1,596 net Python lines, including blanks and comments,
exceeding the revised 1,500-line limit. Extract the two independent packet
modules and release width onto PR150 as marathon-inspection-packets. Review
8217190296 supports this separation with additional packet controls. Keep the
independent packet oracle when merging that branch into this one. Recount both
scopes against their actual parents. This costs another gate cycle but
preserves the live release and interruption controls within budget.

- [x] Use the existing series fixture and exchange module. After the real
  creation exchange returns, change one digit of its digest. The original
  admission must disagree. Require the spent chain and series, pending intent,
  neither creation record, no next phase and no further dispatch. Remove the
  admission equality check in a private copy and require only the altered case
  to fail between passes. Preserve the unmodified control.
- [ ] Repeat the ordered gates and omission checks on the joined candidate,
  assess the final base and inspect hosted results before closing EP-I4. No
  engine or service operation follows from a packet test.

### EP-I9 integration

PR156 at ede09cd7466696f68c4ae7624cc94bf8ee5529fc adds 553 Python lines to
PR150. The remaining inspection change adds 1,147 and removes 23 against PR156,
a net 1,124. Keep the predecessor's packet tests, both fixture import
exceptions from this branch and the corrected count of 129 generated tests. The
standalone live control passed for both genuine and altered replies. In a
private copy removing only the admission equality caused the altered reply to
be accepted. Restoring equality restored the refusal. Repeat on the join.

At ea572eb3 the seven gates passed with 4,729 tests, 781 skips and 16
snapshots. The next join takes the packet comparison and its direct tests
unchanged from PR156 at 96608e8a97c3f6add47bc2f584dd5319347d359c. All 132
focused cases passed. Removing admission equality still failed the altered
reply case between passes. The net Python change remains 1,124 lines.

### EP-I9 independent query checks

At 80ac4e4f all seven gates passed with 4,734 passes, 781 skips and 16
snapshots. Independent verification of installed run 52740004852 covered 793
committed inputs, 17 native cases, seven controls and 160 Cargo commands. The
comparison base was 96608e8a. The workflow used parent 8af693cd, which changed
only the plan. The first check required the two to agree and failed. Checking
each independently against its own reference succeeded. Neither the installed
packet nor review 8219347396 qualifies a managed launch.

Join PR156 at b51016f6. Keep the packet implementation and tests unchanged from
that parent. The inventory now includes 130 generated functions. All 142
focused cases passed. Omitting creation equality again failed only the altered
case between passes. The remaining diff still adds 1,147 Python lines and
removes 23. Keep EP-I4 open for hosted results and final review.
