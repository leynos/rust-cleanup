# Qualify installed Cargo through managed admission (3.2.3, 4.2.2)

## Purpose and bounded scope

Add a test-only managed command route to the existing installed Cargo recovery
witness. Preserve the unmanaged route and every existing rebuild assertion.
This independent layer starts at #137 `9104affb`, whose runtime is
`c3e80c3deea72f5a286e995a85b523b28b5657ba`. It requires the combined remover,
packaged identity and certified Cargo fixtures. It does not require the later
resource-cost observers. The lease producer refresh in #125 must be adopted and
requalified separately; this receipt cannot transfer qualification to it.

Roadmap 3.2.3 requires installed build/check/test and no-change rebuild after
permitted removal. Roadmap 4.2.2 additionally requires directed concurrency,
queues, cancellation and scale. This PR supplies the managed native command
boundary and serial rebuild witness, not the whole concurrency task. It does
not enable defaults, change guards or deploy a managed service.

## Progress

- [x] Inspect the current unmanaged port and pinned consumer harness/SDK.
- [x] Commit planning checkpoint `109ef3b4` after documentation gates.
- [ ] Challenge admission, teardown, command confinement and non-vacuity.
- [ ] M1. Implement and qualify the host-free managed command boundary.
- [ ] M2. Qualify the installed wheel using actual managed native Cargo.
- [ ] Reconcile exact-head checks, assessments and formal review.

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

M2 runs only on the separately owned Rohga qualification checkout, after a
fresh disk/memory and healthy admission survey. Preserve the existing minimum
free-space boundary and one native lane. No local native Cargo is admitted on
the space-constrained lead host. Use the installed wheel/console script and
record exact source, runtime, wheel, consumer and tool digests. Exercise the
existing 17-case supported matrix, including real Cargo 1.99.1 and 1.100.1,
legacy/per-unit, custom/triple profiles, build/check/test, pruning and
no-change rebuild. Unsupported native cases remain explicitly unqualified.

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
completed milestones run CI after the local gates. Target immediate predecessor
PR #137 until it merges, then restack bottom-up. Do not rewrite original
history.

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
