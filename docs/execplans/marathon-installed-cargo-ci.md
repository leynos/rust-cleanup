# Qualify the installed combined wheel on isolated runners (3.2.3)

## Purpose and current dependency

Repeat the existing seventeen installed Cargo recovery cases against the
current combined producer without running native compilers on the shared
managed host. This is the installed acceptance repeat required by #136 M4r and
roadmap3.2.3, not a new cleaner or a replacement for managed concurrency4.2.2.
The branch starts at #136 `e25fbf8c`, runtime `c46dbe31`. Its immediate PR
target remains #136 until that predecessor merges. Preserve the existing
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
- [ ] Commit and publish this planning checkpoint after documentation gates.
- [ ] Challenge identity, confinement, failure retention and non-vacuity.
- [ ] M1. Implement the bounded runner and qualify its host-free controls.
- [ ] M2. Run the installed seventeen-case lane on the exact hosted candidate.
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
existing Cuprum catalogue/checked-run conventions and Python3.14. The scripting
guide's older3.13 statement yields to the repository baseline. Keep every
module below400lines. Tests live in top-level tests. Add no Verus or proof-only
duplicate of production predicates.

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
real1.99.1 and1.100.1, before disabling automatic installation for execution.
Run one pytest process without xdist and one native command at a time. Keep
source-only and installed results distinct. A skip or unexecuted lane is
blocked, not green.

Admission is one explicitly labelled unmanaged serial lane on a fresh isolated
hosted runner. Before native work, confirm the existing unmanaged-host survey,
minimum12GiB available and less-than99-percent usage boundary, stage ownership,
mode and mount. Never delete preinstalled software or other output to make the
floor pass. If the runner lacks space or a required filesystem property, retain
that failure and report the unsupported lane. No host token or capacity survey
is used as evidence of admission.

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
actions from the existing Cargo workflow and permissions contents:read only,
checkout credentials disabled. Pull-request path filters cover the runner,
workflow, installed harness and relevant runtime; workflow dispatch permits an
explicit candidate repeat. Avoid a second native matrix: one job owns all
seventeen cases serially. Ordinary source gates must not start native Cargo
locally.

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
