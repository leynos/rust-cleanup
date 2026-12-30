# Qualify compiler-free hosted capability (3.2.3, 4.2.2)

## Purpose and bounded scope

The source foundation for roadmap 3.2.3 and 4.2.2 keeps direct host execution
and publication disabled. Physical account and service acceptance requires an
independently verified private Podman container and retirement of the original
process and scope. That successor work remains open.

The EP-J4 predecessor is #144 at `a0a26c1537b8e2773f51f790f94a21f56c9c6fe5`. It
supersedes the earlier parent `6381decda2742dc64485461e97c78e93dd499979`.
Prerequisite #137 at `23fc046352721a39e98ea5eeb6ae0cff50ee29cf` supplies
runtime tree `07094e501be1c5ca837c765c8a7590ccde274c22`. The earlier pair
`ab4b1c6a390bf8a90544476252335eb63cc439a5` and
`9104affb76cd22fb404829be2597377175b285da` supplied historical tree
`05b0a4ef6abff49b833728ff6b93402a105cdc8f`. Earlier commands and receipts below
describe their own revisions. See the closing M1a sections for current controls
and outstanding physical obligations.

M1b's SDK observation, peer/request binding and complete-boundary design, then
M2's managed native Cargo witness, belong to successor PRs. They remain
required, incomplete work. The source foundation leaves roadmap 3.2.3 and 4.2.2
open, including native, concurrency and scale checks. Default operation and
systemd acceptance remain separate. No managed compiler runs in this PR. It
does not enable defaults or deploy a service.

## Progress

- [x] Inspect the unmanaged port and pinned consumer harness/SDK.
- [x] Commit the original planning checkpoint `109ef3b4` and reviewed revisions.
- [x] Join the installed harness and existing root/coverage ancestry.
- [x] M1a.0: isolate shared packet bookkeeping in `9d2a2f22`.
- [x] M1a.1: source controls in `0a08a1d9`, with a durable bounded receipt.
- [x] Retain the failed first physical attempt `52454495812`; creation unknown,
      neither native step executed, no physical success claimed.
- [ ] M1a.3: qualify reviewed exit-only repair and CI interpreter controls.
- [ ] M1a.2: pass a fresh actual compiler-free probe and independent packet
      verification at the exact final source and declared base.
- [ ] Reconcile exact-head assessments, required checks and formal review.

Successor obligations remain open: M1b's managed command boundary and M2's
installed managed native Cargo witness. Keep their reviewed requirements below
and carry them into the successor's self-contained ExecPlan. The pinned lease
producer refresh #125 must still be adopted and requalified separately; no
receipt here transfers qualification to it.

## Evidence and design constraints

The existing `test_installed_cargo_port.py` explicitly rejects managed hosts
and cleans the command environment. Do not bypass its survey, silently remove
wrappers or relabel an unmanaged run. `test_installed_recovery.py` imports its
command functions; preserve the existing case assertions and corruption
controls. Search for equivalent command/session helpers before extracting any
new helper. Shared toolchain validation and argv allowlisting may be factored
atomically; managed admission itself remains an explicitly selected test port.
Document that reuse in the developer guide and repository layout.

The pinned Buildlimits consumer is `41cce933ff2d6cf107541a4a6d93c86009a7f78a`.
Its `TokenPool` opens the configured device with close-on-exec, reads an opaque
host token and returns that byte. `Admission.capacity` is reported capacity,
not a per-supervisor concurrency limit. `Harness(1)` creates a private FIFO;
that alone cannot authorize native compiler work on Rohga. The installed
production consumer is older and its legacy receipt remains a separate
compatibility boundary. Do not change its configuration, wrappers or service.

The initial proposal investigated the pinned private supervisor and SDK, with
only its owned supervisor TOML selecting `/dev/guild`. Revision 2 below blocks
that route: acquiring a real token is insufficient without crash accounting.
Preserve every other private path and unique unit name. Validate device
identity and current healthy host admission before startup. The supervisor, not
a status survey or a private FIFO, must acquire the actual host token for each
compiler group. Report the real host capacity truthfully. Invoke only one Cargo
command at a time, with one Cargo job, and verify its workers retire before
starting the next. Do not assume that a configured capacity of one limits
concurrent groups.

Keep the harness's private FIFO unrelated to native admission; do not refill,
replace or write invented bytes to the host device. The SDK may return only its
acquired opaque token. Retire only owned units and session paths, and never
unlink the host device. Do not implement a new resource or lease handoff
convention. Use the accepted neutral v1 producer/consumer contract unchanged.
If this integration cannot establish real grant custody, document the concrete
blocker and continue host-free work; do not run native Cargo.

## Proof sketch and review challenge

### Revision 2: crash accounting and required plan repairs

Independent response `8152154605` verified the plan/source pins and identified
a host-wide accounting gap. At the consumer pin, closing the supervisor's
device handle returns its balance while its compiler scopes can survive. Its
restart barrier drains only its configured slice before reopening the pool. It
does not establish what an independent host consumer can admit meanwhile. A
private supervisor connected to the host device is therefore blocked on the
current evidence. Do not discover the failure with a host crash experiment.

The qualification lead owns investigation of a safe bounded route. The
Buildlimits and host maintainers own any accounting or deployed-consumer
change. Alternatives and consequences are:

- Use the already installed singleton and supported legacy convention for a
  separately labelled serial native witness. This may establish ordinary
  rebuild acceptance but cannot establish strict v1 custody. Inspect the actual
  deployment, pins and grants first; do not assume compatibility.
- Use a separately owned disposable host where the matched supervisor's
  restart barrier governs every consumer. This could qualify strict native
  custody without changing a production host, but requires suitable resources.
- Prepare the normal qualified consumer/deployment path. Publication and
  production rollout remain owner-controlled and are not authorized here.

Prefer an existing supported admission route for bounded serial evidence and
retain the strict native gap explicitly. Do not invent a nested broker, second
handoff convention or token-survey substitute. A route change needs an explicit
command/lease-chain review before execution; this is still planning, not an
implemented managed port.

Repair the remaining acceptance obligations before native work:

- Keep the harness's stored FIFO holder distinct from any external device
  configuration. Instrument construction, startup failure, cancellation, kill
  and close; no refill, observation or unlink may reach the host device.
  Revalidate kind and identity against the opened supervisor handle.
- Specify Cargo, rustc/rustdoc wrappers, adapter, supervisor and the exact
  neutral or explicitly legacy lease route. Bind producer and cleaner to one
  private registry. Reject substitution, redirection and unleased fallback.
- Pin provisioned rustup through `BUILD_LIMITS_RUSTUP`, disable installation,
  select the exact toolchain and compare resolved rustdoc to the adjacent
  certified binary. Test both required real versions.
- Correlate each actual compilation with command, supervisor generation,
  request, host grant, compiler scope and retirement. Record lease custody
  separately. Initial and post-removal builds need real compile/grant
  positives; a fresh no-change build may correctly acquire no new grant. Reject
  missing, stale, duplicate or disconnected observations.
- Use an independently surviving watchdog, owned unit identities, empty
  scopes, retired descriptors and verified path retirement. A successful
  `Harness.close()` return is insufficient. Preserve unknown state and stop.
- Exclude a second qualification process with a session lock. Recheck the
  existing 12 GiB/99 percent disk limits at case and cleaner boundaries.
  Measure supervisor-launched workers separately from cumulative child RSS.
- Bind the final clean candidate/runtime, wheel/scripts, imported consumer,
  interpreters, adapters and actual supervisor configuration. Require named
  admission-bypass, no-op-compiler, disconnected-receipt and disabled-removal
  controls while retaining every original matrix assertion.

These are qualification requirements, not permission to weaken the cleaner's
invariants or broaden deployment. M1 host-free work and unrelated eligible
roadmap slices can continue while the real native route is unresolved.

For each compiler invocation, the launch follows an actual host token grant;
that token remains accounted until the compiler scope and relevant work retire.
For each cleaner invocation, the existing target lease, inner profile guard,
held-directory manifest and last-use contracts remain authoritative. These are
different resources. A token return or heartbeat cannot establish build-tree
lease retirement. Neither resource may be synthesized by the test observer.

A managed route must preserve toolchain identity, exact allowed argv, private
Cargo paths, offline operation and stdout/diagnostic separation. Toolchain
queries may use the pinned SDK's accepted query path; compilation must use
admission. Preserve all inherited outputs, rebuild and corruption assertions.
No command may escape its owned case or start a network fetch. Keep actual
Cargo build output under that case's project worktree target.

Review whether the harness teardown touches an external configured device,
whether cancellation can release accounting before surviving workers, whether
an inherited environment redirects admission, and whether a fake supervisor or
no-op compiler could satisfy a positive result. Compare original and selected
port call sites: no unmanaged path may accidentally become a managed bypass.
Further agent launches remain suspended under the user's warning constraint;
obtain the independent plan challenge through the existing PR conversation.

## Milestones and acceptance

M1 supplies deterministic command-boundary tests with CmdMox and injected
process/filesystem answers. Require refusals for absent or wrong device kind,
changed device identity, unhealthy admission, missing pinned consumer,
malformed configuration, unknown selectors, missing wrappers and path/argv
escape. A positive command must retain the exact toolchain and supervised
environment. Demonstrate each negative control against the defective route.
Host-free tests do not qualify the actual token pool, systemd or Cargo.

Historical M2 proposal, superseded by revision4: it would run on the separately
owned Rohga qualification checkout, after a fresh disk/memory and healthy
admission survey. Preserve the existing minimum free-space boundary and one
native lane. No local native Cargo is admitted on the space-constrained lead
host. Use the installed wheel/console script and record exact source, runtime,
wheel, consumer and tool digests. Exercise the existing 17-case supported
matrix, including real Cargo 1.99.1 and 1.100.1, legacy/per-unit, custom/triple
profiles, build/check/test, pruning and no-change rebuild. Unsupported native
cases remain explicitly unqualified.

For every positive case retain actual grant/scope observations, exact commands,
real removal/rebuild assertions and measured resources. Require all seeded
corruptions to fail. Confirm worker and lease retirement with actual
descriptors and scope state before the next case. A session watchdog must drain
and verify owned workers after interruption; preserve uncertain state instead
of claiming teardown. Never use a live agent tree or the Rohga workload
destructively.

Run the ordinary eight gates in order for each implementation milestone:
formatting, check-fmt, typecheck, lint, tests with two workers, audit,
Markdown/spelling and Nixie. Run staged CodeScene. Native installed acceptance
is an additional explicit lane; a skipped lane is not green. Publish the
bounded receipt and limitations without unbounded logs or credentials.

## Recovery and stack obligations

Use leased `evidence/managed-native-dec28` and renew before expiry. Keep source
build output in its owning worktree. Preserve failed runs and exact command
identities. Recover only owned fixture trees after scope retirement; expiry is
not deletion permission. Push each planning/repair checkpoint with its marker;
completed milestones run CI after the local gates. Historical target
instruction, superseded by revision4: PR #137 was the predecessor. The reviewed
one-time adoption targets PR #144, preserving both parent histories before
bottom-up restacking. Do not rewrite original history.

A successful M2 closes only this bounded command-route plan. Many-agent scale,
queued native interleavings, detached cache work, later producer adoption,
default-on release and installed timer acceptance retain their own obligations.
Publication, deployment pins and destructive live operation remain separate.

## Revision 3: investigate the deployed singleton route

Read-only deployment inspection on 28 December confirms that the existing
`buildlimits-supervisor.service` is healthy and ready, owns `/dev/guild`,
reports four slots and serves a real queue. Its installed source remains
`0c5490aa` on Python 3.14. The supported rustc and rustdoc adapters are the
provisioned `build-limits-rustc` and `build-limits-rustdoc`. Cargo
configuration names these adapters. The supervisor is configured for a shared
sccache backend. Its ordinary entry points deliberately release inherited
legacy lease descriptors. Do not change that installation, its cache setting,
queue or service.

The stock protocol already distinguishes cacheable and non-cacheable compiler
requests. Its `Admitted` reply carries the actual group identifier, and its
`Finished` reply reports the compiler exit. An adapter can therefore observe
its own actual protocol progress without surveying a token or inventing a
second broker. Inspect and pin the full installed version before relying on
these internal module entry points; the abbreviated source above is an index,
not an execution pin.

The next bounded design challenge is whether a test-only adapter composition
can provide a separately labelled **legacy serial rebuild** witness through
that existing singleton. Keep the strict native v1 route blocked. This proposal
is not authorization to declare strict custody, restart the singleton, induce
owner loss during native work or attach the private supervisor to the host
pool. No native command starts until the challenge is resolved and host-free
command, protocol-observation and retirement controls pass.

### Proposed command and observation boundary

Reuse the existing installed recovery cases and handwritten rebuild assertions.
Keep their unmanaged admission port unchanged. Select the managed port only
with an explicit new admission value. Invoke the exact installed candidate's
lease launcher in its supported legacy mode around the resolved provisioned
Cargo command. Select the exact Cargo toolchain, adjacent rustc and rustdoc,
provisioned rustup with automatic installation disabled, one Cargo job, offline
operation and target/build paths inside the owned case. Reject inherited
wrapper, target, scope, socket, lease and cache overrides rather than silently
redirecting them. Pin the private cleaner registry and producer to the same
case. A status query is a preflight only; it supplies no compiler grant.

The proposed test adapter imports the existing installed SDK under its own
interpreter. It reuses the actual compiler resolution, query classification,
lease-descriptor release, socket connection, frame codec and invocation loop. A
restoring observer captures actual replies from that loop; it does not replace,
synthesize or reorder them. A non-cacheable request uses the existing protocol
field to keep this qualification's compiler work out of the shared cache
server. This is a test-only request composition, not qualification of the stock
rustc console wrapper or a change to its default caching behaviour. If the
installed SDK cannot support that composition without changing its admission or
ownership semantics, reject this route and retain the blocker.

Bind each observed compiler argv and case path to one invocation, peer
credentials, supervisor generation, actual admitted group, terminal exit and
independently checked scope retirement. Keep query exemptions separate from
compilations. Initial and post-removal builds need positive compiler/grant
observations; a no-change build may legitimately acquire none. Bound retained
observations and frame sizes. Reject missing, stale, repeated, disconnected or
out-of-case records. Source-level observer success is not an OS witness.

A separately surviving controller must retain the case and its supported legacy
lease until the actual Cargo process, adapters and every owned admitted scope
are verified retired. Cancellation, timeout, an unavailable scope or a changed
supervisor generation makes the case failed and retained. No installed cleaner
or fixture teardown follows uncertain retirement. Never stop, drain or inspect
unrelated compiler scopes as if they were owned. Native owner-loss experiments
remain outside this legacy route; its evidence assumes the controller survives
through verified retirement. State that limitation in every receipt rather than
importing the strict private-SDK guarantee.

### Decision gate and negative controls

Before implementation, challenge whether this composition is an established SDK
admission route, whether its ordinary-operation lease lifetime is adequate, and
whether scope/peer correlation and independently surviving recovery can be
implemented without new production conventions. A rejected assumption blocks
native execution; it does not authorize a fallback to direct rustc or a private
host-token consumer. Prefer a dedicated disposable host with a complete restart
barrier if this route cannot meet the ordinary serial boundary.

Host-free controls must exercise malformed selection, wrong source/runtime and
SDK pins, foreign or replaced socket/peer, wrong adjacent rustdoc, inherited
redirection, missing/duplicate/reordered replies, scope identity substitution,
controller interruption and teardown refusal. Plant dropped-observation and
premature-retirement defects and require the named controls to fail. Restore
exact source before ordered project gates. Only after those pass may a single
small native positive and protected control qualify the port; retain every
failed attempt. Then run the original installed build/check/test, removal and
ordinary/no-change rebuild cases at both Cargo 1.99.1 and 1.100.1, including
the existing custom/triple profile and corruption controls. Keep exact
consumer, producer, adapter, candidate wheel and framework pins separate.

This revision records an investigation and challenge, not an implemented port
or a completed native milestone. It resolves neither strict v1 host admission
nor the larger 4.2.2 concurrency and resource programme.

### Revision 3 review outcome and execution hold

Response `8159314553` inspected this plan and the exact installed SDK source.
It accepts the existing non-cacheable wire field as a plausible test-only
composition, not an established qualification route. Eight obligations remain.
The non-cacheable rustc path skips `prepare_request_environment`; do not claim
that resolution step is unchanged. Any future composition must name the exact
concrete compiler, SDK interpreter/imports, descriptor-release call, query
classification and invocation entry point. It must require the sent field and
actual `Admitted.cached == false` on the same authenticated connection.

Bind each connected socket's actual `SO_PEERCRED` to the service UID, PID,
process start and boot identity before sending. Capture every physical attempt
and retain any lost or unrecorded reply as a failed case even if a retry
succeeds. The supervisor sends its admitted reply after placement and before
compiler release. Losing that reply can hide the group name from the observer.
The wire has no request ID and live status is only a snapshot. The review does
not establish a supported way for an independently surviving controller to
account for all such work without affecting unrelated scopes. This is the
specific recovery gate; do not attempt native work while it is unresolved.

The launcher execs its workload rather than remaining a parent. A future legacy
controller must therefore be the surviving workload, cover the exact target and
build units, share the cleaner's registry and retain protection until Cargo,
adapters and attributable scopes retire. Prove protection with a real cleaner
control before release and reacquire it before rebuild. Controller loss is
unknown, not strict custody. Keep actual argv, generation, connection, uncached
group, compiler output and independently observed retirement joined. Query
exemptions or work already in an admitted scope supply no new grant.

Host-free tests also need both Cargo configuration names and their precedence,
malformed/includes/aliases, every ancestor and private home, inherited
redirection, exact provisioned rustup/rustdoc, SDK hooks restored unchanged,
missing or reordered replies, unknown scope state and disabled/no-op positive
controls. The final success and quiescence verdict must precede fixture
teardown. `Candidate.case` retains exceptions inside its context, whereas some
BDD assertions occur afterwards; preserve this distinction in every failure
receipt. The existing generic command deadline does not prove descendants
retired.

Keep this shared-host execution gate open. An isolated hosted runner can repeat
ordinary installed-Cargo acceptance independently through its established
unmanaged serial port; that work is carried separately in #144. It cannot
qualify this managed route, strict v1, owner loss or detached work. A dedicated
host whose restart barrier governs every consumer remains the recommended
alternative for strict native qualification until a complete recovery contract
or owner-authorized qualified deployment exists. No service change, native
command or custom adapter implementation is claimed by this review checkpoint.

## Revision 4: isolate every managed native consumer on a disposable runner

Revision3's shared-host route remains blocked by response8159314553. Losing an
admission reply can leave an unrecorded compiler scope, and the installed
singleton cannot grant this test authority over unrelated units. Do not retry
that route, change Rohga's service or attach another supervisor to its device.
The dedicated-host alternative from revision2 is the next bounded hypothesis.

Use a fresh GitHub-hosted ubuntu-24.04 VM, never a self-hosted or slim runner.
GitHub documents a distinct VM per ordinary hosted job and passwordless sudo on
Linux.[^hosted-vm] These facts do not establish a working systemd user bus,
cgroup delegation or native qualification. Probe the actual image first. If a
private user manager, owned slice or required retirement evidence is
unavailable, record a named blocked receipt and start no compiler. Changing
services here means only the disposable job VM, never the managed host or
deployment role.

CodeGraph MCP was queried against the exact matched Buildlimits checkout
`41cce933ff2d6cf107541a4a6d93c86009a7f78a`. The local source index has21,775
nodes and46,353edges. The default Node26 command has an ABI mismatch; the
already installed Node24 interpreter runs the same graph/MCP package without
rebuilding anything. Context identifies adapter._entry and
adapter_connection.send_compile_request, but source extraction returns null;
exact source inspection corroborates their contracts. The requested
codegraph-mcp skill remains missing. Local MCP plus named source reads is the
recorded fallback, not a claim of complete call-graph accuracy.

### Admission and custody hypothesis

One private matched supervisor is the only consumer of its own one-slot test
pool on the fresh VM. No native work is admitted on the lead host or Rohga. The
job owns the whole private compiler slice, every connection and every compiler
case. Its surviving controller can therefore enumerate and retire all work in
that slice, including a scope whose admission reply was lost, without claiming
authority over an unrelated writer. Unknown slice membership, changed
supervisor generation or unavailable cgroup evidence blocks cleanup and
publication. This does not solve the shared singleton's missing global request
correlation or qualify guildmaster's kernel driver.

The private FIFO is a test resource, not an actual /dev/guild grant. Its use is
restricted to this completely owned VM and one compiler at a time after actual
resource admission. Require the real matched supervisor to consume its slot,
create the real systemd scope and report the actual admission; no status
survey, mock token, fabricated receipt or configured capacity alone counts.
Verify scope emptiness before release/next launch and whole-slice quiescence at
each case boundary. Before any restart, the independent controller must stop
new requests and verify every old scope retired. Do not infer that closing the
FIFO handle or returning a token proves worker death. The current host-pool and
native owner-loss claims remain blocked and separate.

Preserve the ratified neutral producer/consumer convention. Use the actual
installed rust-cleanup lease launcher and stock matched build-limits-rustc and
build-limits-rustdoc entry points. Each compiler invocation gets its own strict
handoff launcher, selected by a private Cargo wrapper shim; do not reuse one
one-shot control socket across Cargo's multiple compiler children. Keep a
separately surviving ordinary outer lease over the complete Cargo command and
its owned case until Cargo, adapters and the entire private compiler slice are
verified retired. This outer lifetime also protects Cargo's own writes between
compiler invocations. It is not an additional handoff protocol. Queries,
compilations and already-admitted nested work retain their distinct semantics.

The shim may only prefix the accepted launcher/stock adapter to the exact
resolved provisioned compiler argv. Pin all scripts and modules. The actual
strict preflight must consume validated neutral rights, disable unsafe query
bypass when required and deliver the custody control to the matched SDK. The
matched stock adapter disables shared caching for leased work. Require actual
same-connection cached=false, custody acknowledgement and real compiler output;
a request setting or an ordinary legacy fallback cannot pass. Keep the accepted
producer fence after uncertain transfer. Do not monkeypatch framing, retries,
signal policy or execution to manufacture this outcome.

A lost reply is still a failed attempt. Whole-slice ownership supplies bounded
recovery, not success evidence: independently stop and verify all owned units,
retain the affected fixture and report incomplete qualification. Neither a
missing reply nor a deadline authorizes running the installed cleaner. Native
owner-loss, detached cache work and many-agent stress remain later directed
qualification milestones; this serial route cannot close them.

### Source integration and bounded milestones

The frozen predecessor for this route is now #144 at
`ab4b1c6a390bf8a90544476252335eb63cc439a5`, runtime
`c46dbe31dc1ea936073149fb3f6f111f47eb071f`, after its implementation and
qualification assessments cleared. Its bounded installed runner, wheel
identity, command capture, source manifests, native provenance, failure
publication and17case rebuild matrix replace no code here; reuse them.
Forward-merge that predecessor once, retaining this branch's investigation
history and both parent histories, and target #144. Preserve the old #137 base
receipt as historical. This is adoption of the current combined producer and
qualification fixes, not transfer of an old native result to a new binary. Do
not continually restack while either layer is actively repaired.

M1 first qualifies the selected command boundary without native compilation.
Use existing CmdMox conventions, deterministic ports and pure acceptance
contracts for exact source/consumer/script pins, VM selection, one-slot
resource floor, user manager/slice ownership, peer/generation, raw reply order,
uncached admission, independent complete-slice enumeration and final
quiescence. Cover wrong adjacent rustdoc, Cargo config/includes/aliases and
inherited wrappers, lease refusal, missing/duplicate/reordered receipts, lost
admission replies, controller cancellation and failed retirement. The tests
must show no cleaner or fixture deletion on uncertain work, and prove a
positive reaches the selected stock adapter rather than a no-op or unmanaged
path. A mocked OS witness is not native admission. Sketch the acceptance state
machine and its invariants before implementing the pure validator; generated
bounded histories must use an independent or metamorphic oracle, never a second
proof-only implementation.

M1 also adds an opt-in hosted capability probe with no compiler work. Reuse the
repository's pinned action and installation conventions. Assert fresh hosted VM
identity, actual uid/boot/generation, supported cgroup hierarchy, bounded
memory, free space and a functioning disposable user service. Record all
installed candidate/consumer pins and teardown. Creating a user manager is
permitted only on that ephemeral VM, with no credentials in logs and no
production secrets. A successful capability probe is not a Cargo or
resource-grant witness.

M2 starts only after the admission/custody/retirement design challenge and M1
negative controls clear. Run one small actual Cargo1.99.1 case, one protected
control and a per-unit Cargo1.100.1 case before the complete17case matrix.
Initial/post-removal code generation requires real grants and output. A fresh
no-change build may acquire no compiler grant. Keep build/check/test,
custom/triple profiles, conditional lock creation, exact removals, protected
complements and ordinary/no-change rebuild assertions unchanged. Retain the
existing corruption controls and add missing-admission, disconnected custody,
no-op compiler and disabled-removal negative controls with real named failures.
Qualify the installed wheel/command, not just the checkout.

Keep every Cargo target/build path in its owning project worktree, one Cargo
job, offline operation and no automatic toolchain installation. Establish
resource floors before provisioning and before every case; provisioning and
admission are distinct phases. Bound wall time, captured text, JUnit and total
retained evidence with the existing helpers. An independently surviving
watchdog owns recovery of the entire private slice and checks descriptors and
retirement before removing only its own fixtures. Move or gate case teardown so
final BDD and evidence assertions happen first. A timeout, returned token or
successful Harness.close is insufficient. Record excluded attempts and actual
teardown.

Allow up to10coherent test modules, each below400lines,2,400net qualification
code lines,200workflow/configuration lines and1,200prose lines for this route.
Reuse existing ports/helpers before adding any abstraction; record narrow test
reuse in the developer guide and repository layout. No cleaner runtime,
Buildlimits product code, default, release pin or deployment change is
included. Run all eight ordered project gates with two pytest workers and
CodeScene at each implementation milestone; native and capability lanes are
additional explicit gates. Record every skipped/unexecuted lane as blocked.
Obtain current whole-plan, proof and all saved-row dispositions before
readiness and formal review. The whole-roadmap managed concurrency task remains
open beyond this bounded serial route. Commit this plan checkpoint before
integration or code.

[^hosted-vm]:
    [GitHub-hosted runner reference](https://docs.github.com/en/actions/reference/runners/github-hosted-runners),
    VM isolation and administrative privileges, consulted29December2026 through
    the requested Firecrawl search workflow. Actual user-manager capability
    remains a required experiment.

## Revision 5: make M1's lifetime and observation obligations concrete

Response8171409621 permits M1 host-free work and the no-compiler capability
probe, but keeps M2 blocked on eight concrete obligations. This revision
specifies their implementation hypotheses. It does not claim that the
observations or recovery work. Demonstrate them under M1, then obtain the
command/receipt/retirement challenge again before any native M2 command.

### Controller and compiler launch sequence

The surviving watchdog/controller holds actual shared leases directly through
the existing LeaseRegistry API for the exact canonical target and build units.
It owns the same private registry the installed cleaner uses. Its lease fds
stay non-inheritable; Cargo starts with close_fds and no inherited legacy or
strict offer fields. Reject inherited offers before creating this environment;
never silently strip a caller's offer. The controller's independent descriptor
remains held throughout Cargo's writes and verified retirement. This avoids
putting an outer legacy offer into a strict child, which the producer correctly
refuses. Prove the selected units by the existing resolution function and
actual held-descriptor identities, not by a separately invented path rule.

The private rustc shim receives Cargo's resolved real compiler as its first
argument. After verifying that exact certified path and the private invocation,
its top-level vector is:

```text
rust-cleanup-lease --lease-handoff v1 -- build-limits-rustc REAL_RUSTC ARGS...
```

The private RUSTDOC shim receives rustdoc arguments, not a compiler path:

```text
rust-cleanup-lease --lease-handoff v1 -- build-limits-rustdoc ARGS...
```

Every executable above is an absolute verified installed path in the owned
candidate or matched-consumer environment. Pin BUILD_LIMITS_RUSTUP and the
explicit toolchain; verify its rustdoc resolution equals the certified adjacent
binary before accepting the invocation. No installer or network fallback is
allowed. These vectors name the existing accepted CLI, not new product flags.

Already-admitted nested work must not receive another strict offer. Use the
matched SDK's existing admitted-scope rule only after independently checking
actual membership in the owned live scope and the current generation. A foreign
marker, missing scope or inherited custody field refuses. The shim then
delegates to the existing stock adapter without a new handoff; nested work
stays under its actual parent's accounted scope and controller lease. Record it
separately from a new grant and exercise its actual rejection and positive
paths. The outer controller remains alive for Cargo's test binaries, build
scripts and own filesystem writes as well as compiler children.

### Observation prototype, not a new protocol

The stock caller does not expose all reply fields. M1 will test a private
standard-library Python profiling observer, installed only in the owned SDK
interpreter's site customization, over the unmodified pinned SDK code. The
cleaner interpreter remains separate. It neither replaces SDK functions nor
changes their arguments, return values, framing, retries, signals or dispatch.
Record this additional qualification input's exact source and interpreter; do
not call it uninstrumented performance or stock-environment qualification.

Capture only explicit allowlisted function call/return events from exact pinned
SDK code objects. At send_compile_request observe the actual connected socket,
peer credentials, invocation argv, leased/cacheable fields and control
identity. At receive_reply observe the decoded actual reply on that same
connection, including Admitted.group/cached and terminal exit. At the
supervisor's `_arm_scope` observe its actual scope handle/control and
successful exact armed reply, then join the corresponding requester/group and
real physical scope. Corroborate the producer fence and original held
descriptor independently. The journal/status alone cannot substitute for this
evidence. Prototype the join against actual Python-only supervised work before
any native compiler.

Callbacks retain only bounded whitelisted scalars and write owned per-process
records. They must not copy environments or credentials. Observer failure,
missing/duplicate/disconnected events, unexpected code/import identity, output
overflow or incomplete finalization makes the lane inconclusive and blocks
cleaner invocation; it must not change SDK execution to manufacture a receipt.
Test original call/return/error identity and observable output with and without
the observer. Include a dropped observation and a falsely successful arm result
in the bounded negative controls. If the exact same-connection/custody join
cannot be demonstrated without changing SDK behaviour, leave M2 blocked and
revise this boundary. Profiling is a test observer, not a product dependency.

### Quiescence and watchdog ordering

Use one exclusively locked session on the VM and a dedicated private user and
manager. The controller/watchdog runs outside the parent slice it owns and may
retire. Put Cargo, its adapters, test/build-script children, the supervisor,
compiler scopes and producer custodians inside declared owned boundaries. A
complete collector recursively enumerates the relevant cgroups without skipping
unreadable names. Compare device/inode, mount, unit identity and generation;
unknown, malformed, replaced, unexpected or foreign membership refuses. Do not
reuse slice_member_pids as an assertion of complete observation.

For each Cargo command first freeze new controller launches. On completion or
failure, stop Cargo/adapters and verify their owned units retired; stop the
private supervisor and verify its unit plus held pre-placement children
retired; then drain the remaining owned compiler/custodian boundary and
independently verify the entire parent empty. There must be no surviving source
that can repopulate it. Only after those checks may the controller release its
outer leases or invoke the cleaner. A subsequent command uses a newly verified
supervisor generation; no pool restart/refill occurs while old work can
survive. A lost reply remains failed even when this bounded recovery succeeds.
Add late-request, pre-placement-child, unexpected-unit,
unreadable/replaced-cgroup and controller-loss controls. Controller loss stops
qualification; it is not a strict owner-loss success. The surviving watchdog
retains protection while it reconciles only its owned units.

Gate case deletion on every pre-teardown BDD, physical, receipt and quiescence
assertion. Then check actual absence separately and fail final publication if
it is false. A failed/uncertain case stays untouched while the VM exists.
Export bounded credential-free manifests, statuses, hashes, actual commands and
refusal facts before normal VM disposal; never promise survival of the tree
after the VM is destroyed. Cancellation or runner destruction can prevent
export, in which case evidence is unavailable and teardown unproved.

### Numeric admission and milestone disposition

Retain minimum12GiB available and strict below99percent usage at setup, every
case boundary and before each cleaner call. Require at least2GiB available
memory, using the lower of MemAvailable and the applicable cgroup's remaining
memory budget; unreadable/unbounded evidence is reported explicitly. Require at
least two available CPUs and admit one compiler slot with Cargo jobs1. The
session lock prevents a second qualification controller. Record hierarchical
memory/process/resource facts for the entire owned workload boundary, including
supervisor workers and non-compiler Cargo work; account for the external
watchdog separately. Low disk/memory, a competing session or an out-of-boundary
worker blocks native work and cleaner invocation. These floors are constraints,
not guarantees that the runner will meet them.

Preserve17cases across all five toolchains, after the two small early native
positives and protected control. Requalify the final merged candidate, wheel,
SDK imports, shims, observer and supervisor configuration; the unmanaged #144
receipt remains separate. M1 may implement host-free controls and the real
Python-only capability/observation probe now. M2 stays blocked until those
results and the complete controller/receipt/retirement sequence are reviewed.
All production-host, kernel-driver, native owner-loss, cache and scale claims
remain outside this bounded route. Commit this response before adopting the
frozen #144 source and implementing M1.

Source reconciliation before the one-time merge finds that the current #137
ancestry also carries the accepted five-root/truthful-coverage work absent from
the #136 base of #144. The shared merge base is
`cb70631c8653e2f05b1c9138f09785bdf6feaf02`. Preserve that root selection,
coverage, CLI and telemetry behaviour while adopting the newer custody guard,
producer and bounded installed harness. Neither side may overwrite the other's
accepted work. The joined runtime will therefore have a new identity rather
than simply c46; qualify that exact result and do not transfer either parent's
native/companion receipt. Reconcile conflicts by responsibility, retain both
parent histories and run the root/CLI, custody/guard and installed suites plus
all ordered gates before committing the integration milestone. This is adoption
of existing accepted work, not new root scope or cleaner policy.

The no-commit adoption merges published planning head
`f78137936237801c8ea0a03efeccb2cafe65cdf5` with frozen #144
`ab4b1c6a390bf8a90544476252335eb63cc439a5`. Conflict resolution preserves both
allow-list arrays, all five existing property rows absent from the incoming
table, and the explicit root skipped-accounting assertion alongside the
incoming atomic helpers. The exact automated property inventory now contains
123functions. The staged runtime before gates is
`05b0a4ef6abff49b833728ff6b93402a105cdc8f`; it is neither parent's runtime.
Root/coverage, custody/guard and installed tests plus all gates must qualify
it. The inherited isolated unmanaged installed-Cargo workflow remains a
separate accepted reference lane; its results cannot qualify the new managed
route or clear M2. No managed native command or capability probe has started.

The one-time source adoption passes all eight ordered local gates at tree
`fbad66a065068892d603515e143cfe933235b4b3`, runtime
`05b0a4ef6abff49b833728ff6b93402a105cdc8f`. The 80focused
root/CLI/custody/installed cases and one snapshot pass; the full suite
passes4,112tests/810explicit optional/native skips/13snapshots in130.42seconds.
The
[durable source receipt](../design/managed-candidate-integration-2026-12-29.md)
records conflicts, preserved property rows and both parents. PR137 remains an
additional prerequisite alongside immediate basePR144; this is the same root
history, not a competing implementation. M1 host-free/capability work remains
open and M2 stays blocked. The synthetic profiling prototype supplies no native
or real cgroup acceptance. Publish this validated integration milestone after
renewed documentation gates; record the actual merge commit and new base/head.

## Revision 6: compiler-free capability submilestone M1a

The source join and independently downloaded unmanaged reference above now
exist at `b4b877fe`. They do not satisfy M1 or M2. Review8171409621 permits
compiler-free M1 investigation. This revision makes that first submilestone
concrete before implementation; M1b still owns SDK observation, request
correspondence and complete boundary retirement. M2 remains blocked.

M1a adds an explicit capability phase to the existing installed-qualification
Cyclopts command and the same installed-Cargo workflow, before any toolchain
provisioning. Reuse the existing hosted survey, private leased task, bounded
Cuprum capture and fixed upload catalogue. Do not impersonate another workflow
or infer actual hosting from environment flags alone: acceptance also requires
independent Actions API and downloaded packet correspondence. Pin this job to
ordinary `ubuntu-24.04`, whose disposable VM is the ownership boundary.

After the existing survey and explicit resource checks, create a uniquely named
private test account only if it does not already exist. Start only that new
account's user manager. Use a fixed harmless sleep service in a uniquely named
private slice to observe its actual UID, main PID, invocation and cgroup. The
controller stays outside that slice. Capture the service and slice membership
while the fixture lives, stop the service, prove its owned process and slice
retired, then stop that new user manager and disable its linger setting. No
Cargo, SDK compiler, production unit, host grant or cleaner runs in this phase.

Every external command uses fixed absolute programmes and bounded captured
output/deadlines through the existing Cuprum port. Command arguments derive
only from validated decimal run/attempt IDs, observed new UID and fixed unit
names. Refuse existing accounts, unexpected identities, missing or changed
cgroup evidence, a failed action, missing manager, insufficient resources or
uncertain teardown. Record partial failure before export. Do not remove the
account/home or delete an uncertain fixture: retain it while the VM exists. VM
disposal can end that retention; cancellation may prevent final export.

Require12GiB available disk, strictly less than99percent use, at least2GiB
available memory under the actual cgroup limit, at least2available CPUs, and no
existing managed device/helpers. This compiler-free probe is not an admission
grant. A positive capability receipt proves only the fixed fixture and its
actual teardown. Add a separately bounded capability receipt to the packet with
an explicit schema; historical23-member packets stay historical. Do not
silently interpret missing capability evidence as success.

Before the milestone push run the full ordered repository gates. Host-free
tests cover command shapes, launch/stop ordering, every refusal and partial
retirement failure, identity/cgroup substitution, numeric resource boundaries
and receipt semantics. Use CmdMox at the actual command port and independent
physical observations at the actual hosted boundary. Include a negative control
that withholds retirement evidence and fails before success can be recorded. An
unavailable hosted manager is a blocked capability gate, not a green native
qualification. Preserve all17unmanaged recovery cases as a distinct reference.

New test-only capability modules own only this fixed VM fixture and its
receipts; they are not generic account or service management abstractions.
Reuse existing identity, command and task helpers rather than widening them.
Keep within the existing ten-module/2,400-line implementation budget. No new
production port or runtime dependency is introduced. Independent M1a evidence
and the remaining M1b design obligations are required before M2 can proceed.

## Revision 7: M1a challenge dispositions before physical execution

Full-read response8172736967 inspected head38fb4c7f and plan blob
`fb09f0078e74b6e32d99077c42b5178871bce4b7`. It permits M1a implementation
subject to seven concrete controls and leaves M1b/M2 blocked. Adopt every
control rather than transferring unmanaged acceptance.

First, M1a is an explicitly selected compiler-free attempt, never an automatic
prelude to native work. Add the PR label `qualification:capability-only` as its
selection, and support the equivalent workflow-dispatch mode once the workflow
is on main. The workflow is currently absent from main, so dispatch alone would
make pre-merge physical qualification circular. The scoped PR label avoids that
dependency without changing repository variables or any production service.
Select capability versus unmanaged mode once, guard both toolchain provisioning
and native execution, and test success, refusal and cancellation routing.
Ordinary unmanaged attempts keep their separate packet and assertions. Do not
add a mandatory capability member to historical or current unmanaged packets.

Before any privileged command, independently match the API's current PR, run,
attempt, exact candidate, base, workflow identity, selected mode and job to the
checked source and the ordinary hosted `ubuntu-24.04` runner. Reject forks,
unexpected owners, labels, jobs, identities or conflicting metadata. Keep
workflow credentials in the metadata-fetch step only; every fixture command
uses an explicit clean environment. Environment flags alone do not authorize
account creation. Acceptance repeats these joins against independently fetched
run/job metadata and the downloaded closed packet.

Exclusive account creation must return success before its observed name, new
UID, home and manager become owned. A timeout after creation remains unknown,
not permission to adopt the resulting account. Validate bounded ASCII
identifiers and reject collisions or UID/home substitution. Never remove the
account/home. The controller must remain outside both the fixture slice and the
new user's manager. Original live PID/start identity, invocation, UID and held
cgroup handles precede stop. Unit/cgroup identity, original process retirement
and slice emptiness precede manager stop and verified linger disablement;
recheck no repopulation before success. Failed or unreadable evidence stays
failed even if recovery commands later return zero.

Recovery attempts every still-owned stop action after intermediate failures
without broadening ownership. Generic command deadlines do not prove child
retirement. Record failure when possible, preserve uncertain fixtures while the
VM exists and retain bounded partial evidence. No cancellation/export guarantee
extends past VM disposal. Measure disk on both the evidence task and
account-home filesystem, effective CPU quotas/affinity and all applicable
memory ancestors, including the controller. Unknown or hidden limits refuse.

M1a gets a separately versioned capability-only closed packet. Its local
publisher and independent semantic validator bind the original fixture and
retirement evidence to source/run/attempt and label/mode selection. A missing
or failed probe cannot become a successful packet. Preserve the existing
23-member unmanaged contract exactly. Host-free tests include all seven review
controls and an actually failing withheld-retirement control. Physical
acceptance requires the exact hosted candidate and independent packet readback.
M1a does not establish the cleaner's installed systemd acceptance.

## M1a implementation boundaries after the challenge

The seven dispositions now require independent closed-packet validation and
explicit separation of observation from lifecycle control. Keep twelve coherent
test modules and at most2,800net Python lines for this slice, rather than
forcing the initial ten-module/2,400-line estimate through the400-line file
limit. This is a bounded refinement of qualification code organization, not a
production abstraction or new eviction scope. Native work remains blocked; the
compiler-free physical attempt still requires every prior gate.

The extra boundaries are the pure capability observation contract versus packet
curation, and held-handle observation versus lifecycle/recovery. Committed
version-one command vectors live in a small JSON contract rather than a large
dispatch table. They admit only the fixed account, manager, service and stop
vectors. Local tests use explicitly synthetic metadata and process/scope
records, alongside actual self-pidfd reads, actual directory substitution and a
held ordinary-file population control. None is called a real hosted cgroup or
systemd witness.

Proof sketch: account authority starts absent and becomes known only after
exclusive successful creation and fresh UID/group/home binding. Unknown
creation cannot enter the service lifecycle. The selected capability route has
no native dispatch edge, and the downloaded job must independently show both
native steps skipped. Completion requires live original process/scope
identities before stop, actual original pidfd exit and repeated original-scope
emptiness, verified manager stop and persisted linger absence. A command
return, error or deadline cannot supply a missing observation. Failure is
absorbing for that attempt even when recovery later succeeds. Recovery attempts
each still-owned stop and retains its individual outcome.

The generated budget property has a finite integer domain: increasing free disk
while decreasing used disk by the same amount, increasing available memory and
increasing available CPUs preserve an admitted budget. Total disk and the
observation types stay fixed. This follows from monotone lower bounds and the
strict used/total inequality; no claim extends to missing observations,
changing mounts, actual capacity grants or process races. Directed ancestor,
equality and malformed-evidence controls complement it. Verus would add an
unneeded duplicate implementation and distribution cost for this test-only
predicate; retain the established Python verification path.

M1a.0 isolates the existing packet-allocation/finalization refactor as a
checkpoint commit before the functional feature. The native catalogue, semantic
predicates, publication fields and manifest bytes remain unchanged. M1a.1
completes the host-free source/controls milestone and runs the ordered gates
before its one CI push. M1a.2 then runs the explicitly selected hosted physical
probe and independent closed-packet readback. Neither checkpoint marks M1b, M2
or either numbered roadmap task complete.

### Source-controls checkpoint

The [source receipt](../design/managed-capability-source-controls-2026-12-29.md)
records4,239passing tests,810explicit optional/native skips,13snapshots, three
detected and exactly restored helper mutations, and all eight gates. Only exact
GitHub API spellings needed dictionary corrections after the full test run;
code, workflow, project and lock bytes remained frozen. Source controls do not
constitute the unrun hosted physical gate.

## M1a command-boundary repair after the first hosted attempt

Run52454495812 at0a08a1d9 failed at the initial account-creation deadline;
creation remains unknown and no account was adopted. Both native steps were
skipped. The independently downloaded nine-member failed packet has artefact
ID18115109912 and SHA256
`61eaa94c6512a2888344a9c9d1bef7e3f88ec6bad67725300ec8fd6854f1e1fa`. This is a
failed physical attempt, not acceptance. Act passed; source CI also found three
dispatch tests assuming a virtual-environment interpreter under its
system-Python coverage runner.

Independent challenge8175490271 inspected0a08a1d9 and the digest-verified
Cuprum0.1.0 wheel. It supports actual output discard for exit-only commands,
while retaining bounded captured output for every inspection command. A local
controlled descendant demonstrated the pipe mechanism, but neither that control
nor a future success diagnoses the earlier hosted timeout.

M1a.3 first adds failing non-privileged controls for the exact captured-echo
path versus a discarded-output path, actual non-zero exit, live-child timeout,
interrupt, and controlled descendant retirement. Add a bounded exit-only
function to the existing checked_run helper; no existing equivalent supports
both capture=False and echo=False. It reuses the established deadline and
cancellation machinery. Its scope is commands whose output is deliberately
unused; captured and checked command APIs retain their current contracts.
Record discarded streams as null with an explicit output policy. Version the
capability result as2; retain the packet envelope and fixed command-vector
versions as1. Independently reject missing or contradictory output policies,
discarded inspection evidence and old result versions. Unknown creation stays
failed; actual zero exit and fresh account binding remain prerequisites. Keep
the20second command limit and all original process/scope retirement checks.

The CLI dispatch test must explicitly supply its synthetic locked prefix and
run under both the local virtual environment and a simulated system prefix. Do
not weaken the production interpreter guard. Run focused controls, then all
eight ordered gates before one repair milestone push. The next fresh hosted
attempt must still prove actual live fixture and original retirement, followed
by independent downloaded packet verification. A further timeout with actual
discard excludes inherited capture pipes for that attempt only. M1b and M2
remain blocked by their existing peer, custody and complete-boundary duties.

The user requires avoiding the warning associated with agent launches. No
Daybreak or delegated process is used. Lead-owned bounded controls and the
independent GitHub challenge replace unavailable delegated falsification; this
does not claim the hypothesis-debugging skill's delegated workflow ran.

M1a.3 adds one dedicated real-process test module (under140lines) and the
existing shared helper's exit-only function. The repaired capability slice is
bounded to13modules and3,100net Python lines; the earlier12-module ceiling
records M1a.1's source boundary. This increase supplies the review's
independent actual stream, deadline and interruption controls without forcing
unrelated lifecycle tests together or weakening the400-line per-file rule.

M1a.3.0 isolates the shared observer-admission guard extraction and removal of
its superseded two-location duplication exception as a checkpoint before the
functional repair. Existing actual observer-refusal tests and the added
discard-route refusal control cover the reused rule. Full gates still run on
the final combined candidate before the milestone push.

### M1a.3 source qualification

The [repair receipt](../design/managed-capability-command-repair-2026-12-29.md)
records all eight gates, 4,257 passes, 810 explicit skips and 13 snapshots. The
actual helper mutation detects re-enabled capture, then restores the original
bytes exactly. The current receipt covers source controls only; the fresh
exact-source hosted physical gate remains pending.

## M1a.4: observe the actual creation deadline without widening authority

The second physical attempt, run `52459804125` at `0978f9a1`, still failed
before creation became known. The independently checked failed packet records
actual discard/null streams, one unknown command, no account or service, and
both native steps skipped. Independent response `8176100910` inspected the
exact source and pinned Cuprum wheel; it permits an internal observer only on
the verified no-output branch, subject to six controls below. It executed no
tests and did not independently verify the hosted packet.

First implement failing host-free controls, then one bounded diagnostic module
and a dedicated test module. The repaired slice ceiling becomes fifteen
coherent modules and 3,700 net Python lines; no file exceeds 400 lines. This
increase addresses two actual physical failures and the reviewed diagnostic
obligations, without adding product scope or a native execution route.

Register a synchronous internal Cuprum event recorder only around the initial
exit-only creation command, after the existing external-observer refusal. Keep
all captured inspection guards unchanged. Admit only a bounded sequence of
plan/start/exit scalars: no output lines, environment, arbitrary locals or
process-tree walk. Bind the installed Cuprum version and actual no-output
flags; a source control must reject any stream-consumer construction while a
real large no-newline producer still finishes.

The start hook must not throw after spawn. Its only process operations are
non-blocking pidfd creation and a non-reaping own-child check with waitid,
WNOWAIT and WNOHANG. The controller starts one command at a time and no other
child launcher runs inside the synchronous callback; a reaped, foreign,
substituted or unavailable PID remains unknown. Do not infer a useradd child
from the direct env/sudo process. Hold the original descriptor until the call
ends. Do not read proc files inside a callback or infer liveness from a PID
alone. Unexpected observer errors become a bounded failure flag; report them
after cancellation or return, before creation could grant ownership.

Add a narrowly scoped optional pre-timeout observation to the existing
exit-only deadline helper. It may only poll the held original pidfd without
waiting and update bounded in-memory fields. It must run before cancellation
changes the process evidence, preserve the deadline/cleanup if it fails, and
never authorize anything. Existing capture/checked APIs retain their behaviour.
The synchronous diagnostic contains no blocking reads or arbitrary callbacks;
this is a stated timing assumption alongside normal scheduling. Test a stalled
asynchronous diagnostic and a failing pre-timeout observation to establish that
neither can turn the deadline into success or avoid command cancellation.

Test actual live and immediate-exit children, unavailable pidfd, non-child/PID
substitution, inherited external hooks, nested calls, cancellation and a late
callback. No hook error may escape before Cuprum enters its process wait.
Detach observers and close every owned descriptor on success, failure and
cancellation. Retain bounded diagnostics only in failed evidence; successful
result version two keeps its exact fields and cannot include diagnostic
substitutes for account or retirement evidence. Challenge a rehashed failed
packet to prove it cannot qualify. Do not adopt an uncertain account.

M1a.4 requires actual focused controls, ordered gates and one changed-source
hosted attempt, then independent packet inspection. A missing start event is
unknown, not evidence that no child was created. A pidfd exit does not prove
successful account creation or descendant retirement. Keep the 20-second
command deadline and all original physical gates. M1b and M2 remain open.

### M1a.4 containment refinement after the local incident

The [containment decision](../design/capability-command-containment.md) records
the local stale-mock breach, read-only incident retention and pending owner
cleanup decision. Immediate local containment preceded this amended checkpoint
so tests could not repeat the privileged call. Independent response8176831907
rejected launcher-name inference. The implemented refinement uses
execution=None for all launchers, an admitted driver grant with finally
revocation, explicit fake test ports and a private missing test launcher.
Fixture-specific boundary validation still follows account binding; do not
claim it occurs before creation.

The bounded slice permits seventeen new modules plus changes to existing
helpers, with a ceiling of 4,400 net Python lines and every code file below 400
lines. The increase supplies the reviewed containment and diagnostic controls
after two actual hosted failures and the local incident. It adds no product
scope or native route. Existing helpers own bounded execution, stream capture,
pidfd polling and test isolation; the new CmdMox helper is confined to exact
private-shim interception. The developer guide records these reuse boundaries
and qualified static-analysis exceptions.

Before the next source milestone, detect omission of default denial, lifecycle
revocation and each inactive callback guard using execution-trapped or harmless
child controls. Preserve exact source restoration and the local account's
pending disposition. Run the actual complete gates with new files staged, then
push the changed-source milestone and inspect its hosted result independently.
Do not retry the unchanged failed workflow. M1a physical acceptance, M1b and M2
remain open.

## M1a.5: bounded initial home and complete failed-start recovery

Current source milestone `160db6d9` passes ordinary CI, Act, mount and sweep
lanes. Capability run `52478614458`, job `162347343668`, failed at the
unchanged 20-second initial creation deadline. Independently downloaded artefact
`18126857618` has 10,210 bytes and SHA256
`5816d84896fbbaad1e0fde7b611b1ede53996ec23ffa03dd008b81b3e527fa86`. Its
nine-member manifest, per-file hashes and sizes match. The diagnostic binds an
unreaped direct child, reports it not exited at the zero-time deadline poll,
then closes the pidfd. Only plan/start events exist, with no observer failures.
Creation remains unknown; both native steps skipped. This neither identifies a
descendant nor diagnoses either preceding attempt.

Source challenge response
[8179037505](https://github.com/leynos/rust-cleanup/pull/142#issuecomment-8179037505)
inspected the exact source and pinned Cuprum wheel but ran no tests and
inspected no hosted packet. It accepts the primary port and observer controls,
subject to four repairs: complete slice recovery including interruption inside
recovery; a trapped substitution control and explicit fallback limit; evidence
for the standalone controller precondition; and rehashed diagnostic extras
through the independent packet verifier. Implement all four before another
hosted attempt.

A targeted Firecrawl search and fresh primary issue read found
[runner-images 13048](https://github.com/actions/runner-images/issues/13048#issuecomment-3327155375).
The runner maintainer attributes long useradd calls to substantial tool caches
in the default skeleton. The
[useradd manual](https://man7.org/linux/man-pages/man8/useradd.8.html) defines
an explicit skeleton with home creation. This is a plausible cause, not a
diagnosis of our failed VM. Design challenge
[8179130834](https://github.com/leynos/rust-cleanup/pull/142#issuecomment-8179130834)
requests an independent challenge of the following bounded repair.

### Scope, invariants and proof sketch

Use a committed minimal skeleton containing one bounded inert marker. Pass an
absolute skeleton argument derived from the verified candidate checkout, with
an exact root-relative suffix in the versioned command contract. Bind the
checkout in the receipt and require an independently supplied job checkout path
at verification. Before granting the real execution port, validate the source
revision, every directory component, exact members, ownership, kinds, links,
ACL/xattr absence and pinned marker bytes. Recheck source identity at dispatch
and after creation. The admitted single-consumer VM and stable checkout during
useradd are explicit assumptions; a pathname check is not race-freedom proof.
After exclusive successful creation, verify the copied home marker and original
home identity before granting account ownership or starting its manager. Refuse
inaccessible or unreadable home evidence; do not widen permissions or add a
privileged generic reader. Unknown, substituted or unexpected input preserves
failure. The marker is evidence of the selected small fixture, never evidence
of process or scope retirement. Intentionally version the closed fixture
command/result contracts if required; keep product and unmanaged contracts.

Validate the admitted standalone controller's single Python/native task,
absence of existing direct children and default child-signal handling. Audit
the sequential driver and pinned subprocess path for a second child launcher
during the synchronous binding window. Refuse missing or conflicting facts.
Keep the non-blocking callback and normal-scheduling assumptions explicit; no
arbitrary synchronous callback timing guarantee is claimed.

After a service start was attempted, recovery independently attempts service
stop, owned slice stop, manager stop and linger disable. A failed or
interrupted action cannot suppress the remaining bounded attempts. Retain each
outcome, propagate interruption after those attempts, and never convert
recovery command returns into successful retirement. Default-denied ports
remain primary; the session missing-launcher fixture is only a setup-time
fallback and does not constrain arbitrary same-UID test code.

### Milestone and acceptance

The repaired slice permits twenty new coherent modules, existing-helper changes
and at most 5,400 net Python lines; every code file remains below 400 lines.
Any new helper is confined to these fixture pre-creation/home checks, after a
sweep of existing bounded-read, deadline, identity and test helpers. Document
reuse and keep unrelated product abstractions out of this repair.

1. Commit this challenged planning checkpoint before source implementation.
2. Add host-free failing controls for slice-stop omission, interrupted recovery,
   substituted missing launcher, controller conflicts, skeleton
   identity/content faults, copied-marker faults and rehashed diagnostic
   extras. Use actual owned disposable files/processes and command traps; never
   execute local useradd.
3. Implement the bounded repair. Preserve exact vectors, the 20-second deadline,
   unknown-creation refusal, original held handles and all retirement checks.
4. Establish actual targeted negative controls and source restoration. Run full
   ordered local gates with new files staged and frozen; retain exact source
   hashes, failures, commands and limits. Publish one source milestone.
5. Inspect the fresh changed-source compiler-free hosted attempt and downloaded
   closed packet independently. A fast command alone is insufficient: require
   the copied fixture and original process/scope retirement. M1a stays open on
   any failed observation; M1b and M2 are separate successor work.

Do not increase the deadline, alter global skeleton contents, adopt a timed-out
account, remove the pending local incident account, start a native experiment,
or claim any production release/deployment action. The owner cleanup question
remains pending independently of this work.

### M1a.5 design resolution

Response
[8179190909](https://github.com/leynos/rust-cleanup/pull/142#issuecomment-8179190909)
accepts the bounded direction subject to six conditions. It correctly rejects
assuming sudo preserves a relative cwd: sudoers may override it. Resolution
[8179329845](https://github.com/leynos/rust-cleanup/pull/142#issuecomment-8179329845)
adopts an absolute checkout-bound argument, source/copy rechecks, refusal of
inaccessible homes, actual watcher verification and intentional contract
versioning. No root reader or home-permission widening is authorized by this
repair.

Audit the actual selected package/binary, account-creation configuration and
known pre/post-hook directories in the admitted VM. Reject unexpected hooks and
retain bounded observations. Account databases, subordinate IDs, logs and any
mail-spool effect are confined to that disposable VM; the minimal skeleton is
not a bound on every useradd effect. Upstream shadow 4.13 establishes relevant
code paths, not byte identity with Ubuntu's selected patched build. Actual
copied-marker/member observations must establish deployed behaviour, not exit
zero alone.

The existing anchored and descriptor-close helpers provide no-link opening
below the checkout and complete descriptor cleanup. A narrow read-only prefix
opener traverses absolute components above the explicit checkout/home boundary;
those prefixes may cross devices. The existing destructive opener retains its
same-device restriction. Below the checkout, source components stay on its
device; the copied marker must remain on the observed home's device. Existing
bounded Git/capture helpers provide selected-source evidence. A
qualification-only pre-creation helper may compose these checks and the
controller conditions. It is not a new cleaner port or generic root supervisor.

### M1a.5 source organization and non-vacuity checkpoint

Actual formatting exposed 5,314 net Python lines across twenty new modules,
with each changed code file below 400 lines after separating OS observations
from pure identity predicates. The bounded ceiling is revised to 5,400 lines
for these reviewed controls; no additional feature, root command or product
policy is included. The existing identity module owns the pure closed records;
the new pre-creation helper owns bounded OS/source observations. Keep them
separate rather than enlarge a code file past the repository limit.

A first local filesystem run revealed an unrelated EXDEV refusal above the
fixture boundary: the local temporary directory is mounted separately. Those
broad exception tests could otherwise pass vacuously. The read-only prefix
opener now handles mounts above an explicitly owned source/home boundary,
without changing any production destructive opener. Negative controls assert
the intended member/kind/permission/attribute refusal, not any exception.
Twenty-six such controls then passed; the added image-audit cases bring that
module to thirty-one. Full focused integration reports 200 passing tests. Full
source gates and physical acceptance remain pending.

### M1a.5 qualified import and fixture reuse

The full clone gate found one real repeated stat projection, one existing
owned-marker fault helper and a type-only import block. Source/home observation
now shares its qualification-only stat projection while preserving the existing
five home fields. New tests reuse the existing owned-marker replacement helper;
no second implementation or root fixture action is added. After the functional
checkpoint, extract that helper from its current test module into the existing
fault-support module in a separate atomic refactor, preserving all callers.

Only the exact checked_run/managed_capability TYPE_CHECKING import pair
receives an import-only exception. Its unnamed top-level fragments cannot use
function selectors. No runtime clone, global threshold or new fixture execution
route is waived. The existing import-facade follow-up remains in force. Re-run
all source gates and final mutation controls after these clarity changes.

### M1a.5 independent source refinement before the next hosted attempt

Response
[8181201615](https://github.com/leynos/rust-cleanup/pull/142#issuecomment-8181201615)
retrieved source checkpoint `283049df` and verified its tree
`38009e88e395bdd5d132a6abe4921877f6de9e44`. It inspected source and fixtures,
not tests, mutations or a hosted packet. Hold the next physical attempt until
its three findings are resolved:

- Unexpected ordinary recovery errors must not suppress later owned actions.
  Retain every error, attempt the remaining bounded actions, then propagate an
  unexpected error while preserving any original interruption. Add a TypeError
  history and an original-interruption history with later recovery errors.
- Validate ownership, permissions and xattr absence on the checkout and every
  skeleton-relative component. Mounted prefixes above the explicit checkout or
  home boundary remain trusted under the admitted fresh-VM/stable-checkout
  assumption and are opened without following links. Add an unsafe
  intermediate-component control with a reason-specific refusal.
- Apply the same copied-home mode and marker predicate before assigning UID and
  at independent packet verification. Test readable permitted and refused modes
  on newly owned files without widening any real home permissions or adding a
  privileged reader.

The selected package version and observed binary digest are an image audit, not
independent proof of package-to-binary provenance; keep that limit in the
receipt and physical interpretation. The prior source receipt remains evidence
for its exact retrievable checkpoint, not these later repairs. Re-run affected
controls and complete source gates, retaining fresh exact hashes before the
changed-source hosted milestone. The refinement permits twenty new modules and
up to 5,600 net Python lines, with every code file below 400 lines; its
additional lines implement these three reviewed safety conditions, not product
scope. Owner cleanup approval remains separately pending.

### M1a.5 recovery refactor after source checkpoint

Checkpoint `6a3f22c5` completes the three source-review corrections. The full
CPython 3.14 suite passes 4,356 tests, 810 skips and thirteen snapshots; four
actual mutations fail against omitted protections and restore every original
file. The first staged CodeScene report was inspected after the commit and
identified recovery complexity, so this checkpoint does not satisfy that gate
or permit a hosted milestone. A separate atomic refactor isolates pure failure
priority from the fixed owned action loop. It is local to fixture recovery,
adds no port or policy, and preserves the original interruption ahead of later
adapter failures. The broad ordinary-exception capture is permanent and scoped
to attempting all owned recovery actions; unexpected errors are re-raised.

The actual old and new functions agree on 1,029 bounded histories of three
failure slots, seven error choices and three original-interruption states. That
comparison does not prove every Python exception or OS schedule. An initial
extraction still raised a CodeScene nested-logic finding; the final priority
selection uses explicit first-match queries and retains the named regression
cases. Re-run all local gates and staged analysis before committing this
refactor. Hosted qualification remains pending and is not inferred from source
tests. Then complete the separately planned owned-marker helper extraction into
existing fault_support before the final source challenge.

### Owned-marker helper extraction

After functional checkpoint `6a3f22c5` and the separately verified recovery
refactor `1a5f6209`, move the unchanged marker-substitution cases from the
holding-reader test into existing `fault_support`. Both suites call the shared
helper directly. Its ownership rule is limited to newly created fault fixtures,
and its role is documented in the developers' guide. No new module, port or
product abstraction is added. The existing reader and capability regressions,
followed by all ordered local gates, validate this atomic refactor before the
final source challenge and hosted milestone.

### Source review disposition and next hosted milestone

Source checkpoint `3f574e4a` passes all ordered local gates and staged
analysis, with 4,356 tests, 810 explicit skips and thirteen snapshots. Its
shared marker fault body is AST-identical to the predecessor. Source response
[8182430586](https://github.com/leynos/rust-cleanup/pull/142#issuecomment-8182430586)
finds no remaining blocker within the three required corrections, without
executing tests, mutations or a hosted observation. The durable refinement
receipt preserves these evidence boundaries and optional coverage suggestions.

Complete the documentation gates and full local milestone gates for the
candidate, then push the M1a.5 implementation milestone without a CI skip
marker. This starts one fresh hosted capability observation under the existing
capability-only selection. Preserve that exact remote head while the job is
active. Do not infer successful creation, ownership or retirement from the
source review. Download and independently verify its actual packet against the
job checkout, source/runtime revisions, job identity and original observations.
If it fails, retain the failed packet and make a bounded repair, continuing
independent eligible work. No production host operation is authorized.

## M1a.6: identify copied-home attributes while retaining refusal

The fourth physical attempt, run `52502593449` at `70613959`, no longer hits
the creation deadline. Its one command returns zero, then the copied home's
directory-attribute check refuses before UID authority is assigned. The source
binding records absent source attributes. No manager/service command runs and
both native steps skip. Independently downloaded artefact `18137620543` has
nine closed members, checked hashes and a false publication record. The actual
attribute names and their meaning are unknown; do not infer a benign class.

This bounded diagnostic milestone changes no acceptance decision. Reuse the
existing no-attribute checks through a small private helper, because both the
directory and marker checks need the same bounded reporting. Report at most
four sorted names, each truncated to 64 characters, from the already opened
descriptor. Never read attribute values or traverse another directory. Keep
ValueError and the existing refusal prefixes; keep every positive wire field
and protocol version unchanged. No permissions, ACLs, source attributes or home
contents are modified. No privileged reader or account-adoption fallback is
introduced. The fixture remains failed, not qualified.

Before implementation, record an independent challenge to this diagnostic
scope. Add actual owned-xattr controls for the bounded failure message and
intermediate-directory refusal where the native fixture supports user xattrs;
record unsupported cases explicitly. Unknown names still refuse, and positive
empty-attribute cases still pass. Use execution traps and the existing denied
port so local controls cannot create accounts or start services. Do not change
accepted source or copied-home safety conditions to make the hosted image pass.

Run the ordered local gates, exact source review and meaningful negative
controls, then one fresh hosted diagnostic observation. Keep its remote head
fixed until completion and independently download/verify the failed or positive
packet. If image attributes require an acceptance-policy change, document
actual evidence and alternatives before making that change. Continue eligible
independent work. Preserve the twenty-module and 5,600-net-Python-line limits,
each file below 400 lines, finite evidence leases and rollback through forward
commits. M1a, M1b/M2 and later physical acceptance remain open.

### M1a.6 diagnostic evidence and privacy resolution

Source challenge
[8182943743](https://github.com/leynos/rust-cleanup/pull/142#issuecomment-8182943743)
requires explicit evidence, privacy, failure and end-to-end boundaries. The
chosen evidence channel is the public Actions job log, retrieved independently
with exact run/job metadata. The failed packet continues to retain only the
exception type and cannot become acceptable to the positive verifier. No new
positive or failed-result wire field is introduced.

Raw attribute names are untrusted and may be private. Replace the original
raw-name proposal with a closed public vocabulary: the exact standard labels
`system.posix_acl_access`, `system.posix_acl_default`, `security.selinux`,
`security.capability`, `security.SMACK64`, `system.nfs4_acl`, and
`system.richacl`. Report at most four sorted complete recognized labels, a
count of omitted recognized labels and a count of redacted other names. Never
print unknown names, prefixes or values. Long, undecodable and disruptive names
remain redacted counts. No reported label is truncated. The diagnostic is ASCII
JSON bounded to 512 encoded bytes, with a fixed unavailable fallback. These are
diagnostic labels, never accepted attributes.

Use the result of the existing single listxattr call for both refusal and
formatting. Listing failure remains an error. Ordinary formatting failure or an
oversized diagnostic retains ValueError and the original refusal prefix.
Interruption still propagates and grants no ownership. Test native owned
attributes on directory, marker and intermediate source components, listing and
formatting faults, empty and non-empty cases, many recognized labels and
long/unusual unknown names. Check encoded bounds, redaction, ordering, omitted
counts, one lookup, descriptor closure and unchanged positive observations.
Exercise actual Cyclopts error output through a trapped fixture composition;
its limits must be explicit. The next fresh hosted CLI/publication path remains
the mandatory physical witness, not replaced by the local trap. Failed packets
must still fail verification.

The extra failure, redaction and CLI controls justify increasing this slice's
net-Python ceiling from 5,600 to 5,700 lines. This is a bounded qualification
refinement under standing plan-revision authorization, not new product scope.
The twenty-module and 400-line-per-file limits stay in force. Reuse the
existing failed-start/recovery test module for these controls. All previous
safety decisions and the independent physical-acceptance boundary remain.

### Owner direction: container-isolated account fixtures

The owner now requires Podman containers for account-creation tests and names
`leynos/khufu`, `leynos/guildmaster-rpm`, `leynos/buildlimits`, and
`leynos/df12-ansible` as patterns. This supersedes the bare-host execution part
of the earlier fixture plan. Do not start another real account fixture on the
development host or directly on a hosted runner. Keep new commits as
checkpoints until the qualification workflow runs the fixture inside a verified
disposable Podman container. Default-denied execution and explicit fake ports
continue to protect unit tests.

Reconcile the current source and open PRs of all four references before
choosing an adapter. Initial runtime inspection confirms rootless Podman 5.8.9
with cgroup v2, the systemd manager and crun; it does not establish a booted
private systemd fixture. Reuse the reference contracts for immutable image
identity, private cgroup/PID boundaries, delegated-controller preflight, unique
ownership, bounded admission and exact teardown. Do not use rootful or
privileged fallback, host PID/cgroup binds or a host systemd socket to make a
fixture pass.

Container observations are a separate evidence boundary. Preserve explicit
limits for host filesystem and installed-service acceptance, and revise the
hosted provenance contract before treating container evidence as M1a success.
M1b/M2, publication and production rollout remain separate. Complete the
independent PR #119 source/native review work while this migration proceeds.

The owner separately authorized retirement of the accidental local account.
Exact host/account/group/home identities matched, all 3,131 inspected thread
statuses excluded that UID/GID, and its manager was inactive. The account,
private group and six-file owned home were removed and absence verified. An
empty mail spool outside the approved home remains preserved; no complete
removal of all incidental account-created files is claimed. Exact private
receipts remain in the leased account-retirement recovery task. No new account
test was run on the host.

### M1a.6 source checkpoint and scope reconciliation, 29 December

The fixed-label diagnostic is implemented without changing acceptance. Only
seven recognized labels may appear, at most four per refusal, with
omission/redaction counts and a 512-byte ASCII bound. Attribute values and
unrecognized names never become public output. Listing failure propagates;
ordinary formatting failure retains refusal. The same single listing decides
both refusal and diagnostics. Native owned-directory/marker and intermediate
attribute controls refuse before fake account authority; actual CLI composition
and failed packet publication remain failed. No new account fixture executed.

All local gates passed on Python 3.14.10: 4,370 tests, 810 optional skips and
13 snapshots; formatting, types, lint, audit, Markdown/spelling and Nixie pass.
Staged CodeScene reports no introduced findings. Four actual before/red/after
controls produce five, one, two and four failures respectively for fail-open,
untrusted-label publication, missing output bounds and repeated listing. The
original source bytes are restored exactly. The leased source receipt is
m1a6-source-freeze.json in the managed-native evidence task. Earlier lint
failures are retained as failures; no physical qualification is inferred.

The final scope check stopped checkpoint publication: formatter expansion and
the actual CLI/failed-publication controls bring the Python delta to 5,717 net
lines across 27 files, exceeding the estimated 5,700 by 17. Options are to drop
acceptance controls, split these tightly related diagnostics from their tests,
or revise the source-only ceiling to 5,750 under standing owner authorization.
Retain the controls and revise the ceiling; no additional implementation is
added by this revision. The twenty-new-module and per-file limits remain.
Repeated refinements are evidence to stop growing this parent: the Podman
boundary already has its own successor plan and branch. No further feature or
container implementation belongs in this PR. Request explicit assessment of
this accounting alongside source correctness before any ready transition.

Continue with the separately committed Podman pilot plan at 8303cb6b before
another real account test. M1a remains physically incomplete, and this source
checkpoint must retain the CI-skip marker because the old hosted account
workflow has not yet been migrated. The next source assessment must inspect the
published implementation; the prior assessment covered only the plan.

Revision 2026-12-29: record diagnostic implementation, full source gates and
four non-vacuous controls, reconcile the measured 17-line estimate overrun, and
retain the owner-directed Podman prerequisite and physical boundaries.

Source assessment 8184670950 inspected 2e6e1680 and found no blocker in the
diagnostic, without executing tests, mutations or packet downloads. Keep this
parent draft until the old host route is disabled. The 5,750-line ceiling is
explicitly measured from 9d2a2f22a49843510e6f6f2648e34a700f555ce5, after M1a.0
bookkeeping: 5,717 net Python lines across 27 files. From joined checkpoint
b4b877fe the complete delta is 5,756 across 29 files, including 39 bookkeeping
lines; that larger delta is not below the 5,750 source-slice ceiling. No
further source implementation is added by this clarification. The reviewer
recommends independently pinning the seven diagnostic labels rather than
deriving a future regression oracle from the implementation.

Revision 2026-12-29: make the line-count comparison base and excluded earlier
bookkeeping explicit, and retain the source assessment's physical limitations.

### Required deactivation at the active parent head

Source assessment 8185128233 verifies the refusal on successor 3bd70e96 but
identifies a still-active route on this parent f8939a6b: its capability label
and manual branch dispatch can select the old driver. The successor cannot
disable another revision. Before any real Podman pilot, adopt the already
implemented and tested refusal from successor commit 36f662bb at this earliest
applicable parent. Do not rewrite historical commits or claim they are disabled.

This is a bounded deactivation required by the owner's explicit Podman
instruction, not further capability functionality. Adopt only the workflow
refusal, real task-admission refusal and focused controls. Reuse the existing
recovery test file, keeping the twenty-new-module limit. The source-slice
ceiling from 9d2a2f22 is revised to 5,800 net lines solely for this
deactivation; record the measured result and the separate joined-checkpoint
total. No other implementation may consume that allowance. Parent source
diagnostics remain unchanged, and no historical failed packet becomes accepted.

Commit this plan checkpoint, reproduce the route controls failing before
adoption and passing afterwards, run all local baseline gates and negative
controls, then publish a checkpoint and independently inspect the active head.
Keep this parent draft. Forward-integrate the fix into the successor and remove
its now-duplicated controls there before further pilot work. Actual hosted
negative run 52518041034 proves refusal only at 3bd70e96, not at this parent.

Revision 2026-12-29: adopt the review's active-parent route finding and scope a
minimal deactivation backport under the owner's Podman direction. Historical
revision access remains distinct from current branch selection.

### Active-parent deactivation outcome

The tested workflow and real task-admission refusal from 36f662bb are adopted
at this active parent. No environment flag restores that entry point. Focused
controls are colocated in the existing recovery test module rather than adding
a twenty-first module. Five controls first failed against this parent's old
route. After adoption, full Python 3.14.10 gates pass: 4,374 tests, 810
optional skips, 13 snapshots, formatting, types, lint, audit, Markdown/spelling
and Nixie. Staged CodeScene reports no introduced finding. The reported
full-test gate wall time includes serialized admission; pytest itself takes
141.81 s.

Two actual before/red/after controls restore the driver and workflow defects;
each fails the intended test and then passes after exact restoration. No real
account, service or container was created. The source receipt is
m1a-host-retirement-source-freeze.json in the leased managed-native task;
controls are retained in retired-route-parent under the recovery lease.

The source-slice delta from 9d2a2f22 is 5,755 net Python lines across 27 files,
within the deactivation-only 5,800 ceiling. From b4b877fe the complete joined
delta is 5,794 across 29 files, including the earlier 39 bookkeeping lines. The
twenty-new-module and per-file bounds remain. This is an explicit safety
deactivation under owner direction, not another physical-qualification claim.

Publish this checkpoint, independently inspect the current guarded head,
forward-integrate it into the Podman successor and remove duplicate successor
controls. Historical refs remain distinct; no old packet becomes qualified.
Keep this parent draft and M1a physical acceptance open.

Revision 2026-12-29: record the adopted active-parent refusal, exact scope,
full local gates and two non-vacuous controls. No container work executes until
both active heads carry the guarded source.

## Join the guarded parent to current roots and installed recovery

Under the owner's continuation authority, start from PR142 at
`b1b0f7e8a72b52982159a0450d92219443812330`. Revision M1a.6 and the
active-parent deactivation supersede historical hosting instructions. Preserve
the mandatory refusal for both workflow and task entry. No local or hosted
account, service, engine, compiler or managed workload is authorized by this
integration. The ordinary installed test job remains separate.

- [x] EP-J1. Challenge the rehearsal. Joining PR144 first conflicts in
  leftovers between strict path resolution and the shared lease decision. Join
  prerequisite PR137 at `23fc046352721a39e98ea5eeb6ae0cff50ee29cf` first. Its
  runtime already composes those changes. Require identical runtime trees.
  Resolve only the index, generated inventory and independent duplication
  entries. Retain the precise import families and verify actual discovery. Then
  merge the current PR144 receipt head containing
  `77d860b8f9886634f545ceefd99af859f4bdfe07`. Preserve both histories, both
  workflows and the independent evidence boundaries. Reconsider any further
  conflict before proceeding.
- [x] EP-J2. Compare package sources with PR137, installed tests and workflow
  with PR144 and the retired route with the starting head. Require unchanged
  refusal even with the historical switches. In leased Git exports exercise the
  existing negative controls by changing inert test inputs or asserted
  expectations only. Never re-enable a host route. Restore exact bytes. Rerun
  path replacement and uncertain lease controls. A missing check blocks the
  corresponding claim.
- [x] EP-J3. Run formatting, CodeScene on staged and predecessor differences,
  make check-fmt, typecheck, lint, test with two workers and the shared lock,
  audit, markdownlint and nixie. Record the joined revision, hosted results and
  review. Keep M1a open. A green ordinary wheel or a successful refusal cannot
  establish physical acceptance. Respect host capacity and preserve the prior
  receipts on failure.

These milestones add no new runtime abstraction. The existing path and lease
checks are both necessary. The same leftover path may change between discovery
and use, and an unchanged path does not imply custody. The runtime tree
comparison rules out a merge resolution that silently discards either check.

### Review 8213738276 and corrected join rules

The two inputs are PR137 at the full revision above and PR144 at
`6381decda2742dc64485461e97c78e93dd499979`. Check the remote heads immediately
before joining. Record all parents and ancestry. The rehearsal resolved three
content conflicts and discovery passed with 125 generated functions. It was
unwound before the reviewed join. After both integrations require runtime tree
`07094e501be1c5ca837c765c8a7590ccde274c22`. The installed receipt for 77d860b8
covers the different runtime tree `1366df2d914ccc867d1533427921a9fac0f8e7ab`
only.

The comparison with PR144 is semantic for the shared workflow and four existing
helper changes. Preserve the guarded workflow at b1b0f7e8, including manual and
label selection, visible refusal and unmanaged job routing. Retain the observer
requirement in installed_capture, packet boundaries in installed_lane_evidence,
separate capability dispatch in installed_qualification and the test helper in
installed_stubs. Check all other installed harness sources against PR144. The
owner's assignment authorizes the ordinary isolated hosted Cargo workflow on
milestone pushes. It does not authorize the retired host route or any
equivalent on this host. No local compiler or manager will run for this join.

Require direct execute and publish refusal before survey or construction, both
CLI phases, default-denied commands and fresh-process coverage. Injected ports
in test code are trusted. Check an unchanged guarded workflow against both
selection routes. For leftovers require correct reasons and no deletion on
changed or redirected paths, busy, fenced and unknown status or acquired status
without a holder. Exercise the original busy lock replacement controls and
actual positive cleanup in a private fixture. Add missing test cases without
changing the runtime. Keep the original deactivation scope limit and allow up
to 100 new test lines for this integration.

### Joined control results

Both remote inputs matched the pins before each merge. The first join
`522a148ac8dbc0a8235e577218c15b49bf8d3a75` has parents
`7608a173a8e455db3444d0a6abd8e6d11028e649` and the named PR137 commit.
Formatting and seven checks passed with 4629 passes, 815 skips and thirteen
snapshots. Two staged findings matched the exact group attempt and mixed
history files from PR137. Against that parent CodeScene checked 64 files and
reported no findings.

The next join takes the first join and the named PR144 receipt as parents. The
runtime matches PR137 again. After preserving existing entries the only index
addition is the installed receipt link. Discovery confirms 125 generated
functions. The workflow and installed helpers match the guarded parent. Neither
join enables host execution. The six new leftover refusal cases check both
status and absence of deletion calls. The real acquisition tests change the
inode or redirect the parent to the original inode under the lease.

The 46 focused tests include direct and CLI refusals, default denial, a fresh
interpreter, the workflow selection contract and the leftover suites. The six
live lock cases and property discovery passed in a separate export. Changing
the manual selector or the label in an inert workflow copy failed the
corresponding assertion between passing original and restored controls. The
workflow bytes matched after restoration. No changed workflow was run. Keep the
hosted workload, source comparison and actual managed qualification as separate
outcomes.

### Reviewed source join and hosted failures

Review 8214532054 identified stale opening identities. The joined head abe1a346
passed all seven local checks with 4658 tests, 786 skips and thirteen
snapshots. Hosted Act, sweep and mount jobs passed. Run 52708597410 selected
the legacy capability-only label, refused the host route with status 3 and
produced no packet. Preserve that refusal. Retire the job selector on this PR
to exercise ordinary installed recovery on the next implementation milestone.
This cannot qualify a service.

CI 52708597382 failed three command assertions under the coverage interpreter.
The active repair is #149. Carry this revision into that successor for
qualification against the exact parent, preserving the interpreter guard, host
refusal and isolated command execution. Require successful hosted coverage and
separate installed evidence before crediting either result.

## EP-J4. Requalify the parent with the corrected command fixture

Review request 8218503839 records the dependency problem. The failure at
abe1a346 belongs to this parent. Requiring the successor to merge first would
leave this branch unable to pass ordinary policy. PR149 proved the private
fixture on 7f5f9088. Adopt its existing fixture and semantic tests here. Keep
its snapshots, extended module documentation and coverage qualification record
in the successor. Preserve both published histories. No additional
implementation, adapter, account, manager, service or engine invocation.

- [x] Join PR144 at a0a26c1537b8e2773f51f790f94a21f56c9c6fe5. Its installed
  run 52734492791 belongs to that revision only. Compare the four-pin subject
  with that parent and the runtime with a3208dee. The runtime trees of PR142
  and PR144 differ because of the other parent, PR137. Verify each separately.
- [x] Adopt the private copy and command traps byte for byte. Keep direct
  diagnostic and refusal assertions, the active-prefix observation and the
  mismatched-prefix control. Compare bodies with PR149 except for snapshot
  plumbing. Count these tests against the existing PR149 coverage repair
  allocation once. Preserve the original deactivation ceiling. Rehearse the
  four command cases under the project and alternate interpreter. Reject a
  change to the interpreter guard or absence of a refusal.
- [x] Repeat the installed lane tests, CodeScene, seven ordered gates, hosted
  coverage and independent packet verification. Check the exact workflow,
  parents, stage, pins, native commands and teardown. Retain both earlier
  failures and refuse promotion if any check is incomplete. PR149 must
  subsequently merge this head and recheck coverage and snapshots. Its previous
  evidence cannot qualify this join.

The three installed subject and wheel support files match a0a26c15 and the
runtime matches a3208dee. All four command cases passed under both project and
alternate environments after preparing the latter with the repository
dependency gate. The first alternate run lacked the installed package and
failed all four imports. The focused suite passed 167 tests and two snapshots.
Changing the active prefix expectation failed one of four cases and changing
the retired diagnostic failed two. Restoring each literal returned all four to
green. Command traps remained active throughout.

### EP-J4 verified subjects

At f0c99d95ed2409cf867c7559ce579b0aa71fc1ff over a0a26c15, CodeScene reported
no issue. The seven gates passed with 4,675 tests, 786 skips and 13 snapshots.
CI 52738419189, Act 52738419219, both witnesses 52738419195 and 52738419220 and
installed recovery 52738419345 passed. Independent packet verification covered
808 committed inputs, 17 native cases, seven controls and 160 Cargo commands.
The installed job took 107 seconds on ext4 with coalesced access times. The
wheel SHA-256 was
`d93da6dd4de986d85402074529723dcae18b62b89caf54b608e18427be1b74ad`.

Review 8219261420 reported an outstanding PR149 conflict. The published
successor 153e4c017bf6d0889f1ec125f6abc07cbb78feb2 now contains f0c99d95. Its
seven gates passed with 16 snapshots, and its hosted CI, Act and installed run
52741832840 passed separately. The latter covered 810 inputs. Neither packet
exercises managed admission. Physical M1a, M1b and M2 remain open.

### Reconciliation after review 8220509473

EP-J1 through EP-J3 cover the historical source join only. The two joins
522a148a and abe1a346 and the repaired f0c99d95 are all ancestors of bc9ddfc7.
Tests, runtime and workflows match f0c99d95 there. At bc9ddfc7, CI 52747510817,
Act 52747510946, both witnesses 52747511309 and 52747510838 and installed
recovery 52747511010 passed. The packet comparison above continues to describe
f0c99d95 only. No managed service ran for these checks. Keep physical
acceptance open and repeat integration after the next predecessor change.
