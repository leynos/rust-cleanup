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
