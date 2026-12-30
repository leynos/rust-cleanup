# Isolate compiler-free account witnesses in rootless Podman

Status: IN PROGRESS. Roadmap 3.2.3 and the managed acceptance prerequisite for
4.2.1. This is a successor to PR142, initially based on its checkpoint
9bb94f78. It does not complete either roadmap item on its own.

## Purpose and observable outcome

A qualification fixture may create a test account only in a disposable rootless
Podman container. The development host and hosted runner retain their original
account databases and user managers. A real positive control starts and stops
one private user service inside the container, then removes only the owned
container. Failed startup, interruption and teardown remain visible. This pilot
establishes a container execution boundary before migrating the existing hosted
capability packet. It must not be reported as installed-wheel, host-systemd,
Cargo, Buildlimits, concurrent or release qualification.

## Conformance basis

The owner explicitly requires Podman for account tests and names khufu,
guildmaster-rpm, buildlimits and df12-ansible as patterns. This supersedes the
bare-host fixture execution in docs/execplans/marathon-managed-native.md. ADR
001 amendments A1-A3, ADR 002, design sections 9.1 and 11 and the Python 3.14
standard-library product runtime remain unchanged. Qualification helpers may
reuse the existing development dependencies, Cyclopts, Cuprum and CmdMox. All
tests remain in tests/, following AGENTS.md rather than the older scripts/
test-location example in scripting-standards.md.

## Context and orientation

No existing Podman runner exists in this repository. The existing
installed_capture.captured and checked_run deadlines provide bounded command
execution and output; installed_contract.require supplies refusal checks. The
hosted capability entry point authenticates a VM and currently invokes commands
directly there. It cannot simply be run in a container with copied Actions
flags and called independently authenticated. Keep that path disabled for real
account fixtures until its evidence contract is migrated.

Reference snapshots inspected read-only on 29 December 2026 are khufu c8a06141,
guildmaster-rpm 14d4219b, buildlimits 357acc3f and df12-ansible a2bb47c0.
Khufu's open rootless/image-identity PRs, including #78 at 4286a13b, were
consulted separately from main. Guildmaster supplies the strongest systemd
fixture: immutable image inputs, rootless preflight, private cgroups, unique
names, build serialization, captured failure diagnostics and exact retirement.
Ansible supplies private logind/user-manager bootstrap and bounded fixture
scheduling. Its fixture-local PAM modifications are not stock distro acceptance
and must not be copied silently. Buildlimits shared admission and the existing
neutral handoff remain separate; a container-local slot does not establish host
admission or replace the #138 agreement.

The actual guildmaster preflight passes on this host: Podman 5.8.9, rootless,
cgroup v2, systemd manager, crun, reachable user manager, subordinate UID/GID
ranges and delegated cpu,memory,pids. SELinux is absent. No container boot or
private account witness has yet executed. The pinned Rocky base is not cached.

## Constraints

Use a rootless engine only. No rootful or privileged fallback, host PID or
cgroup namespace, host systemd socket, host writable root, blanket SELinux
label disabling, host package install, or host account command is permitted.
Missing prerequisites fail explicitly without repairing the host. No account
fixture may run outside a verified owned container, including on CI runners.

Use one fixed digest-pinned base, one unique name and one admitted fixture at a
time. Root inside its user namespace is allowed; host root is not. Use a
private cgroup namespace, systemd as PID 1, finite memory/process/CPU limits,
and bounded command deadlines. Do not mount the checkout writable. Build output
belongs in the fixture worktree; retained logs and receipts belong in the main
checkout's finite leased scratch. Preserve failed evidence.

Do not delete images, volumes, unrelated containers or another task's scratch.
Only an exact captured container identity belonging to this attempt may be
stopped or removed. Mark creation pending before dispatch, so interruption
between create and response does not lose recovery responsibility. Capture
bounded diagnostics before teardown. Never claim teardown from command exit
alone: verify absence of that original container. Preserve original failures
and report cleanup failures together.

## Verification plan

The confinement invariant is that no account or manager command is passed to
the host executor: every such command is a fixed Podman exec argument vector
after container identity, namespaces and boot are checked. CmdMox tests must
trap every external boundary and fail if an account command escapes. Pure
argument checks also reject unsafe runtime state. A real container witness is
mandatory; mocks alone do not discharge this invariant at the OS boundary.

The ownership invariant is that all teardown actions name the captured ID,
whose labels and name match this attempt. A timeout during creation records
uncertainty; query the exact random name, verify ownership, and recover or
report incomplete recovery. No broad prune or label-wide deletion is allowed.
The engine is assumed to report its own state truthfully; this is a local
qualification tool, not protection against a malicious container engine.

The lifetime invariant is that completion requires the private service to
retire and the container to be absent. Exercise successful, startup-refused,
command-failed, interrupted and cleanup-failed histories. Process removal must
be checked with the engine, separately from account database checks inside the
fixture. Container cgroup isolation is a Linux/Podman assumption verified by
actual inspect/proc observations, not a universal race proof.

The evidence invariant is that the exact candidate, image digest and image ID,
Containerfile digest, Podman/systemd versions, rootless/namespace facts,
commands, outcomes and teardown are retained. Changed or missing evidence
fails. Container userspace evidence cannot satisfy native host filesystem,
installed-service, shared Buildlimits admission or rollout obligations.

## Tolerances (exception triggers)

Against 9bb94f78, exclude ExecPlans from size budgets. Allow at most 900 net
lines of executable Python/test/build code, 160 configuration lines and 300
non-plan documentation lines. No code file may exceed 400 lines; at most four
new Python modules. Count with git diff --numstat and classify build recipes as
code. This pilot is separate from the large PR142 diagnostic slice, whose
repeated scope refinements motivated a small successor rather than another
expanded parent. Do not add a general container framework or product port. Stop
the affected milestone and record options if the estimate is exceeded; standing
owner authorization permits a justified reviewed revision.

Bound the fixture to one container, two CPUs, 1 GiB memory and 256 processes;
one image build at a time, with a fifteen-minute build deadline and ten-minute
fixture deadline. Check available capacity before admission. Never increase
limits to make a failed test pass without recording the observed need.

## Milestones and recovery

EP-P1 commits this planning checkpoint and obtains an independent design
challenge through the existing PR discussion. Reconcile material findings
before implementation. No Daybreak connector or agent launch is required.
Standing owner approval permits execution without another permission prompt.

EP-P2 implements a bounded compiler-free pilot. Add a pinned Containerfile,
small test-only command/ownership helper and Cyclopts entry point, reusing
bounded Cuprum capture. Start with failing CmdMox tests for rootless refusal,
private namespaces, exact IDs, early create failure and retirement. Add the
minimum implementation. Keep the old account workflow from dispatching direct
host commands; do not trigger another capability milestone while it remains
unmigrated. Recovery leaves logs and the exact incomplete identity visible.

EP-P3 executes the real pilot inside the rootless systemd fixture. Capture host
account identity before and after; do not create a host account to test this.
Verify actual PID 1, namespace separation and the owned container's private
user manager, start/stop a harmless one-shot or holding service, then verify
exact container retirement. Exercise a failed-start and interrupted
positive-control path. An unsupported delegated controller or failed systemd
boot is blocked evidence, not a green skip. Capture actual resource use and
bounded logs; no Cargo builds are admitted in this pilot.

EP-P4 is deferred to a separate successor after real pilot feasibility and a
new provenance design review. It migrates hosted capability admission and
packet evidence; it is not an implementation milestone of this pilot. Bind both
authenticated outer Actions metadata and inner container identity, rather than
pretending container environment flags prove hosting. Preserve failed packets
and public diagnostic privacy. Run full local gates in order before the
milestone push, then inspect hosted evidence and ordinary policy reviews. Until
then PR142 physical acceptance remains open.

## Acceptance scenarios

A proposed scenario, exercised by pytest and the real pilot rather than a new
BDD dependency, is: Given a rootless engine and a private systemd fixture, when
a disposable account starts its private service, then the host account database
is unchanged and exact teardown leaves the container absent.

The refusal scenario is: Given a rootful engine, shared namespace, changed
container identity or unavailable manager, when qualification is requested,
then no account command executes and failure plus bounded recovery evidence
remain visible. A mocked scenario is never the actual OS witness.

## Commands and gates

Run make check-fmt, make typecheck, make lint, make test
PYTEST_XDIST_WORKERS=2, make audit, make markdownlint and make nixie,
serializing full pytest with the existing marathon flock. Use Python 3.14
explicitly. Stage new files before spelling checks. Inspect CodeScene findings
rather than trusting its exit status. Run focused before/red/after mutations
only when no other gate reads the candidate. Restore exact source bytes
afterwards.

## Progress

- [x] 2026-12-29: inspect reference repositories and rootless preflight.
- [x] 2026-12-29: EP-P1 planning checkpoints and challenges 8184584087 /
  8185128233 reconciled; source assessment remains separate.
- [ ] EP-P2: implement and verify isolated execution boundary.
- [ ] EP-P3: execute real owned-container controls and verify retirement.
- [ ] EP-P4: reconcile authenticated hosted integration and remaining scope.

## Risks

Rootless systemd may lack effective delegation despite engine preflight. Treat
this as an actual platform blocker; do not enable privileged fallback. An
immutable Rocky userspace may not package Python 3.14. The initial account
pilot needs no product Python runtime; later runtime qualification must use an
explicit qualified interpreter and cannot silently lower the baseline. Rootless
volume ownership/SELinux can alter observed metadata; capture it and preserve
existing conservative refusal rather than ignoring attributes.

## Surprises & discoveries

The prior real-host experiment created an unintended account before its fake
port intercepted execution. That account/private group/home has been retired
under explicit separate owner approval, with an empty external mail spool
preserved. Default-denied unit execution remains necessary even with containers.

## Decision log

Use a small successor PR for the container boundary rather than enlarging PR
PR142. Preserve both outer Actions provenance and inner container identity as
separate evidence. Choose a compiler-free pilot first because it can falsify
the systemd/delegation premise without Cargo builds or any host account change.
No safety invariant, product runtime dependency or eviction policy changes.

## Outcomes & retrospective

Pending. Preflight establishes only engine prerequisites; no container or
managed acceptance is claimed. Continue eligible guard-stack review while
container work proceeds.

Revision 2026-12-29: initial plan records the owner's Podman direction,
reference patterns, confinement proof obligations and bounded pilot. It leaves
hosted integration explicitly unqualified until a real container witness and
revised provenance contract exist.

### Reconcile independent challenge 8184584087

The reviewer inspected the complete plan and parent workflow/driver, but did
not execute tests, inspect the host or verify reference repositories. All seven
required revisions are adopted; preflight remains prerequisite evidence. Hosted
migration is explicitly a separate successor, not spare pilot scope.

EP-P2a first disables the old host route in both the workflow and driver. The
capability workflow step must return an explicit failed outcome rather than
invoke the driver. The driver's real task-admission function must refuse before
survey, command construction or account inspection; the existing synthetic
tests that replace that boundary remain explicitly fake. Test direct CLI,
direct driver, workflow dispatch and label selections with trapped execution.
No flag may re-enable the host route. Preserve historical failed packet
consumers as history, without accepting a current positive packet.

For interrupted create, an absent name is insufficient while creation can still
complete. Pin local engine execution, exclude remote APIs, and retain creation
responsibility until the creating process and its owned work are proved
quiescent. Only then resolve the exact attempt name to a full ID and matching
labels. If quiescence or identity cannot be proved, report incomplete recovery
and admit no further fixture. Test delayed create after an initial absent
observation, response loss, collisions, replacement and repeated recovery. No
--replace, --latest, broad prune or label-wide removal is allowed.

Before pull, build and run, read actual CPU affinity/quota, memory availability
and ancestor limits, PID limits and statvfs for engine storage, checkout and
scratch filesystems. Require two CPUs, 2 GiB available memory/headroom, 384
available PID slots, and 12 GiB free below 99 percent usage on each relevant
filesystem. Unknown observations refuse. Deduplicate identical filesystems; do
not offset a failed filesystem with space on another. Pull/build network access
is explicit; the running fixture has none. Serialize builds under an owned
flock and capture dynamic package/repository inputs and RPM versions. A timeout
of the existing command helper proves no engine-work retirement. Interrupted
build residue remains unknown until inspected using owned IDs; never prune
unrelated Buildah/Podman storage to make a receipt green.

Pin the resolved engine executable and observe its identity, local connection,
configuration and graph root before admission. Treat the engine and selected
image as trusted inputs; arbitrary same-UID interference is outside the proof.
Bind clean candidate/context bytes, Containerfile hash, pinned base/platform,
resulting image ID and package inputs. Reject image-declared volumes, inherited
credentials and unrequested mounts. Inspect the full original container ID
before account phases, requiring private PID/user/cgroup boundaries, no host
sockets, no writable host mounts, no unexpected privilege or identity change.
The pilot requires no checkout bind mount at all.

Bind the container ID to PID 1 start identity, namespace handles, UID/GID maps,
cgroup path and effective limits. Prove the private manager is ready, then
observe a live holding service with an original process identity and scope
before stop. Verify original-process and scope retirement before container
removal. A no-op or unreadable observation fails; manager readiness is bounded.
Do not modify PAM/logind blindly. Any required image-local adjustment receives
an explicit recipe/review and fixture-specific qualification boundary.

Take bounded hashes/stat observations of host passwd/group files and selected
user-manager state before and after. Export no shadow contents or credentials.
Unavailable observations mean unknown; equality describes those observation
times, not absence of a transient host modification. Real failed-start and
interrupted-run controls are mandatory. Capture the original error alongside
cleanup outcomes, reject success on any unknown creation/lifetime/retirement/
export fact, and test missing/substituted evidence with the actual verifier.

Revision 2026-12-29: adopt all seven independent challenge requirements,
prioritize disabling both real host routes, quantify resource floors, and move
hosted provenance migration to a separately reviewed successor. No actual
container creation is authorized by a successful mock or preflight result.

### EP-P2a source outcome

The old real task-admission boundary now always refuses before survey or
command construction. Both execute and publication use it. Synthetic driver
tests replace that entire boundary explicitly; no flag restores the real route.
The workflow capability step reports failure status 3 rather than invoking an
account driver. Its label and manual selections still select that same refused
step and cannot fall through into unmanaged/native provisioning.

Five targeted cases failed against the old route. After implementation, 85
focused cases pass. The full local source gates pass on Python 3.14.10: 4,360
tests, 810 optional skips and 13 snapshots, plus formatting, types, lint,
audit, Markdown/spelling and Nixie. Staged CodeScene has no introduced finding.
Two actual before/red/after controls independently restore the driver route and
workflow invocation; each fails its intended trap/contract test, then passes
after exact restoration. This is source evidence, not a real container,
workflow dispatch, account, manager or capability qualification.

These gates cover the branch's current 9bb94f78-based source, before forward
integration of the parent's later diagnostic checkpoint. Integrate and verify
the combined tree before a milestone push. The retired-route controls live in
an expiry-bounded recovery task; no account or container was created.

Revision 2026-12-29: record the implemented host-route refusal and its source
and mutation evidence. EP-P2/P3 remain incomplete; actual container feasibility
and original-process retirement have not executed.

### Active-head refusal and restart obligations

Assessment 8185128233 verifies the retired entry points at 3bd70e96, without
running local tests or a container. Hosted negative run 52518041034 reaches
that exact refusal and exits 3; both native steps skip. Publication refuses and
upload finds no packet directory. Only the independently retrieved log is
retained as hosted refusal evidence. No closed packet or qualification result
is claimed. The parent still has an active old route, so its minimal backport
is required before any pilot. Historical refs are not disabled by a new commit;
use only explicitly guarded current heads.

The same review requires durable recovery state and exclusion across controller
invocations. Use one stable, private controller task under the main checkout's
scratch sidecar, with a finite manifest lease and a non-blocking flock reused
from the existing locking primitive. Acquire it before admitting pull, build,
create, run or recovery. Reject unknown, malformed, expired or unresolved task
state. Expiry is review, never deletion authority. Never create another fixture
because a previous controller stopped holding its lock.

Before dispatching create, exclusively write and fsync an intent record and its
parent directory. Bind source/context, engine/storage/configuration, attempt
token, exact name, image ID and phase. Use a fixed per-attempt cidfile and
retain creation responsibility before dispatch. Keep phase evidence append-only
and bounded, reusing installed_lane_output.record plus explicit file and
directory synchronization; no mutable pointer is needed. A future invocation
inventories the bounded attempt set and refuses new work while an intent lacks
verified retirement. A missing/malformed cidfile, absent name or controller
death is insufficient proof of quiescence or object absence.

Recovery may act only on an independently matched full ID after creator
quiescence and ownership are established. If they remain unknown, report
incomplete recovery and retain evidence without pruning or admitting another
fixture. Test controller death after intent, delayed create, missing ID,
substitution, contention and repeated recovery. A hard-death gap may remain an
explicit unsupported recovery case; it cannot become a successful receipt. Real
interrupt controls must still prove cleanup of the known original object.

Keep legacy packet predicates historical-only in the separately reviewed hosted
successor. The pilot will have its own evidence kind and verifier and must not
call the legacy qualified-result path. The current CLI refusal is an
entry-point boundary, not a universal sandbox against code that explicitly
injects a real port. No container or outer Actions flags grant pilot authority.

Read-only observations pin the local Podman executable and identify a Docker
connection override in the inherited environment, without recording its value.
The pilot uses a clean environment and --remote=false; it does not modify the
parent environment. Measured CPU/memory/PID and relevant filesystem floors pass
at observation time; re-read before every admitted phase. Existing engine
containers remain outside this task's ownership and must never be pruned.

Revision 2026-12-29: record the exact hosted negative boundary and require a
durable, exclusive restart journal that preserves unknown creation instead of
trusting lock release or a missing name. No container has started yet.

### Forward integration of the guarded active parent

Adopt parent b1b0f7e8a72b52982159a0450d92219443812330, which carries the same
tested workflow/driver refusal and the colocated route controls. Remove this
successor's duplicated test module. Before further pilot code, its Python and
capability workflow trees are byte-identical to that guarded parent; only the
pilot ExecPlan differs. All historical evidence keeps its subject.

Use this actual predecessor as the counting baseline for the pilot's 900 net
code, 160 configuration and 300 non-plan documentation limits. The original
9bb94f78 comparison includes 248 net inherited Python lines; report that joined
delta separately rather than counting it as new pilot code or hiding it.
Current Python delta against b1b0f7e8 is zero, with no new module. Future pilot
code remains bounded by the original own-change ceilings. This change of
predecessor follows the accepted stack and safety backport, not a change to the
pilot's scope. Full integrated gates precede the merge checkpoint.

Revision 2026-12-29: adopt the guarded active parent, remove duplicated route
controls and make the new exact comparison base explicit before pilot code.

### Restart journal component and bounded successor split

The implemented EP-P2b component contains only closed metadata contracts and a
private filesystem journal. It introduces no engine executor, account command,
container admission or qualified packet. Against guarded parent b1b0f7e8 it
uses three new Python modules and 671 net Python lines, 13 configuration lines
and one verification-inventory row. The 900/160/300 own-change ceilings remain
unchanged. The inherited delta against 9bb94f78 remains separately visible.

The remaining real runner needs command boundaries, image construction,
inspection, process/namespace observations, bounded service execution,
interruption recovery and corresponding tests. The approximately 229 remaining
code lines cannot credibly contain those obligations. Splitting the actual
runner and its real controls into a successor keeps the accepted implementation
scope and verification intact. Expanding this PR again would obscure the
journal's review boundary; removing tests would weaken it. Under the owner's
standing authorization, use the split after independent challenge, with EP-P2b
as this PR's component deliverable and EP-P2c/EP-P3 in the immediate successor.
EP-P4 still belongs to the later hosted-provenance successor. The encompassing
pilot and roadmap tasks remain incomplete until their actual witnesses exist.

The journal reuses lease_lock.flock_descriptor and close_all, bounded_reads,
installed_lane_output.record, the existing bounded reader, private identity
checks and durability.sync_directory. No equivalent durable pending-creation
journal existed in the repository survey. Its scope is this qualification
fixture only; it is neither a product API nor a general container framework.
Pure record validators never grant engine authority. The future runner must
supply real normalized engine/configuration/storage and lifecycle observations;
setting absent/quiescent flags in a test does not establish those facts.

Every operation checks the original held lock descriptor against its live name.
Released references refuse. Pending or malformed history blocks new admission,
including after controller exit; recovery cannot begin new work. Intent bytes,
the attempt directory and its parent are synchronized before dispatch could
occur. Partial writes are preserved and block progress. Known retirement may be
recorded after lease expiry, but expired admission always refuses. Unknown
creator quiescence is an explicit unresolved recovery condition. These checks
assume cooperative same-user fixture code and a stable private task root; they
are not universal protection against malicious engine or same-user mutation.

The focused suite has 27 cases. Missing-module red preceded implementation;
lock substitution and history overflow produced additional failing regressions.
File/directory synchronization faults exercise actual private metadata writes.
The independent literal-ID property covers malformed and different valid full
identities. The generated-property inventory gate caught its missing row; the
row is now present rather than suppressing that gate. Final source gates on
Python 3.14.10 pass: 4,401 tests, 810 optional skips and 13 snapshots, plus
formatting, types, lint, dependency audit, Markdown/spelling and Nixie. No
introduced CodeScene finding was reported. Mutation results and the independent
source/split challenge must be recorded before component completion.

Revision 2026-12-29: bound this PR to the restart journal, preserve all actual
pilot obligations in an immediate successor, and record the source evidence
without claiming an engine, account or systemd witness.

Nine actual before/red/after controls all reject their defective behaviour and
restore exact helper bytes: pending admission (three failures), omitted creator
quiescence, different full ID, replaced lock, unacquired flock, omitted file
sync, omitted directory sync, history overflow and insufficient lease margin
(one failure each). Positive controls pass before and after every mutation. No
real engine or account command is involved. Independent source and split
assessment remains pending; these results do not complete the encompassing
pilot.

### Reconcile journal assessment 8188056563

The independent source assessment accepts the component/successor split and
finds two real omissions. A long-held controller uses a stale admission time; a
readable retired.json can survive a failed file or directory synchronization
and currently be accepted on restart. Neither finding involves an active engine
or host-account path. The prior 27-case result did not cover these histories.

Change the private controller API to accept a trusted clock callable and read
both clock and lease again at every begin. Update every test caller together;
no timestamp compatibility wrapper is needed. Expired recovery remains separate.

Before accepting any readable retirement on admission, revalidate its closed
identity and synchronize the existing retirement file and containing directory.
A continuing synchronization failure must fail admission, including after
reopening. Once synchronization actually succeeds, those already validated
bytes have their required durability; record this as recovery of metadata, not
a successful earlier retirement operation or fresh engine observation. Do not
add a visible commit marker whose own failed synchronization repeats the same
defect. The original failed operation remains a failure in its caller's
receipt. This relies on the already declared trusted observations and private
stable root, not a claim of malicious same-user race protection.

Extend the actual fsync fault cases to retirement and reopening, and inject a
clock that advances while the lock is held. Include negative controls omitting
the renewed lease check and the admission-time synchronization. The existing
900-line own-code ceiling remains sufficient. A fresh source assessment must
challenge the recovery semantics before this component is considered complete.

Revision 2026-12-29: retain failed synchronization as an admission blocker
until actual durability is re-established, and replace stale admission
timestamps with fresh trusted-clock observations.

### Withdraw sync retry and require fresh lifecycle confirmation

Assessment 8188211024 correctly rejects retrying fsync on cached bytes after a
writeback error. Linux can report the error once while marking affected pages
clean; a later successful synchronization need not rewrite them. Opening a new
descriptor after the writer closes can also miss the writer's error history.
The proposed retry-only recovery is withdrawn and is not a source acceptance.
The first corrected retirement regression does reproduce the published defect;
an earlier arrangement stopped at the pending-state guard and was corrected
before using it as evidence.

Use the actual exclusive writing descriptor through complete write and fsync,
then close and sync the directory. Reuse the bounded serializer in
installed_lane_output.record with an explicit same-writer synchronization
option, rather than closing and reopening its file. Failure at any stage
remains a failed operation; do not retry sync as proof of data recovery.

Readable retirement records are historical observations, never fresh authority
after reopening. Each controller starts with an empty confirmation set. Only a
successful retired call, supplied fresh original-ID/creator-quiescence/absence
observations by the trusted runner, can confirm an attempt in that controller.
It writes an exclusive new retirement generation through the actual writing
descriptor and synchronizes its directory before confirming. Bound generations
to eight per attempt; preserve every generation, and refuse malformed partial
history or exhausted capacity. No overwritten records, deletion or cached
confirmation is allowed. Unknown creator state is still unresolved.

Entering a controller acquires exclusion only. Move new-work refusal to begin,
which checks every historical attempt's current confirmation and then re-reads
clock and lease immediately before writing new intent. A normal controller may
freshly confirm old known objects before beginning; recovery mode cannot begin
and may retire known objects after expiry. Change all private callers/tests
together. The future executor must derive one stable root and must never start
engine work before begin returns. Restart loses confirmations even after a
successful retirement; that deliberately requires fresh lifecycle observations.

Add the cached-readable/error/later-successful-sync/lost-record deterministic
history as a model, separate from real metadata fsync faults. It must refuse
admission without fresh confirmation. This is not native storage-crash testing.
All successful storage operations still rely on ordinary kernel/filesystem
semantics and a stable private root. No universal storage guarantee is claimed.
Keep the unchanged own-code ceiling and obtain source reassessment.

References: [Linux VFS writeback error handling][writeback] and
[filesystem maintainer discussion][retry].

[writeback]: https://www.kernel.org/doc/html/latest/filesystems/vfs.html
[retry]: https://lists.openwall.net/linux-kernel/2020/09/08/1467

Revision 2026-12-29: withdraw retry-only storage recovery, retain writer error
history, and require current lifecycle confirmation across controller restarts.

Protocol challenge 8188446016 accepts implementation under its explicit
assumptions. Fresh inspection and authorized recovery may run while the
controller lock is held before begin; new fixture preparation or creation may
not. The runner must establish actual lifecycle facts, not copy historical
flags. The existing bounded receipt serializer gains an opt-in same-writer
synchronization path, preserving its exclusive write and size limit. It is
reused by this journal only; unrelated packet writes retain their existing
policy. This avoids a second serializer or error-swallowing write wrapper.

### Fresh-confirmation implementation evidence

The revised source passes 33 focused cases. Complete source gates pass
formatting, types, lint, 4,407 tests / 810 optional skips / 13 snapshots and
dependency audit; the first documentation gate correctly rejected American
spelling in the new test. Correct that spelling in both the injected error and
matching assertion before repeating final gates. No skip or dictionary
suppression is introduced.

Thirteen actual before/red/after controls reject pending admission, absent
quiescence, wrong full ID, replaced lock, unacquired flock, omitted writer file
sync, omitted directory sync, history overflow, insufficient lease margin,
stale clock, historical confirmation, failed-confirmation reuse and loss of the
writing description. Failure counts are 3/1/1/1/1/2/2/1/1/1/1/1/1; every
positive passes before and after, and all three helper files restore exactly.
The cached-writeback loss remains an explicitly deterministic model; real
metadata sync faults, access modes and actual kernel flock remain separate
observations. No engine, account or systemd fixture has executed.

Against guarded parent b1b0, own Python code is 879 net lines across four new
modules plus the existing serializer enhancement, within 900. No module exceeds
400 lines. The fresh confirmation set is controller-local, lost on restart and
revoked before any new confirmation attempt. Eight preserved retirement
generations are an explicit availability bound; exhaustion refuses. The next
source assessment and final exact-source gates must clear before completion.

Final revised-source gates now all pass on Python 3.14.10: 4,407 tests, 810
optional skips and 13 snapshots, plus formatting, types, lint, dependency
audit, Markdown/spelling and Nixie. The spelling correction changes the
injected error and its matching assertion together. The three helpers retain
the exact bytes restored by all thirteen controls. Source inspection remains
pending; physical pilot and hosted provenance milestones remain open.

### Adopt the qualified coverage-prefix repair as the immediate predecessor

PR149 at ca1e6276cf44ef3755bacee2a3eaef26968b5b68 is a separately scoped repair
based on this pilot's existing PR142 boundary. Whole-plan assessment 8192975667
finds all three prior findings addressed with no further in-scope
implementation defect. Exact CI 52566688373, Act 52566688333 and
installed-cargo 52566688423 pass. Local gates pass 4,375 tests, 810 skips, 16
snapshots; five actual faults each fail one intended assertion with exact
restoration. This is synthetic CLI refusal evidence, not physical/native
qualification, and pytest branch instrumentation remains unavailable.

Forward-merge that exact tested repair into this journal layer, preserving both
histories. Retarget this PR onto PR149 so the prefix correction stays separate
and the journal's own code budget is measured against the actual immediate
predecessor. No journal/helper behaviour, product source or safety condition
changes. The repaired CLI tests must still refuse before any account/service
command and must copy all required private imports. Retain the stronger fresh
confirmation protocol at current journal head
e354ba319e203361d41f70f99efcd7f816db45ea; do not restore its older retry-sync
proposal or cached-confirmation authority.

Run the full seven gates with serialized two-worker pytest and inspect
CodeScene before the integration milestone push. Check that own journal source
bytes match the previously cleared source, and record new exact head/base and
hosted results separately. Then the journal-controls successor may adopt this
combined predecessor; the physical runner remains a later dependent layer. The
original 900-code-line own budget and remaining pilot obligations stand. No
engine, account, service or container fixture is dispatched by this adoption.

Revision 2026-12-29: make the qualified prefix fix the immediate predecessor
before resuming journal/control/runner integration. This is an adoption plan,
not completion of the physical pilot or whole-roadmap acceptance.

Integration challenge 8193142032 accepts the adoption subject to the actual
combined qualification. The forward merge retains exact journal, contract and
serializer bytes from e354ba319e203361d41f70f99efcd7f816db45ea and exact
capability test/snapshot bytes from ca1e6276cf44ef3755bacee2a3eaef26968b5b68.
The PR now targets that repair branch as its immediate predecessor. Its own
Python delta remains 879 net lines, below 900, with no new product behaviour.

All seven local gates pass on Python 3.14.10: 4,408 tests, 810 optional skips
and 16 snapshots; CodeScene has no introduced finding. The combined copied CLI
therefore exercises the preserved serializer/durability imports and its refusal
boundary. Gate receipts remain in managed-native-dec28 under their original
subjects; new continuation evidence uses the separately leased
marathon-qualified-dec29 task. Exact post-publication hosted results remain a
separate checkpoint. The master physical pilot is still incomplete and no
engine, supervisor, account, service or container fixture was started.

## EP-P2b. Carry the current coverage parent

- [x] The 63de0827 journal rehearsal with #149 at 62431479 has one
  configuration conflict between independent duplication families. The updated
  parent also counts the generated functions, so recheck the total with the
  managed inventory property included. The original admission, immutable
  publication and failed synchronization contracts still apply.
- [ ] Join the settled #149 repair without rewriting either branch. Retain
  the reviewed families separately and compare their membership with the actual
  lint report. Preserve the exact five journal, serializer and test files
  against 63de0827. Require the rest of the Python sources, snapshots and
  runtime to match the joined parent. Stop if the serializer changed upstream.
  No new abstraction or physical authority follows from the join.
- [ ] Exercise the journal and recovery suites, copied command prefix and
  refusal tests and generated inventory discovery. Require the inventory count
  to fail with the previous total. Repeat the seven ordered gates and CodeScene
  against the predecessor. Record hosted CI, Act and ordinary recovery
  separately. Verify the resulting source before handing over to #148. Keep
  actual container and service acceptance open.
