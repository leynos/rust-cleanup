# Run the private systemd pilot through rootless Podman

PR147 delivers EP-R2a metadata for roadmaps 3.2.3 and 4.2.1 on PR148
b0955d4e4844cdeb9ebde76071866bb135a84095. The following pilot programme
includes successor obligations. The final split and review responses below
define the current source boundary. No engine operation is enabled here.
Standing owner authorization covers revision and execution without a new prompt.

## Purpose and observable outcome

Create one owned rootless container, demonstrate a private account's actual
user manager and live holding service inside it, and verify their retirement
before removing the exact original container. Development-host account files
and manager identity are observed before and after. Failed startup and
interruption must produce failures with retained cleanup evidence. An actual
unsupported platform refuses; mocked success cannot qualify it.

This is EP-P2c and EP-P3 of marathon-podman-capability.md. PR146 delivers the
restart journal only. Hosted provenance migration remains EP-P4 in a later PR;
this pilot grants no Cargo, Buildlimits, installed-wheel, production-systemd,
release or deployment acceptance.

## Conformance basis

Preserve ADR 001 A1-A3, ADR 002 and design sections 9.1 / 11. The owner's
Podman direction and named repository patterns govern fixtures. The pilot
master plan at parent 20f270 records independent challenges 8184584087 /
8185128233 and the journal/successor split. A focused source challenge must
reconcile this plan before implementation. Daybreak tools and agent launches
remain unused; source review uses the existing PR discussion under the
PR-babysitting skill.

Reuse guildmaster-rpm 14d4219b's fixed digest Rocky base and minimal
systemd/dbus recipe, private namespaces and exact cleanup, without running its
TMT suite. Khufu 4286a13b informs immutable engine/configuration observations.
Ansible's fixture manager bootstrap informs bounded readiness; no silent PAM
workaround. Buildlimits 357acc3f supplies no substitute for real shared
admission. Product Python remains3.14 standard-library only; test tools use
existing dependencies.

## Context and implementation survey

No existing Podman executor is present. Reuse installed_capture.captured and
logged for bounded streams/deadlines, the existing Cuprum catalogue mechanism,
installed_contract.require, installed_lane_output.record, private filesystem
identity and managed_capability_budget.observe. Reuse the new journal's one
non-blocking controller lock; do not introduce another lease convention.

Add narrowly scoped test helpers for fixed engine commands, inspection and
pilot composition, plus a Cyclopts entry point and focused tests. Keep every
helper under 400 lines. New abstractions are qualification-only, with no
generic engine backend, product port or command injection from the CLI.
Document this reuse boundary in the developers' guide.

## Constraints

Use absolute /usr/bin/podman, pinned by descriptor metadata and SHA-256, with
--remote=false and an explicit clean environment. Do not inherit DOCKER_HOST,
CONTAINER_HOST, authentication, SSH agents, engine connection overrides or host
credential mounts. Observe engine version, rootless mode, storage/config
identities and content digests before admission and after phases. The selected
local store is private to one case. Never use or prune the default store,
change global configuration or touch unrelated objects. One immutable base
digest and recipe define image input; retain actual resulting image ID and
inspect it independently.

The journal intent must precede image preparation and any create dispatch. Its
image hash binds the exact base-plus-recipe input, rather than a not-yet
available derived image ID. The separate append-only pilot receipt binds that
input to the actual derived full image ID before create, then the full original
container ID. This refines the master's earlier image-ID wording; it does not
permit an unbound runtime image. Challenge this ordering and evidence contract
before adopting it. Engine identity includes executable and canonical observed
configuration/storage facts, not a binary hash alone. Persist the bounded
normalized facts in the separate receipt with hashes, never credentials.

Acquire the existing journal lock before pull/build/create/recovery. A pending
preparation or creation prevents another invocation from starting. Unknown
builder/creator quiescence cannot be cleared by absence of a name or exit of a
controller. Hard-death recovery may remain explicitly unresolved. Record known
quiescence only after actual bounded process completion and fresh owned object
inspection. A command timeout alone is insufficient. If the reused command
runner cannot establish this, retain pending state and refuse retry; do not
claim retirement or launch another preparation.

No host account, package, PAM, logind or existing manager/unit modification is
permitted. A task-owned transient supervisor for the Podman transport is a
review-gated proposal below; all account and service fixtures remain inside the
owned container. Fixed account/service commands are arguments of Podman exec
only, after original container identity and isolation pass. No
privileged/rootful fallback, host PID/cgroup/network namespace, systemd socket,
writable host bind, checkout mount, blanket label disable, extra capabilities
or arbitrary exec argument is allowed. Use private network/PID/IPC/UTS/cgroup
namespaces, root in its rootless user namespace, explicit finite limits and
systemd as `PID 1`. Reject image-declared volumes or ambiguous inspect evidence
before start.

Image/build temp files and build output stay in this worktree's build/ tree.
Retained evidence is in finite leased scratch. Temporary engine-native storage
remains an engine cache; never delete images or volumes. Creation uses a fixed
per-attempt cidfile and exact random name/labels. Stop/remove only a full ID
matched independently to that intent. Unknown ID remains unresolved; no
label-wide deletion, prune, forceful owner adoption or guessed name cleanup.

## Verification plan

I1 confines account commands: all sensitive fixed vectors are Podman exec for
the admitted original full ID. CmdMox must trap host commands and prove default
refusal before admission, identity change and unsafe namespaces. A real
container is mandatory for physical confinement; equality of host snapshots
only describes observation times, not all transient states.

I2 preserves ownership: durable preparation intent exists before dispatch;
returned IDs must be complete, exact and independently matched to source,
image, name and labels. The journal property and real flock tests are
inherited. Add substituted ID/image/config, pending create, malformed
inspection and cleanup-failure histories. A test that merely reads its own
expected booleans is insufficient. Mutate important guards and demonstrate
rejection.

I3 proves lifetime within the actual witness: record PID 1's host PID/start
time, namespace identities, UID/GID maps, cgroup and effective CPU/memory/PID
limits. Require private namespaces relative to the controller, non-root host
mapping, actual systemd PID 1, bounded readiness and a private user manager.
Observe the holding service's original PID/start/cgroup before stopping; verify
the original process and scope retire. Then stop/remove the original container
and verify its absence independently. Unreadable facts mean unknown, never
pass. Complete recovery records include creator quiescence; absence alone is
insufficient.

I4 retains truthful failures: failed command, startup refusal, interruption,
diagnostic failure and cleanup failure remain distinct and may be aggregated.
No failed step becomes a passing fixture. Test real positive, failed-start and
interrupt controls in separately owned attempts, each with exact teardown or an
explicit retained unresolved identity. An unresolved attempt blocks reuse of
its case. Only a separately registered isolated case may follow once every
original creator and boundary has retired, with the old store and journal
retained.

Axioms are trusted local Podman/kernel/systemd behaviour, cooperative same-user
fixture code, a private stable journal root and immutable observed inputs. This
is not a malicious engine sandbox or proof of universal filesystem races.
Source examples/mutations validate predicates, not native delegation or process
retirement. No Verus extension or duplicate proof implementation is justified.

## Milestones and recovery

EP-R1 commits this plan and reconciles an independent challenge, including the
preparation/input-image distinction. Existing master obligations stay linked.

EP-R2 writes failing command/inspection tests, then implements the fixed
executor, recipe, original identity/isolation checks and composition. Default
CLI execution requires explicit finite scratch and clean source identity; no
flag reactivates the old host route. Preserve evidence on every exception. All
local gates pass before the milestone push. Stop implementing at budgets.

EP-R3 runs one real positive and the directed failed/interrupted controls, one
at a time. Re-read capacity immediately before each admitted phase. Retain
candidate and recipe hashes, actual Podman/base/derived image identity,
normalized inspect/process/namespace/limit observations, command statuses,
original failures and teardown. No public claim of native success until actual
receipts and a verifier reject changed evidence. Unsupported prerequisites are
blocked and independently evidenced; continue other eligible roadmap work.

## Tolerances (exception triggers)

Count own changes against b0955d4e4844cdeb9ebde76071866bb135a84095 using git
diff --numstat, excluding ExecPlans and identifying incoming changes. Based on
four small qualification responsibilities and their callers/tests, allow 1400
net code lines including recipe/executable workflow hunks, 80 configuration
lines and 150 non-plan prose lines. At most six new Python modules, none over
400 lines. Do not increase limits or remove verification to fit. Record
alternatives and obtain the standing-authorized independent revision if a split
is necessary.

One fixture at a time, one image build, CPU 2, memory 1 GiB, swap disabled and
PID 256. Build deadline 15 minutes; fixture deadline 10 minutes; each
inspection and manager readiness bounded. Capacity floors are 2 available CPUs,
2 GiB remaining memory, 384 available PIDs and 12 GiB free with usage strictly
below 99 percent on every relevant device (store, runroot, image temp, worktree
and evidence). Compare ancestor limits; deduplicate by device. Missing
controllers refuse. No compiler build is admitted; no managed-admission bypass
is introduced.

## Commands and gates

Use Python 3.14, pytest / pytest-bdd where behaviour warrants, CmdMox at
command boundaries and the journal's independent property. Run make check-fmt,
make typecheck, make lint, flock on the marathon-full-pytest.lock around make
test PYTEST_XDIST_WORKERS=2, make audit, make markdownlint and make nixie in
order. Inspect CodeScene content. Stage new files before spelling. Actual
engine controls use only the fixed CLI after reviewed source and capacity
checks; never run host account commands as a test. Do not duplicate slow
schedulers.

## Progress

- [x] 2026-12-29: create isolated worktree with git donkey at journal parent.
- [x] 2026-12-29: EP-R1 reviewed; final original-handle/all-boundary
  corrections confirmed in8192432987. Physical prerequisites remain untested.
- [ ] EP-R2: implement and verify fixed isolated runner.
- [ ] EP-R3: execute and verify real positive/failed/interrupted controls.

## Risks

Rootless build limits or systemd delegation may be unsupported despite engine
preflight. Record the failing platform command and stop that witness without
privileged fallback. Process visibility may be incomplete; retain unknown.
Podman cancellation may leave a builder or creator: pending journal blocks new
admission until original quiescence is established. Package installation can
fail; no host repair follows. Missing Python 3.14 in the image does not lower
the product baseline; this compiler-free pilot runs only distro systemd tools.

## Surprises & discoveries

The parent journal consumes 671 own Python lines and therefore cannot
reasonably absorb the full runner and verification within its 900-line ceiling.
This successor preserves all obligations. The inherited environment contains a
Docker connection override; its value is never recorded or propagated.

## Decision log

Use a separate fixed pilot evidence kind; do not call the old qualified packet
verifier. Bind image inputs before preparation and actual output before create.
Request explicit source challenge of this refinement before implementation.
Publication, live rollout and new reclamation policy remain outside authority.

## Outcomes & retrospective

Pending implementation and actual qualification. No container, account or
service has yet started for this pilot. Source review and gates cannot
substitute for the real observations.

Revision 2026-12-29: split the bounded actual pilot from the restart journal,
retain all physical obligations and identify image-preparation ordering for
independent challenge before implementation.

### Reconcile challenge 8188303849 before implementation

All eight required revisions are accepted. Receipt admission uses closed,
bounded append-only records in an owned finite evidence task outside the
journal attempt directory. Each record binds attempt, exact serialized intent
hash, previous record hash and phase. The ordered phases are input facts, base
image, derived image, created container and lifecycle outcome. Before each
later dispatch, synchronize the actual writing descriptor and directory.
Missing, reordered, substituted, partial or extra records refuse. The
independent verifier must inspect that chain and actual observed identities,
never a success label. The journal permits only its own bounded record names;
it is not an arbitrary receipt directory.

Input image identity means base digest plus exact recipe/context bytes. Record
selected architecture/platform and resulting full image ID, image
configuration, RPM versions and repository metadata used during package
installation. Packages are observed dynamic inputs unless separately pinned;
the recipe hash alone is not a reproducible-output guarantee. Create only by
the recorded full derived image ID. Reinspect its original container's image,
labels, mounts, privilege and namespaces before any account or manager command.

Derive one root through the main checkout identified by Git's common directory,
then its sibling scratch/recovery/podman-pilot-controller. No CLI-selected
alternative root or copied worktree-local lock is accepted. Exercise two actual
worktrees contending on the same root and refusing a pending creator. Validate
canonical private ownership and finite lease; no task is deleted to retry.

Every engine call, including captured inspection and recovery, must explicitly
use env -i before its fixed local Podman argument vector; captured() alone does
not supply that boundary. Normalize executable metadata/hash, engine version,
rootless UID, storage driver and canonical graphroot/runroot/configuration
identities, configuration content digests and selected runtime/cgroup settings.
Compare fresh facts before admission and each phase. Unknown or changed facts
refuse. Retain no secret contents. The running fixture uses network=none;
network access during image preparation is separate, explicit and bounded.

Extend resource observations with every ancestor's PID current/max and exact
headroom, and check all relevant filesystem paths after deduplication by
device. Configured flags are insufficient evidence: read effective build and
running fixture CPU, memory, swap and PID limits. Missing or unsupported
observations refuse. Test strict 99 percent and exact 12 GiB / 2 GiB / 2 CPU /
384 PID boundaries, parent constraints and every missing field.

A local client exit is not proof that detached builder/creator work retired.
The existing bounded Cuprum wrapper does not itself establish that fact. Before
native preparation, challenge a task-owned supervision/cgroup design that binds
original client and owned work, proves quiescence, and cannot release ownership
while work remains. No engine dispatch is allowed until this obligation has an
implemented witness. An unavailable observation or timeout remains pending.
Known failed preparation before a container ID is retained as an explicitly
blocked attempt under the current journal; there is no invented successful
pre-create terminal record. Preserve delayed-work and response-loss histories.
A later extension may add a separately reviewed pre-create recovery protocol;
absence of a name does not authorize it.

Bind private manager and holding service to the original container/PID 1
identity. The interrupted control must interrupt after the live holding witness
exists. Failed startup must show whether any original service process was
created: unknown is not the same as known absence. Observe PID/start/cgroup
before stop and verify original-process/scope retirement before exact container
removal. Preserve failures and incomplete teardown. This remains source
planning; no native pilot, Cargo, installed service or hosted packet is
qualified.

Revision 2026-12-29: adopt all eight challenge findings, close receipt
ordering, root selection, environment, resource and lifetime obligations, and
identify preparation supervision as the next design obligation before engine
dispatch.

### Stable-root durability prerequisite

Source assessment 8189098978 finds the journal's original defects addressed at
9f67ef63, while requiring durable root provisioning before dispatch. Require an
already provisioned canonical controller root; the runner never recreates a
missing established root as empty. Validate the main-checkout relationship,
private ownership and finite manifest, and establish durability of the root and
its directory hierarchy before admitting any fixture preparation. Unknown or
unexpectedly missing history refuses. Root creation/bootstrap is a separate
explicit setup operation with no engine or account work. Recovery uses the same
established root and cannot bypass this requirement. Rootless container and
creator observations still supply the journal's current confirmations.

Revision 2026-12-29: retain root provisioning and missing-history refusal as
explicit pre-dispatch obligations from the journal's final source assessment.

### Preparation supervision proposal for independent challenge

A bounded local Podman client is not the complete work boundary. The proposed
controller holds the journal outside one uniquely named transient user service
that runs only the fixed rootless engine worker. This is transport/resource
supervision, not a host account or service acceptance fixture. Existing host
managers, units and configuration remain untouched. Starting this new owned
supervisor remains blocked until this proposal and its actual containment
obligations are reconciled in source review.

Use one source/intent-bound worker, explicit clean environment, a bounded
bootstrap handshake before any engine call, finite CPU/memory/swap/PID limits
and delegation restricted to its own cgroup. Match the original unit
InvocationID/MainPID/cgroup before accepting the handshake. Reuse the existing
managed_capability_fixture original-pidfd/process/scope population readers,
which execute no account commands. Their account-specific composition and
bare-host driver remain disabled. They observe host PID identities; translate
container-internal service PIDs only through verified namespace/NSpid and UID
maps, never by treating an internal numeric PID as a host PID.

For local engine work, investigate explicit cgroupfs management and an owned
cgroup parent, without changing global engine configuration. The documented
build cgroup-parent flag identifies the build container's parent, not proof of
all helper containment. Require actual original client, builder/container and
helper observations plus effective limits; unknown or escaping work refuses. A
separate harmless base-image fixture may falsify this premise before the
systemd image is prepared. Every such attempt still requires durable intent,
exact object identity and complete observed retirement.

The outside controller retains original worker pidfd and cgroup.events handles
through worker exit and actual original-scope emptiness. Client status or unit
name disappearance alone never supplies creator quiescence. Recheck exact owned
container identity and absence independently before confirmation. Keep new
lifecycle confirmation under the same journal lock. Failed boot, unknown
response, timeout, observer death or substituted unit must retain the original
failure and pending responsibility unless the original work is demonstrably
retired. Runtime bounds are not proof of retirement. A hard-death recovery gap
may remain explicitly blocked rather than be reported successful.

Challenge the host supervision boundary, cgroup-parent/helper assumptions,
handshake ordering, unit replacement, interruption and the existing-reader
reuse before implementation. If actual rootless delegation or complete owned
work observation is unavailable, record an unsupported prerequisite; there is
no rootful or privileged fallback. The agreed code/configuration/prose budgets
remain unchanged. No host supervisor, engine, image or container has started.

Reference: the primary Podman build manual documents cgroup-parent/private
cgroup namespaces, with rootless resource support depending on the platform:
[Podman build reference](https://docs.podman.io/en/latest/markdown/podman-build.1.html).

Revision 2026-12-29: propose a bounded outside supervisor while preserving the
container-only fixture boundary and requiring actual owned-work quiescence.

### Reconcile preparation supervision challenge before dispatch

Assessment 8191248938 requires seven concrete corrections. Starting one
uniquely owned transient user service changes the host manager's runtime state;
that service is transport supervision only, never a host acceptance fixture. No
existing unit or manager configuration changes. A service cgroup is not a
systemd .scope unit. Inspect the actual systemd version and use a service type
whose exec/handshake failure is observable; start success alone cannot open the
gate. No supervisor has been started by this plan.

Persist the intent before requesting a service. The worker initially has no
engine authority. A private attempt/intent-bound channel must present the live
worker PID/start identity, unit InvocationID/MainPID, held original cgroup
identity and effective CPU/memory/swap/PID controls. Controller EOF, death,
timeout or mismatch closes the gate and exits without dispatch. Refuse a
pre-existing unit name. Before any name-directed stop, recheck the original
invocation and held cgroup; target an original pidfd or original owned boundary
where possible, never a substituted unit. Preserve the original error through
cleanup; uncertain original-work retirement remains pending.

Replace the speculative containment premise with an admission contract for each
phase: record the owned delegated parent and its migration permissions, local
engine/version, client, runtime, builder and network helpers, and any external
work-creating service. Admit only a documented version-specific composition
that keeps all those participants below held original boundaries with effective
inherited limits. Explicit cgroupfs configuration and an owned cgroup-parent
are candidate mechanisms, not evidence by themselves. If an external service or
escaping helper cannot be accounted for, refuse the pilot. Recursive
cgroup.events emptiness establishes only the original subtree's absence; a
harmless activity witness can falsify, never universally prove, the containment
premise. Do not claim hostile same-UID confinement.

Use a fresh supervised worker for each bounded preparation phase. Require its
original exit and original boundary emptiness before the next preparation
dispatch. The live fixture phase is one supervised operation spanning start,
container inspection, all in-container acceptance commands and stop; it does
not report inter-phase emptiness while its container or worker remains live.
Retain its original boundary through the entire live interval. Later recovery
inspection uses its own newly bound worker under the same journal lock; its
retirement says nothing about earlier workers. Unknown earlier retirement
continues to block fresh work.

The harmless witness is a separately owned attempt using an admitted immutable
base and exact stopped/running container identity, followed by actual stop,
absence and worker-boundary retirement. It must write created.json before any
retirement confirmation. A failed/uncertain pre-create witness remains blocked
under the current protocol; do not invent a no-ID terminal state. Inspect
version-specific interrupted-build residue, including Buildah-owned objects, by
exact recorded ownership. No global prune or unrelated storage cleanup.

Reader reuse requires translated and verified host PID, UID and cgroup path
through the original container's namespace mappings. `_process` requires a live
host-visible process; `_scope` requires an initially populated held boundary.
Failed startup with no process instead needs explicit known-absence evidence;
it cannot fabricate a live-scope witness. Keep account composition disabled.
Directed controls must reach actual client, builder/helper work and a delayed
live child; reject ineffective limits, substituted units, lost responses,
unreadable handles, escapes and observer death. Interrupt before gate release,
just after release, during every phase and with a live helper. The positive
must retire exact owned work; universal refusal is insufficient.

The required boundary/controls may require a further split within the current
1400-code-line budget. Survey that decomposition before implementation and stop
that scope for a revised concrete plan if it cannot fit. Stable-root
durability, missing-history refusal, clean engine identity, networkless live
fixtures and the separate EP-P4 provenance boundary remain mandatory.

Revision 2026-12-29: adopt the seven supervision findings. Actual platform
admission, implementation and physical pilot remain unexecuted; proceed with
independent core qualification while this boundary is reconciled.

### Bind cancellation to original handles, not unit names

Assessment 8191883815 confirms five dispositions and requires two precise
clarifications. Do not issue a name-directed stop, even after an identity
recheck: that cannot close replacement between check and action. Cancellation
may signal only the original held worker pidfd and use an originally held,
identity-bound cgroup kill descriptor for an admitted owned boundary where the
platform supports it. If either required original action or complete retirement
observation is unavailable, preserve pending responsibility; no name-based
fallback. Unit-name lookups are observations only. Directed tests replace the
unit immediately after the last observation and prove that the replacement
receives no signal or stop. Existing manager configuration and unrelated units
remain unchanged.

A phase records the complete finite set of original boundaries containing its
work. Each original boundary retains its own identity, population handle and
retirement evidence. Require every one empty plus original creator retirement
before the next preparation dispatch or lifecycle confirmation; a single worker
boundary is insufficient if admitted work occupies another. Missing or
unaccounted boundaries refuse admission or leave recovery pending. Recovery
inspection workers have separate sets and cannot retire earlier work by their
own emptiness. Exercise one empty boundary alongside a delayed live helper in
another to reject an erroneous any-empty aggregation.

Revision 2026-12-29: close the named-stop race by refusing that operation and
require all original phase boundaries to retire. No worker or engine started.

### Adopt the integrated journal and verification predecessor

The final EP-R1 corrections at0d5b6928 were confirmed by source response
8192432987. They do not establish native containment or platform support.
Before implementing any worker or engine dispatch, forward-merge exact journal
controls head b0955d4e4844cdeb9ebde76071866bb135a84095 once and target PR148.
Its immediate base is14663de on149ca1e. All seven local gates pass4,416 tests,
810 optional skips and16 snapshots; all three exact-head hosted checks pass.
The own-layer source assessment8194997333 found no source/baseline defect but
could not inspect private mutation receipts; the bounded evidence was supplied
publicly in8195110922. Physical/root provisioning/crash-durability claims
remain open here. Do not transfer deterministic fsync faults into native
acceptance.

Use the current trusted-clock/fresh-confirmation journal API. Preserve exact
journal/test hashes and prefix admission fixes; do not revive old cached
retirement or fsync-retry authority. Count this runner's own1400-code,80-config
and150-prose allowance against the new immediate predecessor, excluding
identified incoming changes. This corrects the comparison base, not an increase
in its own limits. Requalify integrated source before engine dispatch.

Split EP-R2 into reviewable source milestones while retaining its complete
acceptance obligations. EP-R2a provisions and validates the stable private root
and closed phase-receipt chain using only metadata in owned synthetic trees.
EP-R2b implements the fixed supervised worker, bound release gate, original
handles and engine/inspection recipe. EP-R2c connects the fixed CLI and
verifies all source controls. EP-R3 still owns actual
positive/failed/interrupted Podman acceptance; all remain required before
whole-plan completion. No account or service fixture moves onto the host. Host
transient user services, if admitted, remain reviewed transport supervision
only, rather than acceptance fixtures.

EP-R2a must never recreate missing established history during an ordinary run.
Derive the stable sidecar from the main checkout/common repository, not the
current worktree. Explicit initial provisioning is a distinct trusted
operation, allowed only after recorded first-use checks and never automatic on
missing history. Keep a durable independently named bootstrap anchor outside
the journal root; an existing anchor, partial state or identity disagreement
refuses initialization. Synchronize actual writing descriptors and required
ancestors before returning authority. The ordinary provider requires both
original anchor/root identities and finite valid lease, refuses links/foreign
ownership and unexpected missing state, and never treats absence as retirement.

A wholesale loss of both authority records cannot be distinguished from first
use by merely looking at the absent path. Do not claim otherwise: explicit
provisioning is a trusted initial administrative boundary, never automatic
recovery. An uncertain earlier engine attempt requires original retirement or
an owner recovery decision; bootstrap is not a bypass. This split is fixture
infrastructure, not a new cleaner protocol or product dependency.

Review these dependency, decomposition and provisioning details before EP-R2a.
First source tests use disposable owned metadata only; no supervisor, image,
container, account or service starts for this planning checkpoint. The existing
all-original-boundary cancellation and platform admission obligations remain.

### Reconcile adoption challenge 8195300579

Reopening consumes fresh retirement generations; no old receipt alone grants
admission. Within a bounded pilot session, the outer orchestrator keeps the
original creator pidfds and every original boundary handle across controller
contexts. A later context can confirm only after a new exact-ID engine absence
observation, original creator retirement and all original boundaries empty. Its
new inspection worker must also retire. Missing original handles, controller
hard death, unknown object identity or changed evidence stays pending. A cold
standalone invocation has no automatic recovery authority. Source tests cover
sequential contexts with live retained facts, unavailable-fact refusal and all
eight generations; the ninth confirmation refuses. Budget every historical
attempt across all openings as specified below. Each new context starts with
every attempt pending. Injected extra failures consume remaining generations
rather than resetting the counter. Generation exhaustion is an explicit
refusal, not a reason to recreate history. No persistent new custodian service
is proposed.

The no-ID pre-create rule remains unchanged. Directed uncertain pre-create
cases therefore cannot share a reusable authority/store with later native
cases. Use separately owned qualification checkouts and private engine
graphroot, runroot, temporary and XDG runtime/config directories for
independent cases. Each actual checkout uses git donkey and its own common
repository; that one repository's worktrees always share one stable journal.
Bind every store/runtime directory identity in the closed engine-context digest
and reject substitution or reuse of another case's store. This is test-fixture
isolation, not a new root override or a retry against an unresolved engine. The
shared default Podman store and its existing objects are not used for these
cases.

Only one case, image build and supervised creator set runs at a time. Before
starting an independent case require the previous original creators and all
original boundaries retired, even when its journal/object state stays pending.
Retain that pending journal and store with truthful teardown limits; never
rename/delete history or manufacture a no-ID terminal state to admit work.
Recheck actual capacity with retained stores included, and record measured
setup/disk costs. If the original creator set cannot be retired, stop native
work globally and continue compiler-free source work. Source copies and build
output stay in their own worktrees; logs and recovery facts retain scratch
leases. Test that a different worktree of one repository cannot bypass its
pending root, and that independent cases cannot select each other's store.

Initial provisioning uses two explicit preallocated finite recovery tasks,
created with git scratch: podman-pilot-controller and podman-pilot-bootstrap.
The latter holds the independently named authority anchor. Scratch allocation
is not engine authority. Before creating authority, reserve the anchor with one
O_CREAT|O_EXCL|O_NOFOLLOW operation in the original private bootstrap
directory. A second provisioner refuses. Write a bounded preparing record to
that original descriptor, flush/fsync it and sync its parent. Validate the
private controller root contains only its finite scratch manifest, hold its
identity and synchronize that manifest, root and required newly created
ancestors from child to parent. Then append the complete anchor record binding
original root device/inode and preparing-record digest, synchronize the same
writing descriptor and parent again, and revalidate live identities. The
complete two-record anchor is necessary but cannot authorize opening alone.
Partial, extra or mismatched state refuses; no writeback retry or bootstrap
recovery. Test concurrent provisioners from two worktrees and interruption at
every persistence boundary. Explicit first-use trust is still required; absence
of both tasks cannot prove absence of earlier work.

The external receipt chain has complete phase prefixes: inputs; inputs/base;
inputs/base/derived; inputs/base/derived/created; and that prefix plus
lifecycle. Each record binds exact prior bytes, attempt and serialized intent
digest. A missing future phase is normal; an incomplete present record,
skipped/reordered phase or unexpected extra is not. Validate under the journal
lock before every dispatch and before retirement confirmation. Synchronize an
immutable record on its actual writing descriptor and its parent before the
next phase starts. After create, first synchronize journal.created with the
full original ID, then the matching external created receipt. Interruption
between these writes retains pending responsibility and authorizes no retry/new
attempt or lifecycle confirmation. Original-handle cancellation can still stop
owned work, but does not fabricate a missing receipt. Test both write
boundaries and inverse order.

EP-R2a source exit criteria: initial-reservation race has one winner; every
partial durability boundary refuses ordinary opening; stable common-root and
store bindings reject substitutions; generated receipt-prefix histories accept
only complete legal prefixes and changed intent/previous hashes refuse. Use
existing bounded readers/serializer and command ports; do not call the private
directory helper that creates missing state from ordinary admission. EP-R2b
must independently establish bound release gates, original-handle cancellation,
all-boundary retirement and actual effective-limit rejection at command/OS
boundaries. EP-R2c must prove fixed CLI wiring, no host acceptance route and
current packaged-source provenance. EP-R3 owns actual container and platform
witnesses. The six-new-module and400-line limits apply across all EP-R2
milestones together; if full controls do not fit, revise the split before
removing any verification. No worker or engine has started.

### Reconcile source challenge 8195729479

One trusted administrative session owns the finite pilot. Only the original
coordinating checkout launches it. Use a preallocated finite git scratch
recovery task named podman-pilot-session at that common checkout. Record its
canonical identity in a trusted administrative inventory shared by all cases.
No selectable alternative coordinator, direct case launcher or standalone
recovery dispatch. Require the original session descriptor and live session
capability from this coordinator for every worker. The inventory lists all case
checkouts, roots, private stores and retained pending cases before first
dispatch. Limit it to 16 cases. Reject missing, duplicate, unregistered or
extra entries. This assumes one trusted administrative inventory on this host.
If exclusivity cannot be established, run no pilot.

Take a non-blocking exclusive flock on the original session directory before
any bootstrap or opening, then bootstrap directory exclusion, then journal
lock. Retain session exclusion to final retirement. Reserve a single-use
session marker exclusively and synchronize the writing descriptor and parent
before any engine authority. A concurrent orchestrator loses exclusion. After
death, even if the lock drops, the marker refuses another session. Never
recreate the inventory or marker after loss. Missing or uncertain prior history
requires administrative reconciliation. Before handover to another case verify
retirement of every previous original worker and boundary from retained
handles. An unresolved object can remain quarantined in its private store only
after that proof. Unknown work stops all cases. Recheck every store, run,
temporary and configuration root against all peers and default roots by
canonical path, ancestor identity and device/inode. Refuse links, bind aliases,
overlap, substitution or an unknown default. Test two launchers, death after
reservation and after dispatch, missing entries, cross-case aliases and pending
stores. No host service or engine participates in R2a.

During bootstrap retain exclusive authority across both writing-descriptor
syncs, close, parent and ancestor syncs and final identity checks. Only the
successful return of all operations mints a private in-memory provision
capability holding original descriptors. Every later opening needs that live
capability and matching complete bytes under exclusion. Never reconstruct it
from the disk. A failed final sync, interrupted close, interrupted return or
process death leaves no capability. Even complete-looking bytes refuse cold
admission. Test a paused writer immediately before final sync and each failure
boundary. This cost deliberately limits automatic reopening to the same live
outer session.

Use one fresh attempt per independent case for physical qualification. For each
of at most 64 journal attempts, count initial confirmation and every subsequent
context confirming that historical attempt. In a two-attempt source history,
opening again to confirm both costs one generation for each, including the
older attempt. Reserve capacity for every historical attempt before reopening,
counting failed writes and prior generations. No more than eight slots per
attempt across the entire session. Exhaustion anywhere blocks further admission
for that history. Exercise staggered histories where only the oldest has
exhausted capacity. Recovery cannot begin a new attempt or preparation. Only a
live-session-authorized supervised read-only inspection may supply fresh
recovery facts.

Bind every dispatch to an unconsumed live operation in addition to matching
durable state. Consume it before dispatch. No retry from a readable prefix.
Under the journal lock apply this closed transition table.

| External prefix ends at | Journal for this attempt | Sole permitted next operation                                          |
| ----------------------- | ------------------------ | ---------------------------------------------------------------------- |
| None                    | Durable intent only      | Publish inputs without engine work                                     |
| Inputs                  | Intent only              | Prepare and inspect pinned base                                        |
| Base                    | Intent only              | Prepare and inspect derived image                                      |
| Derived                 | Intent only              | Create once by verified full image ID                                  |
| Derived                 | Matching created ID      | Publish created receipt in the original uninterrupted return path only |
| Created                 | Matching created ID      | One supervised live lifecycle                                          |
| Lifecycle               | Matching created ID      | Inspect exact absence and original retirement for fresh confirmation   |

For the harmless base witness, require a distinct fixed recipe recording the
already inspected base as the derived image. It cannot skip a record. An
existing retirement generation permits only fresh confirmation with a full
lifecycle chain. Validate any ID file against the same original ID. A stray ID
file, uncertain return, failed sync, missing prior phase or unknown combination
grants no dispatch. Original-handle cancellation remains available. Exercise
every operation against every shorter valid prefix and changed journal
identity, including an interrupted create return. Test that no preparation
receipt can authorize a lifecycle or a fresh attempt.

Keep the b0955d4e4844cdeb9ebde76071866bb135a84095 baseline, six modules below
400 lines each, 1400 code, 80 configuration and 150 prose net lines across R2.
Integrate and requalify PR148 before implementation. R3 physical evidence is
still mandatory. No platform result follows from this review.

Review 8203088206 accepts the metadata-only design with the recovery and
independent-case clarifications above. The trusted administrative inventory and
cooperative launcher are assumptions, not verified host isolation. Integrate
PR148 b0955d4e before metadata changes. Recheck the complete predecessor
candidate with this plan. Physical qualification stays open.

### EP-R2a metadata implementation checkpoint

The forward merge at 7c66d581683009e5e0939f75d9cb31074589d677 changed only this
plan relative to PR148. All seven local gates passed on that tree, including
4416 tests, 810 skips and 16 snapshots. CodeScene against the old merge parent
reported an inherited 70-line recovery test. The actual PR148 delta contained
no finding.

Exercise real linked repositories, competing directory locks, spent session
markers, swapped roots, changed leases and nine synchronization failures,
including final anchor and parent. Check oldest-history exhaustion, overlapping
stores, all phase prefix lengths, changed intent, interrupted creation return
and a complete lifecycle remaining pending. The property inventory records the
pure next-phase oracle separately. Use only disposable metadata and injected
observation results. No Podman or host account or service command.

This checkpoint cannot transfer to another case. Keep the global session spent
until EP-R2b owns actual original-handle retirement. It also lacks the trusted
inventory loader and physical observation verifier. Before connecting the
worker, bind rechecks at every dispatch, including the session and storage
identities, current leases, capacity, creator boundaries and complete
retirement of earlier work. Keep CLI refusal in force. No independent
inspection, engine qualification or systemd acceptance is claimed here.

### Review 8203639921 and delivery boundaries

At 951c65dd the metadata implementation used 763 code lines and four new
modules. Local gates passed with 4453 passes, 810 skips and 16 snapshots.
Order, replay, anchor, directory and overlap faults each failed three times
with passing controls. An earlier removal of a redundant lexical check did not
break inode-based exclusion. No engine result follows.

Keep the original six-module, 1400 code, 80 configuration and 150 prose
allowance for PR147 relative to b0955d4e. Close the identical-anchor gap by
pinning the original inode through writer close. Check nested and unreadable
mount evidence with mount_probe. Permit a live case to list pending tokens
under existing exclusion after expiry or exhaustion. Recovery must never create
a missing lock, expose a writable journal to its caller or reconstruct
authority from disk. Test substitution, unknown mounts, expired and incomplete
histories and released handles. Keep ordinary admission closed on exhaustion.
The low-level metadata doubles cannot confirm any physical result.

The prior aggregate R2 ceiling cannot cover the remaining controls. Split
delivery at these dependencies, with one reviewed plan per successor before
implementation. Charge inherited changes once at their original layer. Retain
400 lines per module and the following additional net ceilings, counting tests.

- After PR147, trusted inventory and supervision may add six modules, 1400
  code, 80 configuration and 150 prose lines. Require a single coordinator
  across independent checkouts, dying launcher controls, original worker and
  boundary handles, effective limits and cancellation before worker release.
- After supervision, engine inspection may add six modules, 1400 code, 80
  configuration and 150 prose lines. Require normalized bounded observations,
  independent verification, a complete matching chain, fresh exact-ID absence
  and every original boundary including inspection retired before confirmation.
  Missing handles, interrupted creation and unknowns stay pending. No direct
  boolean or callback digest may authorize handover.
- After inspection, CLI and native qualification may add four modules, 1000
  code, 80 configuration and 150 prose lines. Require packaged provenance,
  refusal of host routes and all EP-R3 physical controls, including failed
  start and interruption. Keep the CLI closed until source obligations pass.

These supersede the shared R2 ceiling only for the named successor changes. No
physical operation is admitted by PR147. Stop at each boundary for review.

### Inspection details from review 8203697682

Create controller.lock exclusively during bootstrap and sync it before its
parent. Pin that inode and the original anchor through case close. Open only
existing locks for live cases and recovery. Check descriptor against both the
original and named inode under exclusion. Inject identical replacement during
final anchor sync and after close. Inspection waives only the time margin on
all three leases and the need for free retirement slots. It retains all lease
structure, marker, inventory, live handles, lock and history checks. Return at
most 64 tokens. Malformed state raises and grants nothing.

Read the coordinator's current mount namespace again under exclusion. A table
snapshot cannot reserve that namespace. Reject changed observations. Before any
later dispatch, require verified namespace isolation and inspect the actual
worker view. Unknown or changed evidence blocks release and leaves existing
responsibility pending. No metadata check substitutes for physical confirmation.

## EP-R2a local receipt

At 55258721 the pinned anchor and original lock close the replacement cases.
Inspection lists bounded pending tokens under the original live exclusion.
During final writer and parent sync a second worktree now competes for the
session. Additional controls cover malformed pending state and changed previous
hashes on each receipt edge. All 94 focused cases passed. Seven local gates
passed with 4469 tests, 810 skips and 16 snapshots. The audit cannot check the
unpublished project. Staged CodeScene reported no new issues.

Correction to the earlier metadata report on PR147. The first receipt
metadata147-ec6rnrmr contained one cycle per fault. Its replacement
metadata147-o06qsmwt covers three cycles each for nine faults, 81 runs.
Dropping the original lock, anchor pin or writer comparison failed one case
each. Bypassing the nested mount check failed three. Order, replay, anchor
content, session exclusion and overlap failed six, five, one, one and two
respectively. Each mutation had passing controls before and after. The local
mount controls inject observations. They cannot qualify worker namespaces.

The metadata layer uses 1001 net code lines and four new modules. The journal
still supports synthetic confirmation for its own tests. No physical caller can
rely on those test booleans or observation digests. Session handover, trusted
orchestration across independent checkouts, worker retirement, actual engine
observations and every EP-R3 demonstration remain outstanding.

## Metadata review 8206953396

The source at 318b96ac uses 1001 net code lines. Before admitting a fresh
session, require an independently provisioned, single-use first-use file in the
private session directory. Only the trusted provisioner may issue this file.
The coordinator holds exclusion, validates the file, consumes it and syncs the
directory before creating session.json. Losing either file after consumption
cannot authorize another admission. A failed sync or interrupted reservation
grants no live session. Administrative reissue after uncertain history remains
forbidden. There is no ordinary provisioning fallback.

Check generation capacity again at begin for every confirmed attempt, after
checking pending history. Opening alone cannot reserve the final slot. Reject
retirement files without a creation record during inspection, even when their
contents parse. Fail closed if a previously confirmed creation disappears. Add
directed controls for marker loss, interrupted consumption, same-context slot
exhaustion and orphan receipts. Preserve the original journal's eight slots,
pending inspection and existing authority limits.

## EP-R2a admission repair receipt

The original metadata source at 318b96ac passed CI 52659988645, Act 52659988622
and installed Cargo 52659988617. The installed lane does not exercise Podman.
Review 8206953396 identified three missing controls. Six failing cases
reproduced the gaps. The coordinator now consumes the trusted initial grant
before marker publication. Beginning another attempt checks historical capacity
again. Inspection rejects orphan retirement and loss of a confirmed creation or
attempt directory.

Four private mutations in admit147-o1d3a2xo removed grant consumption,
same-context capacity enforcement, orphan validation and confirmed-directory
validation. Each failed three times with passing controls before and after. All
seven local gates passed with 4475 tests, 810 skips and 16 snapshots. CodeScene
reported no new staged issues. Total code delta against PR148 is 1094 net
lines. The trusted issuer is still a fixture in these tests. The supervision
successor must bind the real administrative source before use.

## Generation continuity review 8207203636

Retain the inventory of expected journal writes in the original live case
alongside its controller lock pin. Include each intended name before the write,
so failed synchronization cannot recycle a generation. Verify observed attempt
names and record names against this inventory on every opening, read and
confirmation. Refuse lost evidence including the final retirement, all
retirements, or a whole historical attempt. A new context inherits only the
expected inventory. It never inherits the old confirmation. An independent
low-level journal used outside the pilot can check only its own live history.
Keep cold admission closed and the eight-generation ceiling unchanged. Test
first, middle and eighth slots in one and multiple controller contexts,
including a failed synchronization. Missing records block further work.

## Generation receipts and review 8207433885

The six lost-generation controls failed before 2e12ee0f. All seven gates then
passed with 4481 tests, 810 skips and 16 snapshots. In admit147-nz0ofy2u four
private mutations removed record retention, binding continuity, missing attempt
validation and failed writer accounting. Each failed three times between
passing controls. The net test delta was 1158 lines against b0955d4e.

The same inventory obligation applies to siblings. After opening with two
attempts, removing the first record or its directory allowed confirmation of
the second. Both controls failed before repair. Revalidate the complete bounded
inventory at confirmation, allowing other pending attempts in any order. Check
both the absent write and the absent confirmation. The intact fixture must
still confirm both attempts in reverse order. No physical claim follows.

### Journal integration after EP-J3

Join PR148 at 8a996ab94302eff656a886aace2e75795193f94f after its three hosted
passes. Combine the exact-prefix property and the incoming normal selection
property. Count the 127 actual entries independently of either old heading and
run the inventory equality test. The recovery assertion uses the predecessor's
single stat comparison. Repeat the private journal and phase tests, CodeScene
against PR148 and all seven gates. No engine, account or service is involved.
Keep physical acceptance in EP-R3.
