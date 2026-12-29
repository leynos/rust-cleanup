# Qualify the installed combined wheel on isolated runners (3.2.3)

## Purpose and current dependency

Repeat the existing seventeen installed Cargo recovery cases against the
current combined producer without running native compilers on the shared
managed host. This is the installed acceptance repeat required by #136 M4r and
roadmap 3.2.3, not a new cleaner or a replacement for managed concurrency
4.2.2. The branch starts at #136 `e25fbf8c`, runtime `c46dbe31`. Its immediate
PR target remains #136 until that predecessor merges. Preserve the existing
installed cases, corruption controls, whole-target compatibility and all
production semantics.

The four current companion and eleven legacy compatibility cases have separate
receipts at source `b5f3283e`, the same runtime. They do not qualify installed
Cargo. Source-only hosted Cargo witnesses also do not cross that boundary. The
shared-host native route remains blocked in #142: review8159314553 identifies a
lost-admission-reply recovery gap. Do not resolve that gap by restarting the
singleton, changing its settings or running unmanaged compilers on Rohga. A
fresh hosted runner supplies an independently owned, unmanaged serial proving
ground; it supplies no Buildlimits or lease-owner-loss claim.

## Progress and authority

- [x] Reconcile the installed port, wheel verifier and existing host witnesses.
- [x] Commit and publish the planning checkpoints after documentation gates.
- [x] Challenge identity, confinement, failure retention and non-vacuity.
- [x] M1. Implement the bounded runner and qualify its host-free controls.
- [x] M1s. Bound intermediate captures and streamed JUnit at source44737ae.
- [x] M2 original. Run the installed seventeen-case lane at its recorded head.
- [x] M2 revised. Independently verify the23-member repeat at source44737ae.
- [x] M1t. Make stages and clocks explicit at379c062, gated treec05021e0.
- [x] M2 M1t repeat. Independently verify379c062 run52402176415 and its23-member
  packet; the full pins and limits are recorded below.
- [x] M1u. Extract neutral installed foundations; gates pass at tree
  `46f0bbeccbde79c59384f9f221b8d713ce7f5787`:4,059 tests,810 skips and twelve
  snapshots. Publish `ea886861437ca43a6c0990bbb855999431fb2bb4` and verify its
  native run52411240939.
- [x] M1u coverage-interpreter repair. Gates pass at tree
  `91e3f51fa650d63823f431d2a25d9b5d94b5f50b`; publish functional candidate
  `2f60caebde380f326e75aa85849530043a042e2d`.
- [x] M2 repaired repeat. Verify CI52413650869, Act52413650839 and native
  run52413650852, job162131616562, with703 exact committed inputs and the
  complete23-member downloaded packet.
- [x] Retain that exact functional candidate in the durable neutral-boundary
  receipt at metadata commit `e41c437f5d4b6175a84e6399e5fc54b80aece420`.
- [ ] Reconcile receipts, current assessments, formal review and stack handoff.

The owner authorizes implementation and normal-policy PR delivery without
further approval. No publication, deployment, host service change, new eviction
policy or live agent-tree mutation is in scope. Agent launches remain suspended
to avoid the user's unsupported Daybreak warning. Use direct inspection and
review conversations, recording their actual limits instead of claiming an
agent team ran. The missing CodeGraph skill and earlier local MCP exploration
remain recorded in the marathon ledger; reuse the established source map.

## Accepted contracts and reuse policy

ADR001 A1–A3, ADR002, the fixed whole-first plan and conservative unknown
preservation remain authoritative. Reuse `tests/installed_wheel.py` for clean
source, archive, installed file and console-script identity; reuse
`tests/installed_support.py` for owned stages/cases, disk floor, mount
identity, private configuration and state. Reuse
`tests/test_installed_recovery.py`, its BDD feature and the existing Cargo
port/evidence/cleanup helpers unchanged unless a demonstrated correctness
defect needs its own atomic repair.

The existing Cargo port already rejects a managed host, inherited overrides and
Cargo configuration. It permits fixed offline commands, one Cargo job, explicit
in-case target/build directories, exact provisioned toolchains and
ordinary/no-change rebuilds. Preserve those refusals. Do not silently sanitize
a managed host into the unmanaged lane. The runner must refuse unsupported host
placement before preparing a native command.

There is no existing committed installer/controller for this complete lane. The
new runner composes these established verification ports only. It does not
become an application module, add a production dependency, change packaging or
introduce another command-execution abstraction. Use Cyclopts, pathlib, the
existing Cuprum catalogue/checked-run conventions and Python 3.14. The
scripting guide's older3.13 statement yields to the repository baseline. Keep
every module below 400lines. Tests live in top-level tests. Add no Verus or
proof-only duplicate of production predicates.

## Proof sketch and acceptance

The qualified subject is one clean Git head, its exact runtime tree, one built
wheel digest and that wheel's installed module and console scripts. The runner
must bind them before any accepted case and verify them again afterwards. The
workflow checks out the PR's actual head, rather than silently calling the
synthetic merge commit the candidate. CI configuration and source revisions
remain explicit evidence boundaries. An artefact upload or process exit alone
does not prove that any installed case executed.

A successful native receipt requires the expected seventeen distinct BDD cases,
no failures/errors/skips and the existing actual output/removal/rebuild
assertions. Preserve the corruption controls and semantic diagnostics.
Provision all five pinned toolchains used by that existing matrix, including
real 1.99.1 and1.100.1, before disabling automatic installation for execution.
Run one pytest process without xdist and one native command at a time. Keep
source-only and installed results distinct. A skip or unexecuted lane is
blocked, not green.

Admission is one explicitly labelled unmanaged serial lane on a fresh isolated
hosted runner. Before native work, confirm the existing unmanaged-host survey,
minimum12 GiB available and less-than 99-percent usage boundary, stage
ownership, mode and mount. Never delete preinstalled software or other output
to make the floor pass. If the runner lacks space or a required filesystem
property, retain that failure and report the unsupported lane. No host token or
capacity survey is used as evidence of admission.

The created wheel/venv, native targets and build directories stay in the owning
checkout's `build/` tree. Noncommitted logs, receipts, JUnit and working
evidence belong to its scratch sidecar with an explicit finite expiry manifest;
when `git scratch` is unavailable, use the documented manifest fallback. Keep a
bounded artefact containing exact source/runtime/wheel pins, test results,
commands, versions, mount/resources, negative controls and retirement evidence.
Exclude credentials and unrelated environment dumps. Publish no release or
package. Artefact retention is an evidence boundary, not installation.

A failed or interrupted case remains retained; no successful retirement claim
is emitted. The existing `Candidate.case` retains exceptions raised inside its
context. Inspect final BDD assertions and ensure the lane's verdict does not
claim retention for a failure after a successful case teardown. On hosted job
failure, preserve bounded diagnostic evidence and state which trees had already
retired. Do not invent complete failed-tree retention where the framework does
not provide it. Native scope recovery on the shared host is outside this lane.

## Milestones and commands

### M1. A reproducible installed qualification runner

Add a small Cyclopts runner and one opt-in hosted workflow. Reuse pinned
actions from the existing Cargo workflow and read-only contents/pull-request
permissions, plus actions:read (live PR checks and the authenticated job-start
lookup respectively), checkout credentials disabled. Pull-request path filters
cover the runner, workflow, installed harness and relevant runtime; workflow
dispatch permits an explicit candidate repeat. Avoid a second native matrix:
one job owns all seventeen cases serially. Ordinary source gates must not start
native Cargo locally.

Build one wheel from the clean candidate; install locked runtime dependencies
and that wheel into its own stage. Verify the installed subject through the
existing ports before setting acceptance pins. Run fixed pytest targets with
private temporary roots and a bounded log/JUnit result. Parse actual terminal
results, not just a string containing “passed”. Reverify the subject before
successful retirement. Keep failed evidence and stage paths bounded to the
owned worktree. Reuse existing cleanup protections; no general recursive sweep.

Host-free tests cover a valid result and malformed/missing JUnit; a skipped,
duplicated or omitted case; wrong source/runtime/wheel/import; foreign, linked
or replaced stage; low disk; failed commands; bounds and failure retention. Use
CmdMox for external command boundaries. Keep semantic independent oracles; add
generated finite case-result histories if they test a useful invariant. Plant a
skipped-case or dropped-result defect and a wrong-pin defect, require the named
regressions to fail, and restore exact source. A mocked installer or Cargo is
not the native witness in M2.

Run focused pytest, then the actual ordered gates: `make check-fmt`,
`make typecheck`, `make lint`, `make test` with two workers, `make audit`,
`make markdownlint` and `make nixie`, with formatting beforehand. Run staged
code-health analysis. Commit/push the milestone only after those gates pass.
Checkpoint commits end their body with the CI-skip marker; the milestone does
not. Do not edit a candidate while its source gates run.

### M2. Exact hosted installed acceptance

Observe the workflow for the exact published candidate. Require all seventeen
native cases to execute successfully with no skips, real positive removal and
ordinary/no-change rebuilds in both layouts. Keep the installed candidate and
framework pins explicit. Capture failed attempts as well as passes. Retrieve
the bounded artefact and verify its actual remote contents and hashes before
promoting a durable receipt in docs/design. Preserve toolchain flags, mount
mode, measured resource limits and teardown. Repeat affected gates after a real
repair; do not re-run unchanged CI without a named infrastructure failure.

Update developer instructions, repository layout, documentation contents and
the acceptance handoff for #136 with the actual guarantees. Do not mark the
entire concurrency programme, default operation, issue80 or managed host
rollout complete from this lane alone. M4r's current installed-Cargo repeat may
cite this exact candidate/runtime receipt only after every required assertion
and artefact boundary is verified.

## Recovery and review obligations

All work is in an isolated worktree. Preserve failed stages and evidence for
review; expiry is not deletion permission. Stop only the runner's own child on
its explicit deadline. Never kill unrelated Cargo or queue work. A hosted
runner interruption is failed qualification; it is not evidence of successful
teardown. Do not broaden path checks or lower resource floors to obtain green.

Reviewers must challenge source-versus-installed identity, omitted or skipped
cases, clean/failure masking, artefact completeness, temp-root inheritance,
command allowlisting, disk bounds, teardown claims and the false implication
that an unmanaged hosted build qualifies Buildlimits. Resolve substantive
findings before execution. Maintain exact head/base, plan revision, gates,
review outcomes, limitations and next eligible task in the leased marathon
ledger. This PR remains dependent on #136 until ordinary stack integration.

## Revision 2: precise execution and evidence contract

Design response `8159595743` accepts the separate evidence boundary and
requires eleven concrete repairs before implementation. Apply the following
contract. This is the reviewed implementation plan, not a claim that a lane
executed.

### Candidate, workflow and build inputs

The pull-request workflow explicitly selects its current head SHA; dispatch
requires an explicit full commit. Record event, workflow ref and revision,
repository/PR/base/head, checked-out commit and runtime, run ID and attempt.
The trusted workflow is the repository workflow evaluated by GitHub for that
run; its revision may differ from the selected candidate and remains separate.
Check the live PR head before and after qualification using the normal scoped
workflow credential. Do not pass that credential to build or test commands. A
moved head fails freshness. Dispatch has no implied current-PR claim.

A receipt qualifies only its exact tested commit. A later documentation commit
may preserve that receipt but cannot include itself retrospectively. Changes
after a tested head require the applicable new lane; path-filter silence is
unqualified, not green. Include all relevant runtime, build configuration,
lock, runner and installed-harness paths in the pull-request trigger.

Export committed inputs with Git into the owning stage, rejecting unexpected
archive members and links, and build from that export. This excludes ignored
and generated working-tree inputs. Bind the committed tree, pyproject, lock and
README hashes, exported inputs, built wheel, installed runtime/interpreter and
console-script pins. The existing verifier compares source and installed files;
add the committed/exported-input check rather than treating clean status as
proof of completeness. Reverify the subject after all cases.

### Admission and independently expected results

The independent expected set is exactly fifteen workspace cases: host, custom
and triple for each of 1.96.0,1.97.1,1.98.1,1.99.1,1.100.1; plus the two
check-only cases for 1.99.1 and1.100.1. Name their actual BDD terminal
identities. Require exactly one passed terminal record for each, a zero pytest
exit and matching complete JUnit totals. Reject any extra, missing, duplicate,
skipped, xfailed, failed, setup-error or teardown-error record. Collection is a
separate observation and cannot define that expected set.

Inspect prohibited inherited environment before any pytest fixture can remove
it, including each of the three Cargo directory overrides in
`isolation_support.py`. Reject inherited pytest options/plugins that could
change selection, skip the lane or move temporary output. Keep the existing
unmanaged port unchanged. Establish fresh hosted placement from workflow/run
identity plus actual host survey, not a PATH-only absence or caller flag.
Refuse a managed device/helper/configuration or insufficient space before
toolchain lookup, `rustc -vV` or any native command. Record the actual mount
and resources. Do not sanitize a managed host into this lane.

Provision the five exact toolchains in a separate workflow step, then disable
automatic installation and execute offline. Recheck the12 GiB/99-percent disk
boundary after provisioning and before every existing case. Record observed
Cargo/rustc/rustdoc versions, full commits, digests, host standard library and
rustup provenance. The existing port independently pins Cargo versions and
commit prefixes. Adjacent rustc/rustdoc versions, hosts and observed digests
are verified, but are not an independently maintained rustc-commit allowlist.
Keep that trust boundary explicit.

### Bounds, output and failure states

The hosted job has a 210-minute ceiling. Native pytest has a 180-minute
ceiling, covering seventeen existing 600-second cases and finalization margin.
Existing per-command115-second and per-case600-second limits remain. One native
command and one pytest worker run at a time. Keep setup/finalization/upload
outside the native deadline and reserve at least ten minutes for evidence
publication. The old receipt records at least 160 Cargo commands; do not
assume17 tests means 17 compiler invocations.

Use an owned private pytest base inside the stage and validate its original
identity before pytest may clear it. Include autouse XDG fixture output in that
owned base. Build inputs, wheels, venvs, native output and pytest temporary
files stay under the checkout's build stage. Put noncommitted evidence and
download working data in the expiring scratch task. Provisioned toolchains and
their normal installer cache retain their explicit isolated-runner tool
locations; do not delete or repurpose other installations.

Bound the combined streamed log at 16 MiB, JUnit at 4 MiB, each structured
receipt at 1 MiB and the complete allowlisted evidence bundle at 32 MiB.
Overflow or truncation is failed qualification. Reuse `checked_run.run_within`
in its existing echo mode with bounded Cuprum output sinks, so command output
is not also retained in an unbounded captured string. Add no second deadline or
command abstraction. The scratch manifest expires after 48 hours for review;
hosted artefact retention is 14 days. Preserve durable decisions and receipts
in the repository after verified readback.

Capture passing `recovery-receipt` lines explicitly. Require all 17successful
case teardown observations as well as terminal results; retain actual version,
profile, commands, positive removals, preserved output and rebuild
observations. The allowlisted manifest contains file sizes/hashes, execution
identity, subject/input/tool pins, terminal cases, resources, controls and
retirement states. No environment dump, credentials, arbitrary paths or
unrelated files are included. Verify the actual uploaded files and hashes
remotely before accepting M2. Missing/truncated evidence, failed upload or
missing remote readback leaves the lane blocked.

A failed case may already have retired before a later BDD assertion. Report
that state truthfully; do not claim blanket retention. Stop on the first failed
case or cleanup doubt. On timeout/cancellation retain the owned stage and any
remaining cases, record known child outcomes and unknown descendants, and emit
no successful retirement. The generic runner does not prove descendant death.
If hosted destruction prevents upload, remote evidence is unavailable. Do not
claim that local logs or an attempted upload survived it.

### Named controls and implementation sequence

Run the existing host-free semantic controls for omitted/extra deletion,
altered retained output, empty/wrong/non-fresh rebuild evidence and their
unmodified passing siblings. Preserve exact failure reasons. Add controller
controls for each prohibited inherited Cargo directory setting, managed or
low-space refusal before tool execution, subject substitution, result-set
identity, bounds and failure retention. Plant a skipped/dropped-result defect
and a wrong-pin defect and require the intended named regressions to fail.
Restore exact source before gates. A copy of actual M2 results with one
terminal case removed must also fail the independent receipt validator.

Commit this addressed planning checkpoint before implementation, then execute
M1 immediately. The framework is already reviewed for this bounded purpose; no
fresh owner approval is required. Keep ordinary hosted acceptance separate from
the managed route in #142; carry its exact runtime receipt into #136 after M2
succeeds. New substantive findings still require repair and revalidation.

Implementation note: XML parsing uses the already locked defusedxml 0.7.1, now
an explicit dev dependency. Cleaner runtime dependencies remain unchanged. The
downloaded verifier requires an independent Git input manifest as well as
source/runtime and Actions identity; a self-consistent uploaded manifest cannot
supply those expectations. Standard XML imports construct/serialize only.

### M1 implementation checkpoint

The runner, one serial hosted workflow and independent downloaded-packet
verifier are implemented. Ninety-nine focused host-free cases (including the
property inventory) pass, with two focused publication snapshots. Three planted
mutations remove the runtime check, accept a dropped result and bypass env -i;
each fails its intended regression, then exact source is restored. The restored
focused lane passes. The actual native lane remains unexecuted until the
implementation milestone is committed and pushed after all local gates.

Cuprum 0.1 overlays context environment on the parent. The controller therefore
reuses the existing installed harness's env -i programme and catalogue before
the existing deadline. A real Python child proves an unselected sentinel is
absent. CmdMox tests explicitly pass only their ephemeral IPC environment in
addition to PATH/LANG; this is test transport, not native admission.

Ruff, typing, base and DF12 Python lints, docstring coverage, strict dead-code,
duplication and workflow validators were exercised during implementation. Six
reasoned duplication entries preserve imports and repeated observation calls in
independent refusal histories; the synthetic pin rows are directly enumerated
to retain an independent oracle. Initial diagnostic and validator failures
remain retained evidence, not accepted gate results. The final eight ordered
gates follow this checkpoint without editing the candidate.

The first staged CodeScene pass stopped before the eight milestone gates: it
found validator complexity and an oversized synthetic packet fixture. Split
these within their existing qualification modules into case-anchor, retirement,
removal and command checks, pure workflow/subject binding, bounded copying and
result reading, archive-member validation and synthetic metadata construction.
The existing semantic corruption suite still passes; the repaired staged
CodeScene pass is clear. Rerun the three mutations against the final formatted
source and refresh their exact hashes before the full gates. No accepted
production abstraction or deletion predicate changed.

The first complete gate attempt reached3,942 passing tests and one failure: the
mutation-workflow path contract requires README.md in its copy allowlist
because the new build-input checks name it. Add that actual packaging input; do
not weaken the repository-path detector. The twelve snapshots passed. Audit and
documentation gates did not execute after that failure.

A separate budget repair records the actual job-start time from the Actions
API, with narrowly scoped actions:read permission. Immediately before native
pytest, elapsed setup must be at most nineteen minutes. The180-minute native
limit then leaves eleven minutes within the210-minute job, including the
existing cancellation allowance and at least ten minutes for finalization.
Missing, future, stale or exhausted time evidence refuses. Boundary tests
exercise each state; reported metadata remains subject to independent M2
readback. The existing generic deadline still proves no descendant retirement.

M1 final evidence: all eight required gates executed successfully. The source
suite passed3,955 tests with810 explicit optional/native skips and twelve
snapshots. One hundred and twelve focused cases pass, including the mutation
copy-path contract and twelve clock-boundary controls. All three final-source
mutants fail their named regressions; exact source is restored. CodeScene is
clear. Markdown blank lines and one artefact spelling were repaired after the
source gates; source digests remain identical, then formatting, Markdown,
spelling and Nixie passed. The controller receipt binds these boundaries. M2
remains open until the actual hosted seventeen-case run and independently
verified uploaded packet exist. Publish this milestone immediately, then
continue M2 without seeking another approval.

### M2 first native run and provenance repair

M1 published `042b1877378b18f38c1ecb596f998b5cb192cc31`. Native Actions run
52371608555 completed on workflow merge
`54e9c386d05eba29621daa3befff454bb8a3120a`, base
`e25fbf8c62f39ca615c3a954e5b9405b9e36eae7`. Its 123-second job passed all
seventeen native cases, seven semantic controls, three pre-case pin refusals
and the actual dropped-terminal refusal, executing 160 Cargo workload commands.
Source CI52371608419 and Act52371608485 also passed.

Download 18082426242 contains 410,249 ZIP bytes and 703,281 unpacked bytes in
21 closed members. The API ZIP digest and every manifest member were verified.
Independent Actions job/run/PR records, workflow Git parents and file bytes,
673 exported Git input hashes, job-start timestamp, seventeen terminal and
physical-teardown records, exact runtime `c46dbe31` and wheel
`df57d093ad8e0175` all matched. The owned stage was retired. Preserve that
exact initial boundary; it is not the later repaired candidate.

Readback also exposed a completeness gap: the existing port checked that the
host stdlib existed but retained no library hashes or Rustup identity. It
reported mount ID and coalesced class, not the raw filesystem entry. Do not
mark M2 complete from this initial run. Add qualification-only native
provenance beside the existing port, preserving its admission and execution
logic. Retain resolved toolchain root/host/std-library hashes, actual Rustup
path/version/hash, and one bounded raw mount entry with kernel flags,
filesystem and atime class. Require each case's provenance to agree with its
version and removal mount ID; refuse missing, changed or ambiguous records.
Reuse existing hashing and mount predicates; no production abstraction or
deletion right changes.

The initial provenance-focused lane passes 129 cases with two snapshots, and
type checking passes. Synthetic mount controls are explicitly not native
qualification. Add a fourth planted defect that removes the provenance
requirement, restore source, run all gates and publish the bounded repair. Then
repeat the actual hosted seventeen-case lane and independent download
verification before completing M2. Keep the original packet and its limited
first-run receipt as historical evidence.

The final provenance-focused lane passes 131 cases with two snapshots, and lint
passes without additional duplication exceptions. Independent real-file
controls check library-set bounds and reject links before hashing; injected
mount failures verify actual descriptor closure. Repeated complete case records
must retain identical Rustup input and identical per-version toolchain inputs.
Two individually valid changed-hash controls fail that correspondence check.
The Rustup version query explicitly disables automatic installation in its
private command environment. These are source-level controls; the repaired
native run remains mandatory.

### M1r. Complete native provenance before the M2 repeat

This bounded repair milestone completes the runner's required provenance
capture and validation before repeating M2. It changes only qualification
helpers and their controls. All eight ordered gates pass: 3,976 tests, 810
explicit skips and twelve snapshots; 131 focused cases and two snapshots pass.
Four planted defects fail their specific controls, including omission of
per-case provenance; exact source bytes are restored. CodeScene is clear. The
[repair receipt](../design/installed-native-provenance-controls-2026-12-28.json)
binds source hashes and the gated tree. The three original controller controls
still match their exact final source. Publish the completed repair milestone
and immediately run M2 again. The native package remains unqualified for the
new provenance obligation until actual hosted data is downloaded and checked.

### M2 repaired native repeat and independent readback

The repaired candidate `eecf0f1a74c34e9f1cf196f11c7833d70f1f4349` completed
native run 52375797062 (job 162003355905) in 111 seconds. All seventeen cases,
seven semantic controls, three pin refusals and the actual dropped-result
control passed. The port executed 160 Cargo workload commands and 51 installed
cleaner invocations, with 146 exact removed member paths and seventeen physical
case teardowns. The candidate and wheel were reverified and the owned stage
retired. No shared-host native compilation or real agent-tree fixture was used.

Artefact 18085150002 contains 411,942 ZIP bytes. Its API digest and every
closed packet member were verified independently, along with run/job/PR
metadata, workflow `514d8bfef10ef11acfd01dbfe1088d8b22ec7ac6`, exact workflow
file bytes and 676 candidate Git inputs. Every case retained actual stdlib
hashes, Rustup identity and ext4/relatime mount evidence, and repeated inputs
agreed. The installed wheel SHA-256 is
`63c243815b4af49979fd50c6c03b1d43f5c9206c71ccf7bcb799f7449aa463c1`. Source CI
52375797059 and Act 52375797061 pass at that code candidate.

The
[durable native receipt](../design/combined-current-producer-installed-2026-12-28.md)
and its structured companion retain exact candidate/consumer boundaries,
commands, observations, resources and remaining limits. The external readback
controller and raw packet stay in the expiring task evidence. Metadata-only
receipt publication is distinct from the exact qualified wheel build. Finish
current whole-plan/proof assessments, formal review and stack handoff; the
wider predecessor #136 baseline repeats and managed #142 acceptance remain
separate work.

M2 metadata-publication gates also completed: 3,976 tests, 810 explicit skips
and twelve snapshots, plus formatting, typing, lint, audit, Markdown/spelling
and Nixie. Documentation repairs retain exact opaque native IDs and imported
API field names with seventeen literal full-line spelling exceptions; the
checker rejected earlier quantified patterns, which were not retained. No
cleaner or qualification Python source changed after the qualified code head.
The metadata receipt names `eecf0f1a` and its wheel separately from this later
documentation commit. Current assessments and formal review remain pending.

### Revision 3: repair the current assessment gaps

Completeness response8164064199 confirms the actual397c packet and678Git
inputs, but identifies three in-scope harness defects. Keep its verified
successful run as exact historical evidence; do not transfer readiness to a
repaired candidate without a fresh lane and readback. Repair these before
requesting renewed whole-plan and proof assessments.

Require every case's three native programme records, semantic version/host/full
commit/digest fields and repeated per-version identities. Independently require
the exact build/check/test and clean sequence with fixed offline, single-job,
message format and profile/triple arguments. Synthetic passing fixtures must
encode that real protocol independently rather than repeating cargo build ten
times. Add omitted programme, substituted digest/version/host, reordered or
altered command and cross-case substitution regressions before the validator
change. Keep Cargo commit allowlists distinct from observed rustc/rustdoc
hashes.

Broaden the installed workflow path filter to all tests, runtime, scripts,
workflow/configuration and documentation inputs consumed by the frozen lane,
including README and the lock/layout matrix. Add an independent trigger
coverage regression using the actual workflow and a transitive local import
inventory or a deliberately broad tests/docs/scripts pattern. A broad bounded
repository filter is preferable to a fragile hand-maintained partial list. No
undocumented path-filter silence qualifies a candidate.

Bound each intermediate command's stdout and stderr before capture. Reuse the
existing run_within echo/sink path and BoundedLog; keep command deadlines and
env-i unchanged. Installed toolchain discovery must also use bounded captures
rather than the source witness's subprocess capture_output path. Reuse its
Toolchain value and actual installed-query semantics, not a second native
command admission policy. All installed probe/CLI calls need the same finite
capture boundary, including packaging identity probes. A bounded real Python
child must prove both-stream overflow refusal and successful bounded capture.

Enforce the JUnit file ceiling while pytest writes, not after. Investigate the
pinned pytest9.2 implementation and introduce a qualification-only bounded
writer for the exact owned report path if required; it must preserve normal
JUnit semantics, path identity and failure information. Do not impose a file
size rlimit on all Cargo descendants, because valid native outputs are not
JUnit. Bound capture input and report construction as well as on-disk output;
retain explicit residual third-party allocation limits. Exercise an actual
pytest child with oversized report output, verify the file never exceeds its
budget and no successful result publishes. A missing report or writer failure
remains failed qualification, with stage retained and descendant status unknown.

This revision is a bounded repair milestone M1s followed by a fresh M2 repeat.
Commit the planning checkpoint before source repair. Run red-before controls,
focused and mutation checks, all eight local gates and code health before the
milestone push, then verify the actual new hosted packet. No runtime cleanup,
managed admission, resource floor or deletion contract changes are authorized.

Design response8164276467 required strict streamed XML serialization, guarded
report construction and separate byte decoders per pipe. The repair now uses
pytest9.2.0's original node reporters and accounting, with a version-specific
finalizer streaming ElementTree.write. Native/control budgets remain4/1 MiB.
Owned partial files become final reports only after complete flush and original
parent checks; immutable completion markers bind exact bytes and one finish.
The downloaded verifier requires both markers, making the closed packet23
members rather than21. Historical21-member receipts remain historical; do not
silently upgrade them to this revised protocol.

The intermediate command capture reuses uncaptured Cuprum echo with finite
stdout/stderr sinks. Separate incremental UTF-8 decoders handle split bytes;
line observers are refused rather than allowing an unbounded pending line.
Rustup discovery now uses this bounded port after admission and before any
native command. Tests preserve actual PID, status, independent streams,
exact-limit success, malformed input, simultaneous overflow and the existing
timeout. Repository-controlled captures and report fields are bounded, while
arbitrary pytest/plugin allocation remains an explicit trusted limit.

Real-child report controls cover successful escaping, call/setup/teardown and
collection/internal failures, excessive properties/capture/failure text, writer
failure, strict byte limits and completion substitution. The initial large
internal-error control exceeded the separate command-capture budget; it was
reduced to a still-oversized report below that outer budget so the intended
JUnit guard is tested. No success is inferred from that excluded controller
failure. M1s full gates and the new native repeat remain pending.

The complete focused repair lane passes235 cases and two snapshots. Eight
planted defects fail their specific regressions, including exact command
sequence, intermediate capture, strict JUnit byte ceiling and split UTF-8; all
source is restored byte-for-byte. The
[bounds receipt](../design/installed-qualification-bounds-2026-12-28.json)
retains exact source/controller/log hashes. The ordinary inventory check is
actually tests/test_verify_contracts_shipped.py; an initial mistyped selector
ran no tests and supplies no acceptance. CodeScene required splitting command
sequence/argument/identity validation and the synthetic completion-record
fixture; the repaired source pass is clear. No product abstraction changed. The
workflow now covers every repository path, because the built subject binds the
complete committed export; three named hidden-root inputs failed before that
filter repair and pass afterwards. All eight milestone gates follow this
checkpoint, then the required actual native repeat and independent23-member
readback. No previous21-member receipt is relabelled as this protocol.

The first full repair gate sequence passed formatting and typing, then stopped
at duplication. No full test, audit or documentation pass followed that stop.
Three narrow considered entries retain repeated observation calls for distinct
real-child controls, the identical line-observer veto in streamed and captured
commands, and imports shared by the finalizer and controller. The capture
family crosses adjacent test boundaries, requiring two file members. An
incidental failure-callback match was removed by using an observable forbidden
string conversion and asserting it was never called. No thresholds or unrelated
entries change. Verify each entry against the actual reported family, then
repeat the complete ordered gates.

The repaired source gates reached4,037 passing tests,810 explicit skips and
twelve snapshots; audit passed. Markdown lint itself passed, but spelling
rejected two child-fixture strings split inside the word ValueError. Rewrap
those literal constants at complete source lines; an AST comparison confirms
identical Python semantics. Markdown/spelling and Nixie then pass. Refresh the
source receipt hashes and repeat the final exact-tree gate sequence before
publication. No additional spelling exception or runtime change is required.

M1s is complete at the source boundary. All eight ordered exact-tree gates
pass: 4,037 tests,810 explicit optional/native skips and twelve snapshots, plus
lint, audit, Markdown/spelling and Nixie. CodeScene is clear. The bounds
receipt now records that gated tree; the source/build/workflow inputs were
rechecked against it before the documentation-only result update. The eight
specific-red mutants and235 focused cases remain separate source evidence.
Publish this milestone without a checkpoint marker, then run and independently
download the fresh23-member native packet. M2 for this revised protocol remains
open until that actual readback succeeds; current assessments and formal review
follow.

### M2 after M1s: actual bounded native protocol

Source44737ae1718291066bf1fc881cf99cd80fac79d4 passed native52392966493,
job162061920534, in130 seconds. CI52392966485 and Act52392966488 pass. Actual
seventeen cases, seven semantic controls, three pin refusals and the copied
actual-terminal omission control passed. The port executed160 Cargo workload
commands and51 cleaner invocations, with146 removed member paths,17 physical
case teardowns and verified installation-stage retirement.

Independent readback verified API ZIP digest and23closed members,687committed
Git inputs, actual job-start metadata, live candidate/base, workflow
595968c432de73ed6b010edeb25f0c99f57b93fb and its Git parents/file bytes, exact
runtime `c46` and wheel
`52eb7107e5e90d833eb80461b66fae6c4488b3a45632c2dbe20ae2c3c8a4ece7`. Both
streamed JUnit completion markers matched exact bytes and one finalization;
all51 programme records and exact command sequences validated. All17provenance
records retained actual ext4/relatime inputs. The
[bounded native receipt](../design/combined-bounded-installed-2026-12-28.md)
and full JSON preserve this source/wheel boundary separately from metadata
publication. The promotion controller proved reversible path/case
normalization. Old21-member receipts remain unchanged historical boundaries.

Publish these durable facts after documentation gates, then verify the latest
published metadata candidate's applicable CI/native packet before requesting
renewed current whole-plan/proof assessments. No managed-concurrency, systemd,
XFS, scale or release gate is cleared by this ordinary hosted repeat.

### M1t: make qualification orchestration boundaries explicit

Current whole-plan response8166161983 independently verified the published
23-member packet and found no additional implementation defect in its inspected
contracts. Proof response8166184403 accepts the precise bounded generated-test
claims. The separately refreshed pre-merge Unit Architecture row8159521593
identifies three maintainability concerns in the current source: implicit wall
clocks, lifecycle units combining distinct stages, and a writing function named
survey. These are current findings, rather than the earlier unknown stale row.
Address them under the standing implementation authorization before readiness.

Inject the existing small callable clock convention through admission, lease
creation and the command edge; use deterministic clocks for age and budget
tests. Keep reported job time bound to actual Actions metadata. Rename the
internal writing survey operation to record_preflight, retaining the external
phase name for workflow compatibility. Test the phase boundary explicitly.
Extract preparation, failure evidence, native execution/validation and final
result projection into named stages while retaining their exact order and
failure/retirement obligations. Isolate the actual-terminal omission control
from orchestration, reusing the existing result parser rather than duplicating
it. These are test-harness boundaries, not new product ports or a second runner.

The refreshed Developer Documentation row correctly finds ambiguous roadmap
wording. This plan delivers the installed repeat within3.2.3, not completion of
the integrated stack and baseline acceptance merely by publishing a receipt.
Keep3.2.3 unchecked until all its evidence and prerequisites are reconciled;
make the receipt and PR wording precise. Record the actual completed repeat and
the remaining integration/review boundary in the roadmap. Do not claim managed
concurrency or mark later roadmap tasks complete.

Commit this repair checkpoint before source edits. Execute focused tests,
meaningful negative controls, all ordered local gates and a fresh exact-head
native readback after the refactor. Reconcile each current pre-merge row and
renew affected current assessments. The source447 and metadataf0 receipts
remain historical exact boundaries and are never relabelled as the refactor.

M1t source controls:198focused cases and two snapshots pass. Five planted
faults fail specifically for ignored budget/lease clocks, retirement before
post-verification, success before retirement and acceptance of a dropped actual
terminal; exact bytes are restored. The first mutant round exposed an
incomplete mock digest in the new retirement-order test and is excluded. After
repairing that fixture, all five intended diagnostics occur. The extracted pure
result projection is structurally identical to both independently verified
actual packets447/f0 across their17case observation sets. This is finite output
equivalence, not an exhaustive diffbehavior proof. The
[phase controls](../design/installed-qualification-phases-2026-12-28.json)
retain controller, log and source hashes. Ordered gates and a fresh native
repeat remain the next acceptance boundary.

CodeScene initially stopped before source gates because adding the clock made
_qualify exceed four arguments. Bind the existing budget predicate to the job
start and clock at execution, then pass its zero-argument late check. A named
regression requires controls before that check and refuses native execution
after exhaustion. No threshold is changed. All five mutations still fail their
intended regression after this interface repair.

M1t all eight ordered gates pass at tree
`c05021e0df30b332e953a993a569ea814774dfe0`; CodeScene is clear. The five
controls' source hashes match the exact gated modules. The full suite
passes4,043tests, with810explicit optional/native skips and12snapshots. Initial
rounds stopped truthfully at CodeScene, Ruff, Vulture and the newly ranked
managed-helper duplication family; only the final round cleared every gate. The
considered exception preserves both independent admission checks. After this
source-frozen result update, rerun documentation gates and publish M1t; its
fresh hosted/native readback and current assessments remain open.

M1t readback is now complete: head `379c06203abd3961ef238d81e04661a5c409e75c`,
run52402176415/job162093133716,119seconds. Artefact18095690331 contains413276
ZIP bytes, API SHA-256
`6389c6f25d2e64a3381ab86954d697f7af720aef76e8ed7ab01c208f0ee49180`. Independent
verification binds692Git inputs,23closed members, workflow
08f520a4a3afa458e78bb29d66113206f1b2ff99 and exact parents/file bytes, all17
native cases/seven semantic controls/three pin refusals/dropped actual
terminal, 160exact Cargo workloads,51programme
identities,17provenance/teardowns, both JUnit completion markers and
owned-stage absence. Wheel SHA-256 is
`00a3402dd4975b254bb397514fd3f23bf884c0e7e1cea7a47a8f310af07613ec`.
CI52402176265 and Act52402176310 also pass. Public replay8166921752 preserves
these current facts separately from earlier durable native receipts.

### M1u: remove the installed-harness dependency cycle

The refreshed379 pre-merge rows make further findings. Accept the concrete
wheel-to-lane dependency cycle and the command validator's deferred import of
the execution test's revision table. Remove those reversed dependencies in a
separate atomic refactor; preserve values, public helper call signatures,
stream budgets, exception types and actual command results.

Before adding helpers, the source sweep found no neutral installed capture
module. The shared wheel verifier owns require and env catalogue today, while
the lane output imports them and the wheel calls back into the lane. Extract
the shared refusal/byte-limit contract, bounded text sink and installed command
capture into small neutral installed helpers. Keep qualification record writing
and manifest policy in the lane. Re-export established helper names where
needed rather than duplicate their implementation. These are installed-test
facilities only, never application ports or a general command framework. Keep
the existing strict incremental decoder and deadline boundary.

Move the unchanged five-version revision table into a neutral installed-native
data module, imported visibly by both execution and validation. The existing
Cargo witness helper is already400lines, so adding the table there would
violate the repository limit. Resolve uv and the Python programme at their
actual command boundaries rather than import time. Rename evidence.area to
ensure_task, making its create/rejoin writes explicit. Add a deterministic
read-only admission test and a real CLI refusal scenario. No native compiler
may be invoked locally by those source tests.

The Testing row's claim that the external phases have no actual end-to-end
witness is contradicted by the completed379 workflow: it invokes this exact
repository CLI through survey, run and publish, then the independent downloaded
packet verifies their persisted contracts and existing seventeen BDD cases.
Keep that real witness and explicitly reconcile the stale in-progress wording;
do not substitute a mocked full-native replay or duplicate the baseline BDD
suite solely because its existing feature file did not change. The native lane
is a repository-owned behavioural test exercised by CI, not CI colour alone.

Other broad split/ambient-input requests need a causal assessment against the
accepted adapter boundaries. Admission is explicitly an OS adapter, not a pure
domain predicate; current_context is inspected to refuse unbounded observers.
Do not invent parallel host-port frameworks. The result validator deliberately
keeps bounded formats and their acceptance protocol together. Document the
remaining cohesive boundaries and seek a focused disposition of concrete
findings, rather than splitting every related operation by return type.

Commit this addressed planning checkpoint after documentation gates, then
execute M1u immediately. Run focused source tests, directed mutations, ordered
full gates and a fresh actual hosted native readback. Renew affected current
assessments and all pre-merge rows. Keep receipts and checklist bound to their
actual heads; formal review and stack handoff remain open lifecycle work.

M1u implementation now extracts those neutral foundations without a production
runtime change. Four fresh-interpreter dependency checks and read-only survey
checks pass. Four actual CLI scenarios cover survey/run/publish host refusal
and a real permission-denied retirement followed by actual publish refusal. The
latter uses a private synthetic archive, never a native qualification
substitute. Seven finite properties cover budget translations, valid/invalid/
incomplete UTF-8 and independent JUnit text, depth and field limits.

The final focused selection passes196 cases and two snapshots. Seventeen
planted defects fail their intended tests; exact source bytes are restored
after each run. The initial retirement BDD run exposed a runtime annotation
import in the test and was corrected before acceptance. Whole-project gates,
fresh installed repeat, current assessments and lifecycle handoff remain open.

M1u all eight ordered gates now pass at tree
`46f0bbeccbde79c59384f9f221b8d713ce7f5787`:4059 tests,810 explicit skips and
twelve snapshots, with clear staged CodeScene. Source, workflow, build and lock
inputs were compared byte-for-byte with that tree before this receipt update.
The [source receipt](../design/installed-neutral-boundaries-2026-12-28.md)
records all seventeen restored controls and the actual failure-CLI boundary.
Initial gate rounds caught a direct constant re-export and moved duplication
exception locations; both are corrected without runtime or threshold changes.
Publish this milestone after renewed documentation gates, then qualify its
actual installed wheel on the isolated hosted runner.

### M1u coverage-interpreter repair

Published implementation `ea886861437ca43a6c0990bbb855999431fb2bb4` passed the
actual installed lane 52411240939 and Act 52411240998. Independent readback
verifies 23 packet members, 703 committed Git inputs, 17 native cases, 7
semantic controls, 160 Cargo commands and 17 actual provenance/teardown
records. Wheel SHA-256 is
`d3508bbb9ae2b09bea1d8311e4a1bbf51982b8a23851feaa124ca223611e0b34`. The job
lasted 142 seconds on actual ext4/relatime. This does not qualify managed
concurrency or the wider host mount matrix.

Regular CI 52411240982 correctly failed three new CLI refusal tests. Its
coverage interpreter lives in .venv-coverage, so invoking the original source
CLI reaches the locked-project-interpreter refusal before the intended host
refusal. The native lane uses the correct locked interpreter and is unaffected.
Do not weaken that guard. Generalize the existing exact-helper copy fixture for
all four refusal scenarios: an owned private root links .venv to the active
test interpreter, then runs the unchanged copied CLI bytes. It supplies no
authenticated source or native grant; each phase must still reach the exact
host refusal before any task is created. The real retirement-publication case
uses the same helper without changing its actual permission refusal.

The defective CI run is the red regression witness. All four repaired real CLI
scenarios pass locally; repeat complete local gates and hosted CI/native
acceptance before current assessments. No production runtime or interpreter
policy changes.

The coverage-interpreter repair passes all eight ordered local gates at tree
`91e3f51fa650d63823f431d2a25d9b5d94b5f50b`:4,059 tests,810 explicit skips and
twelve snapshots. Source/build/workflow inputs were frozen before this receipt
update. The durable neutral-boundary JSON retains the exact earlier native
receipt and the separate repair bindings. Renew four documentation gates and
CodeScene, publish the last repair without a checkpoint marker, then verify
fresh hosted CI and native evidence before current assessments.

### Durable M1u repaired-repeat reconciliation

Completeness response8168863155 inspected the implementation and independently
downloaded the current native packet. It found no confirmed remaining
implementation defect, but correctly required the latest tested boundary in
docs/design, distinct from its later documentation commit. The neutral-boundary
JSON now records functional candidate
`2f60caebde380f326e75aa85849530043a042e2d`, run52413650852, wheel
`037040b02e8d30efaf673d7c1bdf940465b73a7923875780082623bf868b49f4`, 703 exact
inputs and the complete independently verified acceptance. Preserve all earlier
receipts under their own pins.

The implementation milestones M1/M1r/M1s/M1t/M1u and the actual M2 repaired
repeat are complete. This reconciliation closes the durable receipt omission.
Current assessments, the saved pre-merge rows, formal review and final stack
handoff remain the normal delivery lifecycle; none is bypassed or marked
complete by this documentation checkpoint. Seek a whole-plan implementation
verdict after publishing this reconciliation, and keep draft until its required
assessments and saved rows clear.

Saved Developer Documentation row8159521593 at00:24UTC correctly requires the
progress checklist to reflect M1u, its coverage repair and current M2 results.
The checklist above now records those completed implementation milestones and
the durable receipt separately. The historical narrative retains its original
execution order; its later result addenda supersede earlier pending wording.
Only current assessments, formal review and final handoff remain open in the
combined delivery-lifecycle checkbox. No review or readiness requirement is
waived, and no new native claim is assigned to a later metadata commit.

### Saved module-documentation repair

Current-head completeness8169608137 and proof8169661722 accept the complete
implementation and its nine bounded properties at `b07f95fc`. Saved-row
reconciliation8169642355 confirms Developer Documentation now passes, but
requires twelve test module headers to explain their purpose, utility and
non-obvious relationships. Expand those headers with accurate named helper
relationships and native/source boundaries. The AST of every module body after
the first docstring is unchanged; record that comparison and preserve all test
logic. No proof, production or workflow policy changes. Run all ordered gates,
publish the last repair and renew the affected saved rows and candidate binding
before readiness. Keep the qualified functional2f receipt distinct from later
documentation heads.

The twelve expanded module headers pass all eight ordered gates at tree
`1f0a6a3494f7f14a58fcd2ac5a97059d1be97bf7`:4,059 tests,810 explicit skips and
twelve snapshots. The complete body AST after each first docstring matches the
preceding source, with current hashes retained in the neutral-boundary JSON.
CodeScene is clear. Source/build/workflow bytes match the gated tree before
this receipt update. Publish after renewed documentation gates, then renew
current hosted checks and saved Module-Level Documentation before readiness. No
earlier native receipt is relabelled as a later header commit.

The next actual saved row at01:34UTC accepts those twelve headers and names
only two further changed modules: installed_wheel and
test_installed_cargo_port. Expand their headers to describe exact
revision/wheel admission, bounded capture, the shared refusal contract, serial
unmanaged Cargo admission, provisioned version resolution and provenance.
Preserve every function body, verified by complete post-docstring AST
comparison in the neutral-boundary JSON. Current whole-plan
assessment8170588395 and bounded-proof8170622646 are affirmative at 09ff; this
documentation repair requires renewed gates and candidate binding, not a new
native scope or changed acceptance policy. Lifecycle remains open.

Both additional headers pass all eight ordered gates at tree
`26f263f63805a2d02cec9c219071856d633abb36`:4,059 tests,810 explicit
optional/native skips and twelve snapshots in125.05seconds. Post-docstring
function bodies, production, build and workflow bytes match the gated tree. The
separate JSON records the exact two-module comparison to09ff. Publish after
renewed documentation gates; current hosted qualification and assessments
remain required.
