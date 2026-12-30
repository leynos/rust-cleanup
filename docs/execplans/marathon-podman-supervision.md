# Bind pilot supervision to one administrative inventory

Roadmap 3.2.3 and 4.2.1, first successor to PR147
227f6715b162e663e902a96b273087462f761a80. Apply the reviewed EP-R2b split in
[the runtime plan](marathon-podman-runtime.md), ADR 001 as amended and design
section 11. The owner authorized the plan and requires Podman for account and
service fixtures. No host account, service or engine action here. Preserve the
closed command. Do not treat a synthetic witness as platform acceptance.

## Proof sketch

One trusted administrator preallocates one coordinating main checkout and
session task and supplies a separate digest of its inventory. Completeness of
that administrative list is a premise. A missing or untrusted grant refuses
coordination. Each registered main checkout maps to exactly one recovery
directory and five private roots. Include pending stores even when the case
cannot run. No alias, unknown default, extra field, duplicate entry or
ambiguous path is admissible. A linked checkout cannot choose an alternative
coordinator. Only the coordinator holds the live session. No reconstruction
from the marker, alternate session discovery or ambient fallback.

A worker born without dispatch authority must exit on a closed channel. Neither
the worker's self-report nor its numeric PID establishes a matching boundary.
Opening the gate requires a live original session and case, the current
attempt, fresh capacity, matched original process and cgroup handles, effective
limits and the exact capability held by the controller. Pending intent precedes
creation. Cancellation stays available without admission. Never transfer to
another worker until every original participant is known retired. Treat lost
provenance or observation as pending.

## Milestones

- [x] EP-S1. Challenge the design. Use the existing session directory flock,
  recovery lookup, store checks, private file checks and bounded reader. Load a
  closed, independently pinned inventory under exclusion before consuming first
  use. Retain its descriptor and recheck its identity and bytes on live
  verification. Exercise real independent repositories, concurrent admission,
  substituted same-content files, altered defaults, stale leases, malformed
  input and a refused second session. Confirm refusal leaves initial authority
  unspent before admission. Commit this checkpoint before wiring the worker.
- [x] EP-S2. Reconcile the prior command, capacity, scope and lifetime helpers.
  Bind the supervised release protocol, cancellation and original handles.
  Require a fixed harmless worker for process tests. Exercise controller death
  before release, cancellation after release, wrong intent, absent or changed
  handles, ineffective limits and missing retirement. Document unavailable
  transport evidence. No engine arguments or account operations.
- [x] EP-S3. Repeat the invariant tests and negative controls in private
  fixtures. Run make fmt, staged CodeScene, make check-fmt, typecheck, lint,
  test with two workers under the shared lock, audit, markdownlint and nixie.
  Record exact source, controls, teardown, hosted results and review before
  handover. Leave engine inspection and packaged CLI acceptance to separate
  successors. Keep the session spent until physical retirement is verified.

Keep these test-only changes below six new modules, 1400 net code lines
including tests, 80 configuration and 150 non-plan prose lines. No runtime
dependency or launch policy change. Retain failed evidence under the leased
ledger. Never remove unresolved state or use a later run to infer a prior
worker's exit. If the boundary cannot be established, refuse release and
continue independent qualification.

## Challenge 8209206729

Use a trusted, independently refreshed administrative source for both the
coordinator main checkout and digest. At this layer only tests supply it. Never
take either value from CLI flags, environment or a stored digest beside the
inventory. A trusted source must remain current through each check. Bind the
coordinating directory, all main and common Git directories and recovery
identities as well as every store. Derive the same canonical record from the
live names and compare exact bytes from the original descriptor. Test stale
authority, copied records in other repositories and linked contenders. Assume
cooperative exclusion. Rechecks do not detect arbitrary change and restoration
between observations. Refuse before first use if the inventory is invalid. Once
admitted, a refused case selection spends the session as in PR147.

## Challenge 8209532752

EP-S1 at 2cbeaa05 passed seven gates with 4511 passes, 810 skips, 16 snapshots
and 232 fork warnings. Five private faults failed between passing controls.
Without the pending set the test failed on access to an unprovisioned root.

Spend the phase before creation. Retain original worker and populated boundary
descriptors. Read the installed capacity floors, every PID ancestor and every
distinct store, evidence and checkout device again before release. Check the
actual worker limits independently. A single completed release packet is the
commit point. Bind both connected endpoints to original process identities.
Exercise pre-release closure and cancellation after delivery separately. Never
transfer after unknown creation, lost handles, an unobserved worker exit or any
nonempty or unknown original boundary. The only worker exercised here may
report a harmless observation. No transport or engine rollout.

A private copy missing the live check immediately before delivery initially
passed because the final check still blocked publication. The regression now
requires the child to refuse before acknowledging release and independently
rejects a successful release with stale evidence. A cancelled child may exit
and leave empty boundaries, but still cannot publish a successful observation.

## Worker evidence

At `c32f12ec` all seven local gates passed with 4552 tests, 810 skips, 16
snapshots and 241 warnings. Seven private changes failed between passing
controls. The tests detected an omitted live check, ignored source, wrong peer,
unobserved creation, accepted cancellation, lost boundary and an unchecked
second boundary. The follow-up also exercises controller death. A real child
receives the exact ready packet, exits with its descriptor open and sends no
release. The probe must reject the resulting end of stream.

The process and peer checks use Linux children and actual process handles. Unit
and population observations remain synthetic. No worker can dispatch a command.
Native Podman transport, independent inspection of the engine and installed
service acceptance remain separate work. Preserve the closed CLI.

Two additional controls failed on the earlier final recheck. A missing boundary
made the population loop empty. A cancellation observed during the handshake
was checked only at entry. Require a nonempty boundary set before inspection
and check cancellation again after the final live poll. Only the controller may
release the worker. This test does not close races with an external change
after the last observation.

## Supervision supplement after review 8210281086

The owner authorized plan revision within the original decision. Keep the
existing delivery split. The preceding six modules consume almost all of the
1400-line allowance. Add up to 260 further code lines including one test module
for this review response. Keep each module within 400 lines. No engine,
service, account or product behaviour change. Retain the closed command.

- [x] EP-S4. Verify resource floors through the worker's actual parent chain
  using the existing budget readers. Check effective affinity on the held live
  process, require the reviewed hard limits separately, and refuse a sibling
  hierarchy with insufficient ancestor capacity. Do not demand the outer
  admission margin inside the deliberately smaller worker limit. Test absent
  counters and exact floors on the worker side with an unconstrained controller.
- [x] EP-S5. Capture the complete original boundary set during binding. A
  nonempty subset cannot establish retirement. Retain each initially populated
  events descriptor and compare its original directory before checking
  emptiness. Require a supervised phase to consume a fresh admission and retire
  the observed worker. A plain digest can advance only a metadata test chain.
  Never authorize physical inspection from that chain. Exercise swallowed
  admission failures, a missing boundary among two, and callback-only success.
- [x] EP-S6. Distinguish EOF, duplicate endpoint timeout and loss of the
  controller after a complete release. The ready packet never authorizes work.
  Once release is delivered a lost response cannot establish that the worker
  did nothing. Treat it as pending. Endpoints are private to cooperating peers.
  Close-on-exec does not exclude a copy retained across fork. Check the
  resulting observable outcomes with real local process and socket controls.

Seed each omitted check between passing controls. Run the seven gates and
staged CodeScene again. Keep original process and boundary evidence separate
from simulated observations. No unobserved handover and no new authority to
recover pending work.

Challenge 8210348877 identifies nested membership as a distinct case. The fixed
pilot authorizes only the main process directly in its service group. Refuse a
worker below that boundary even if its parent looks sufficient. Exercise the
rejection with a real ready peer and a synthetic changed membership. A test
must observe non-delivery before receipt rejection. Keep nested helper and
engine qualification in the next layer.

## Worker evidence on 30 December

The supplement on 13a8ff73 failed three controls before repair. An incomplete
original boundary set, nested membership and a digest without admission all
advanced too far. The repaired tests check that a refused worker never receives
release, and that swallowing an admission failure cannot authorize success. A
real connected peer observed the distinction between controller loss before
release, a retained endpoint delaying EOF and a lost response after release.
These trials used a harmless probe. Membership, service and resource histories
were injected. No engine, account or manager started.

Each of six fresh faults failed between passing controls. They allowed a
boundary subset, nested membership, metadata-only progress or insufficient
ancestor capacity, or omitted the final response or wait for release. These
supplement the earlier seven release and retirement controls. In the joined
source run 4564 tests passed with 810 skips, 16 snapshots and 319 warnings from
fork in multithreaded processes. Seven gates passed. Keep EP-S3 open for hosted
review and handover. The command remains closed. No observation here can
establish actual engine retirement.

## Release-path review 8210815341

The production check and the sibling capacity fixture both passed, but the
earlier handover test replaced that check. Reuse the synthetic unified tree and
the actual admission reader. With a real peer ready, consume one spare PID in
its parent. Dropping the production capacity call now released the peer and
failed the test. A second peer accepts the release and deliberately closes
without acknowledgement. The callback catches the transport error and returns a
digest. Require the pending intent, a spent chain, no publication and refusal
of a retry. Marking the worker observed before receiving its response failed
this test. Both planted changes failed between passing controls.

The channel fixture now owns connection setup and registers child teardown
immediately after starting the peer. Reuse this only in local probe tests. The
capacity fixture redirects the mount root and retains the production worker
reader. The focused worker, channel and limit suites passed 55 tests. These
tests cannot establish real delegation or retirement.

## Original handle amendment after assessment 8212097234

The three hosted checks passed at 9572027f, including
[CI](https://github.com/leynos/rust-cleanup/actions/runs/52687259103), [Act](https://github.com/leynos/rust-cleanup/actions/runs/52687259162)
and
[installed recovery](https://github.com/leynos/rust-cleanup/actions/runs/52687259204).
Whole-plan review found that retaining descriptor numbers and checking scope
directory identities did not exclude descriptor reuse. Keep EP-S3 open. Under
standing plan revision authority add at most 180 further code lines in the
existing modules and one optional test module for this repair. No engine or
command authority changes. Preserve the original per-file limit.

- [x] EP-S7. Bind each live worker pidfd and events descriptor at initial
  acquisition. Use a private, controller-owned Linux epoll instance. As
  documented in [epoll(7)](https://man7.org/linux/man-pages/man7/epoll.7.html),
  the registration key includes both the descriptor number and its open file
  description. A modification of that registration must succeed before release,
  retirement or cancellation. Check the original descriptor sequence too. Treat
  a lost registration or unsupported descriptor as refusal. Keep the poller
  under the same exit stack as the original handles. This assumes exclusive
  ownership during each check and operation. No protection against arbitrary
  concurrent descriptor manipulation is claimed.
- [x] EP-S8. Replace an owned pidfd or events descriptor at its original number
  in a private child fixture. Require pending intent and no publication. Check
  cancellation through a recording double so no substitute receives a signal.
  Preserve ordinary positive retirement, child teardown and session exclusion.
  Replace earlier integer-only doubles with owned pollable test handles.
  Recheck the focused suite, seven gates and CodeScene as in EP-S3. Reassess
  the joined inspection successor separately.

A preliminary local experiment registered a self pidfd and an eventfd in
separate pollers. Modifying the registration succeeded initially and after
restoring the same description. A different description at the same number
failed even with an original duplicate still open. This does not qualify a
native cgroup or service.

## Review 8212187346

The first nine controls proved retirement could succeed but six refusals failed
at a later assertion. Require direct evidence at the boundary. After correcting
the controls, three wrong releases succeeded, three cancellation paths reached
the recording double, and three retirements passed. No signal was delivered.
Latch the first observed identity failure for the worker even if the descriptor
is later restored. Never re-register after a failed check. Keep the
registration alive through cleanup. Close only handles that still match.
Explicitly check replacement survival. The check cannot detect an unobserved
temporary substitution followed by restoration of the same open description.
Require exclusive control throughout each operation.

Extend the amendment to 260 net code lines for the cleanup checks and their
negative controls. Retain the single new test module and 400-line file limit.
Reuse the existing acquisition helpers with an optional ownership callback for
the supervised worker only. Ordinary fixture callers retain their original
close policy. Preserve the actual membership, exit and empty-scope checks
alongside registration.

## Original handle evidence

Source 03bae593 passed all seven local gates with 4575 tests, 810 skips and 16
snapshots. CodeScene checked all five changed modules without findings. All 40
worker and handle cases passed. The nine replacement cases cover the three
slots at each of release, cancellation and retirement. Each keeps a duplicate
of the original open. Each restores that description after refusal and checks
that cancellation and retirement still refuse. The substitute survives the
worker stack and is closed by the outer fixture. The process case uses another
pidfd referring to the same child. The scope cases use synthetic event
descriptors. The cancellation recorder saw no request.

The original controls reached three releases, three recorded sends and three
retirements. No signal was delivered to a replacement. Polling now checks
registration first and verifies liveness on both sides of the service
observations. This also keeps the check shared at each use. Keep EP-S3 open for
hosted assessment and repeat the inspection series on this predecessor.

## Review 8212762380

- [x] EP-S9. Limit the supervised directory descriptor to acquisition.
  Unlike the events file, it is used only to open the named entry and capture
  the original directory identity. Retain the events file through retirement.
  Preserve the earlier lifetime for the separate capability fixture. Do not
  assume that directory descriptors support epoll.

The nine controls used a scope double and missed the real directory callback.
Exercise the production scope reader on a private synthetic directory with a
recording opener. After acquisition, reuse that slot with an owned temporary
file. Require it to survive the worker stack, and independently verify that the
original directory was already closed on return. Check failed entry open and
ordinary events cleanup as well. The test must fail for an unconditional
deferred close. Retain exclusive ownership during acquisition. This does not
claim to tolerate concurrent changes inside the opener.

Allow 340 net code lines for EP-S7 through EP-S9 within the same modules.
Recheck CodeScene, the worker and handle controls and all seven gates. Reassess
PR151 against the final worker. Keep actual Podman execution closed.

Both private directory controls failed at the substitute file after stack exit
with a bad descriptor. In the corrected supervised path the acquisition stack
closes the directory before returning, including when opening the events file
fails. Both controls then passed. They exercise the real descriptor operations
with a fixture-local directory and synthetic population. Native service
acceptance remains open.

## Hosted handover and review 8213182636

EP-S9 at `09f170646aed967fb862ccbdb1ac75b59133d7ea` passed all seven checks
with 4577 passes, 810 skips and sixteen snapshots. CodeScene checked both
eligible files without findings. CI 52699751849, Act 52699752370 and installed
recovery 52699751854 passed. The latter exercises the cleaner. It cannot
qualify a supervised engine. The descendant inspection plan checks report
correspondence separately. The saved architecture and property checks require
further work before closing EP-S3.

- [x] EP-S10. Generate finite ancestor chains with independent current and
  maximum PID counts including unlimited entries. Admission requires room for
  384 additional tasks at every finite ancestor. Thus permuting ancestors
  preserves admission and an unlimited child cannot hide a constrained parent.
  For effective limits vary the positive period and require precisely twice
  that quota, one GiB, no swap and 256 tasks. Compare against independent
  generated offsets. Reuse the limit tests and update the verification
  inventory. Plant strict equality and missing ancestor faults in private
  copies. Restore each and require the original examples to pass.
- [x] EP-S11. Separate registration and polling commands from observations.
  Preserve repeated original-handle checks, sticky loss, per-slot cleanup and
  polling order. Removing the registration test from a decision permits a
  substituted slot. Require the existing real replacement controls to pass.
  Keep this refactor separate from EP-S10. Repeat EP-S3 gates and assessment
  and carry the tested worker to PR151.

Allow 120 further net lines in existing test modules for these review repairs.
The unchanged system boundary excludes live managers, accounts and engines.

## Refused admission and recovery review 8213510672

The first capacity check can raise after the chain has retained its dispatch
object. A callback that recovered capacity and verified that object succeeded
in the private negative control. The expected refusal did not occur. A check
that merely rejects an unobserved digest after the callback cannot exclude this
path.

- [x] EP-S12 before EP-S11. Make construction inert and spend the phase
  explicitly before validation. Verify the original inputs before binding the
  current worker. A failed check leaves no way to create or verify an admission
  for that dispatch. A callback catching the refusal and returning a valid
  digest must still leave the operation spent, the intent pending and the
  receipt directory empty. Try the same object and another new one after
  restoring capacity. Retain the positive connected-worker controls. Move
  descendant call sites to the explicit command when carrying this change.
- [x] Exercise a first registration loss during verification, then restore
  the slot before attempting release over the still-connected channel. Observe
  permanent refusal before delivery. Preserve release, cancellation, retirement
  and cleanup controls for all three slots. A query that polled first could
  touch a replacement. Make the registration command explicit before each poll.
  Keep real kernel and socket observations.
- [x] Supplement EP-S10 with a single shortfall at each ancestor position
  and otherwise exact floors. Exercise each resource independently. Keep
  unknown capacity and actual native admission outside this generated domain.

Allow a further 100 net lines in existing modules for the new refusal and
restoration controls. Keep the 400-line limit. Review the resulting diff, run
the focused managed Podman tests and repeat the EP-S3 gates. The architectural
change stays within the private harness. No new transport, live service or
engine access follows from it.

### Capacity and recovery results

At 974890f6 the 204 managed Podman tests passed. All seven checks passed with
4579 passes, 810 skips and sixteen snapshots. Requiring more than 384 spare
tasks rejected the exact threshold. Checking only the first ancestor missed the
constrained parent. Both controls passed before and after each fault.

The refused-admission regression accepted the retained worker after capacity
returned on that revision. At af4e2b9c, explicit admission first spends the
dispatch, then validates and only then records the current operation. Both the
retained and new request fail after the refusal. This revision adds exact
control and single-shortfall examples for every position through reversal. All
seven checks passed with 4580 passes, 810 skips and sixteen snapshots.

The verification controls first passed all fifteen handle cases on the prior
polling path. Separate registration refresh from the poll and retain the first
lost registration through cleanup. All fifteen passed again. In a private
export restoring premature admission binding allowed the refused request to
verify. Removing the loss latch let each of three workers receive a release
after the controller had observed loss and restored the original slot. The four
selected tests passed before and after both changes with exact source
restoration. This observation uses synthetic service facts and real connected
children. It establishes no native retirement.

## EP-S13. Persistent observation controls

At fa5f9eba the seven gates passed with 4612 tests, 781 skips and sixteen
snapshots. The direct comparison against 227f6715 passed CodeScene. Restored
handle controls detected loss in all three slots with the latch removed. Early
binding revived a refused dispatch in the private control. CI 52707073377, Act
52707073444 and ordinary installed recovery 52707073471 passed. The descendant
9d6c842e uses the same worker changes. Reviews 8214284236 and 8214429064
accepted these bounded claims.

Review 8214785206 accepts keeping the private exchange, admission and worker
together. The first two feed the single release operation. A generic callback
would still need to enforce mandatory completion. Keep the existing ports. The
saved architecture gate remains separate.

- [x] Document the effects of admission and worker verification, including
  in-memory journal state, descriptor registration and permanent loss.
  Distinguish worker acquisition from inert admission construction.
- [x] Check that the retained inventory registry and session verification
  preserve the names, bytes, identities and modification times in the fixture's
  administrative directory. Repeat normal and inspection reads. Access time and
  the descriptor position can change. This test establishes endpoint equality
  only. In a private copy plant a persistent extra entry separately during each
  observation and require detection between passing controls. Keep the test
  local to the existing inventory fixture.
- [x] Repeat ordered gates and request renewed assessment with the exact
  source revision. See the EP-S3 handover below for results. No native
  authority or shared store access is required.

### EP-S13 observations

The new control covers the original inventory and live session marker in the
real private session directory. It compares all immediate file names, contents,
device and inode numbers and modification times after each call. The pending
checkout must still be present. In separate private copies, appending to an
extra file from registry and from session verification failed the respective
equality checks. Both passed before each planted fault and after exact
restoration. No access-time invariant is implied.

### EP-S3 and EP-S13 handover

At f73a2f94a19063df2a55957f8179b596f4d92a9c against PR147 at
227f6715b162e663e902a96b273087462f761a80, 43 focused tests and all seven local
gates passed with 4613 passes, 781 skips and 16 snapshots. Hosted CI
52713727838, Act 52713728063 and installed recovery 52713727712 passed.
Assessment 8215328349 found no additional defect in the inspected source.
Recheck the outstanding architecture assessment before merge.

The private session tests close their held resources and leave pending stores
registered. Neither those tests nor the installed recovery job retired a real
store. The successor must still establish physical retirement in a disposable
Podman environment. No host account or service is part of this receipt.
