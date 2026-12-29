# Capability command containment and creation observations

The compiler-free fixture remains a prerequisite to roadmap 3.2.3 and 4.2.2,
not their completion. This decision refines the
[managed qualification ExecPlan](../execplans/marathon-managed-native.md). The
application runtime, Cargo guards, cleanup policy and unmanaged packet contract
remain unchanged.

## Local test incident and execution boundary

During uncommitted creation-observer work, the implementation's execution call
moved to a new module. An existing timeout test still patched the former
module. That stale patch allowed the fixed account-creation command to run on
the local host, creating one new nologin account and its home. The test invoked
only creation, with no fixture manager or service startup. This breached the
host-free test boundary. Tests were stopped and the effect checked read-only.
The exact local receipt remains in leased evidence. Cleanup is a separate
live-host action awaiting explicit owner approval; no cleanup is claimed. The
account is never adopted or reused by qualification.

Independent design response
[8176831907](https://github.com/leynos/rust-cleanup/pull/142#issuecomment-8176831907)
rejected a proposed guard conditional on the launcher's name. The accepted
refinement uses a disabled-by-default execution port:

- A new Commands instance has execution=None for every launcher. It refuses
  before command construction, including during collection or in a fresh Python
  process without pytest plug-ins.
- The admitted standalone driver installs bounded_execution only after the
  authentic job/source/workflow, fresh-head and resource checks available
  before creation, and after reading the controller's UID and cgroup facts.
- The fixture-specific controller-boundary check still follows fresh account
  binding and precedes manager/service startup. It cannot precede discovery of
  the new UID.
- The execution port remains available through owned lifecycle recovery, then
  is revoked in finally on return, error or interruption.
- Tests inject explicit fake ports. An autouse session fixture additionally
  binds only the capability launcher to an absolute, nonexistent programme in a
  private test task. It validates directory kind, canonical path, ownership,
  permissions and launcher absence, then restores its caller on teardown.
  Wheel, Cargo, mount and user-service launchers retain their own bindings.

Proof sketch: default construction grants no execution. The real port is
installed at one admitted composition point and removed by its surrounding
finally. Each pre-grant fault leaves it absent; lifecycle interruption still
passes through revocation. A changed programme name does not supply a port. The
private missing launcher is an independent test fallback, not admission. An
individual stale mock therefore cannot authorize a host command.

This port is confined to the existing fixture's fixed commands and three output
strategies. It reuses installed_capture, run_without_output and the creation
observer. It has no CLI callback option, extension registry or product cleaner
role. A repository sweep found no existing equivalent of the required disabled
fixture execution boundary. The separate CmdMox helper owns only explicit
capability-test interception, with an absolute private shim, stable parent
identity, the pinned shim target and an exact unconsumed mock with passthrough
disabled. Missing, mismatched or replaced inputs fail before the subprocess
dispatcher. Controls place execution traps behind those checks.

## Observe only the verified no-output creation path

The first two actual hosted attempts failed at the initial 20-second creation
deadline. The second used actual discarded output, excluding inherited capture
pipes for that attempt. Neither failure identifies the cause of the earlier one
or proves which process remained pending. Both failed packets are retained in
the [repair receipt](managed-capability-command-repair-2026-12-29.md).

Independent response
[8176100910](https://github.com/leynos/rust-cleanup/pull/142#issuecomment-8176100910)
permits a strictly scoped internal event observer only on the pinned Cuprum
0.1.0 no-output branch. The external-observer refusal and every captured
inspection guard stay in force. Both capture and echo are false; the branch
uses DEVNULL and constructs no stream consumers. A real large newline-free
producer and a stream-consumer trap exercise this exact distinction.

The observer retains at most three plan/start/exit scalar records and four
bounded error categories. It stores no lines, inherited environment, arbitrary
locals or process-tree inventory. The start hook cannot raise into Cuprum's
post-spawn, pre-wait gap: its narrowly qualified exception boundary records a
failure, which refuses ownership after the command returns or is cancelled. The
exception is permanent for this pinned library contract, not a temporary
suppression of an unexamined error.

A start PID alone is insufficient. The observer opens its pidfd and performs a
non-reaping own-child check using P_PIDFD, WEXITED, WNOHANG and WNOWAIT. The
[waitid manual](https://man7.org/linux/man-pages/man2/waitpid.2.html) defines
the child relationship, immediate-return option and preserved wait status. The
[pidfd_open manual](https://man7.org/linux/man-pages/man2/pidfd_open.2.html)
explains the PID-reuse and competing-reaper limits. This controller launches
one command at a time, with no concurrent child launcher in the synchronous
binding window. A reaped, foreign, substituted or unavailable identity stays
unknown. This is a qualification-specific precondition, not a general PID-race
proof.

Immediately before deadline cancellation, the observer polls only that held
original descriptor without waiting and updates bounded in-memory fields. There
are no file reads or diagnostic subprocesses inside callbacks. As with the
existing deadline, normal scheduling and the documented non-blocking callback
operations are timing assumptions. Observer errors cannot replace the deadline
or prevent command cancellation. The original descriptor is closed and the
observer detached on every exit. Late callbacks cannot alter detached evidence.
A close error is unknown, never reported as successful closure.

A missing start event does not establish that no child was created. Direct
process exit does not establish account creation or descendant retirement. The
direct env/sudo process is not identified as a useradd descendant. These
observations grant no account ownership, Cargo exclusion or deletion authority.
They are retained only in failed evidence. The M1a.4 checkpoint used result
version two and command-vector version one; diagnostic extras in a rehashed
positive packet are rejected. M1a.5 deliberately versions the new source/home
and precondition evidence as described below. The packet envelope remains one.

## Verification and qualified analysis exceptions

Host-free controls cover default denial, fresh subprocess imports, stale mocks,
pre-grant faults, recovery interruption and revocation. Actual disposable child
processes cover output discard, original pidfd sampling, interruption,
immediate exit, actual descriptor closure and a stalled asynchronous observer.
Injected faults cover unavailable or substituted identity, callback failure,
event bounds and late calls. These establish their stated local contracts, not
physical user-manager acceptance or universal race freedom.

The Vulture entry-point names are limited to the two actual autouse fixtures;
their bodies and other helpers remain checked. The session binding is verified
by the host-isolation controls. The module observer fixture checks restoration
on every diagnostic case, including exceptions. No global dead-code threshold
changes.

The sole new duplication exception covers the two-line inactive return guard at
the event and pre-timeout callback boundaries in managed_creation_diagnostic.
They have different exception and evidence semantics and must independently
refuse late calls. A shared guard wrapper would add callback machinery around a
scalar state check. The pinned detector reports these as unnamed fragments;
function-qualified selectors cannot match them. The exact file is therefore the
narrow supported scope. Independent late-event and late-deadline controls
detect omission of either guard. No duplication threshold is changed.

All project gates and a fresh exact-source hosted attempt remain required.
Independent downloaded packet verification must establish actual fixture
liveness and original retirement before M1a can complete. Managed Cargo, owner
loss, many-agent cost, installed cleaner-service acceptance, release and
production deployment remain separate obligations.

The pre-existing import-only duplication family now names the two capability
interface-import blocks and the newly ranked manifest import block explicitly.
Those locations contain type dependencies, with no duplicated runtime logic.
The existing import-facade follow-up remains in force; no broad glob is added.

## Source checkpoint evidence

The [bounded receipt](managed-capability-containment-controls-2026-12-29.json)
binds the gate tree and all changed Python/configuration bytes. Ordered local
formatting, type checking, lint, tests, audit, Markdown/spelling, Nixie and
staged CodeScene passed. The full suite reports 4,300 passing tests, 810
explicit skips and 13 snapshots with two workers. No optional native lane is
claimed from those skips. The source slice has seventeen new modules, 4,208 net
added Python lines and no changed Python file above 380 lines.

Five actual mutations detect omitted default denial, lifecycle revocation,
late-event refusal, late-deadline refusal and pre-cancellation sampling. Each
has passing before/after controls and the expected failing mutant; all four
modified files were restored byte for byte. A full-suite failure also exposed a
test reading a real existing home path. Its creation-fault history now injects
exact absent account paths and asserts whether creation was reached; the host
fixture remains protected and unchanged.

Historical downloaded mount and sweep logs at merge revision
`2c7a23d1e9445a10fb358d06b83e87aded2b5ee4` report sixteen and forty-six passing
cases respectively. The mount cases cover ext4, XFS and btrfs under
strictatime, relatime and noatime, plus bind mounts and subvolumes. No
downloadable artefacts exist for those runs. Log digests and exact revisions
are retained separately; these historical logs do not qualify the current
managed candidate.

The receipt was added after the source gates with every recorded source hash
rechecked. Documentation gates must pass after staging this receipt. Physical
M1a acceptance, M1b and M2 remain open, as does the local account cleanup
decision.

## Minimal source home and complete failed-start recovery

The third failed probe, run `52478614458` at `160db6d9`, has independently
verified artefact digest
`5816d84896fbbaad1e0fde7b611b1ede53996ec23ffa03dd008b81b3e527fa86`. Its
nine-member packet reports a bound original direct child still live before
cancellation, then descriptor closure, with no observer errors. Creation
remains unknown. The
[runner image report](https://github.com/actions/runner-images/issues/13048#issuecomment-3327155375)
supports substantial default skeleton copying as a plausible cause generally;
it does not diagnose this VM. The 20-second deadline stays unchanged.

M1a.5 uses a committed inert marker as the entire initial skeleton. The
argument is absolute and derived from the verified checkout. Source identity,
selected Git bytes, exact members, no links and no ACL/xattrs are checked
before the execution grant, at dispatch and after successful creation.
Read-only prefix opening allows mounts above the explicit checkout/home
boundary. The existing destructive opener is unchanged; source descendants and
the marker retain device checks within their explicit boundaries. The admitted
single-consumer VM and unchanged source during the external copy are explicit
assumptions.

The new home must be observable through the unprivileged controller and contain
exactly the pinned marker. Inaccessible or unreadable evidence refuses before
account ownership. No home permission is widened and no privileged reader is
added. Actual initial mode is recorded; the positive inert fixture's required
readability is a qualification condition, not a production home policy.
Package/binary/configuration and known pre/post-hook observations audit the
selected Ubuntu account tool. Unknown hooks or package revisions refuse.
Account databases, subordinate IDs, logs and mail-spool effects remain within
the admitted disposable VM; the skeleton does not bound every useradd effect.
Upstream shadow 4.13 informs the audit without asserting patched-build identity.

The standalone controller records one Python/native task, no existing direct
child and default SIGCHLD handling after preflight commands and again directly
before creation. An internal pre-spawn hook inspects the actual running CPython
loop and its pidfd watcher; threaded or unknown watchers refuse before spawn.
External hooks remain refused. The later start observer still cannot escape the
post-spawn/pre-wait cleanup gap. Non-blocking synchronous operations and normal
scheduling remain timing assumptions.

After a service start was attempted, recovery tries service stop, owned slice
stop, manager stop and linger disable independently. Errors and interruptions
retain each outcome. Interruption propagates after the remaining bounded
attempts; none of their returns proves retirement. The real execution port
still revokes in the driver's outer finally.

Result version three adds the closed fixture/source audit, copied marker and
actual watcher preconditions. Command vectors become version two, with fixed
absolute skeleton and home arguments. Independent verification requires the
checkout path from the actual job checkout/log in addition to source/runtime
pins; it must not learn that independent pin from the packet. Rehashed wrong
skeletons, missing markers, diagnostic extras, threaded watchers and unexpected
hooks are negative controls. Historical failed packets retain their original
versions and failure status. These source changes still require the complete
gates and fresh hosted physical acceptance.

The M1a.5 clone pass reuses one stat projection for source and home identities,
and reuses the existing owned-marker fault actions rather than duplicating
them. A separate atomic follow-up moves that test helper into fault_support.
The only new analysis exception is the exact checked_run/managed_capability
TYPE_CHECKING import pair. It covers command-interface imports, with no runtime
logic and no threshold change; the existing import-facade follow-up applies.

The [M1a.5 source receipt](managed-capability-home-controls-2026-12-29.json)
binds the retrievable checkpoint tree, exact source bytes, eight final mutation
controls and all eight ordered local gates. The full run reports 4,346 passing
tests, 810 explicit skips and 13 snapshots with two workers. Six mutated files
were restored exactly. The receipt's source commit exists on the published
branch; the receipt itself is a documentation-only successor with source hashes
rechecked. This remains source evidence until the fresh hosted attempt and
independent packet verification establish physical retirement.

Independent response 8181201615 verified the retrievable source tree and found
three remaining refinements: unexpected recovery exceptions, intermediate
source-component policy and live/packet copied-home mode alignment. The M1a.5
receipt remains evidence for its recorded checkpoint. The next physical attempt
stays on hold while these refinements are implemented and rechecked. The image
audit does not independently bind the observed binary to its package version.

## Refined source checkpoint before the fourth hosted observation

The
[source refinement receipt](managed-capability-refinement-controls-2026-12-29.json)
binds source `3f574e4a` and its exact tree. Independent source response
[8182430586](https://github.com/leynos/rust-cleanup/pull/142#issuecomment-8182430586)
finds no remaining blocker within the three reviewed corrections. The reviewer
inspected source and tests; it did not run tests or mutations, inspect a VM or
verify a downloaded packet. The source gates report 4,356 passing tests, 810
explicit skips and thirteen snapshots. Four actual before/red/after controls
detect the missing protections, and every mutated source is restored. The older
eight mutations remain historical evidence at `283049df`.

Recovery now tries every owned action and preserves the original interruption;
its pure failure-priority refactor matches 1,029 bounded histories. The source
check validates UID, mode and xattrs on each held directory from checkout to
skeleton. Intermediate identities are not retained between calls: stable
checkout ownership remains an explicit assumption. Tests establish writable
component refusal; foreign-UID and intermediate-xattr controls remain
recommended additional coverage. The live account binding now applies the same
copied-home predicate as the packet consumer before assigning UID authority.
Its mode controls use real owned directories and explicitly synthetic account
validation, with the command port trapped. The shared marker fault helper now
belongs to existing fault_support and preserves its original body.

All three previous hosted observations remain failed. The next milestone must
run a fresh compiler-free hosted observation, independently pin its caller
checkout and verify the closed downloaded packet. Actual liveness and original
process/scope retirement remain necessary. Neither this receipt nor the source
review completes M1a, managed Cargo, a release or a production rollout.

## Fourth hosted observation: copied-home attribute refusal

[Run 52502593449](https://github.com/leynos/rust-cleanup/actions/runs/52502593449)
observed candidate `70613959`. Creation returned zero with actual discarded
output, so the earlier creation deadline did not recur on this attempt. The
bound source has no attributes, but observation of the copied home refused
unknown directory attributes. Attribute names were not retained, so their class
and effect remain unresolved. Account authority was never assigned and no
manager or service command ran. Both native steps were skipped.

The
[failed-packet receipt](managed-capability-attribute-refusal-2026-12-29.json)
records the independently downloaded artefact: nine closed members, every
manifest hash and the 37,547-byte member total checked. Publication remains
false. This is a failed physical observation, with no retirement evidence. The
next diagnostic change must retain that refusal and report bounded names from
the same held descriptor, without reading attribute values, changing
permissions or attributes, adding a privileged reader, or granting ownership.

## Owner-directed fixture isolation and incident retirement

The owner requires disposable Podman containers for account-creation tests,
using the existing estate patterns. Further bare-host fixture execution is
suspended while the container adapter and provenance contract are reconciled. A
rootless engine preflight is not evidence that private systemd boot, account
binding or retirement works. Container qualification and host acceptance must
remain distinguishable.

After explicit owner authorization, the accidental account, its private group
and its six-file owned home were removed following exact identity, inactive
manager, mount and task-absence checks. Their absence was verified. One empty
mail spool outside the approved home remains preserved. Earlier receipts record
the then-pending cleanup state; this later disposition supersedes that status
without rewriting their evidence subjects. Private identities and operation
receipts remain in leased recovery evidence.
