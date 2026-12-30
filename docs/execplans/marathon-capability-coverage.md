# Qualify retired capability CLI under coverage Python

Roadmap 3.2.3 qualification repair. The original PR142 comparison base was
b1b0f7e8a72b52982159a0450d92219443812330. The intermediate parent was
a3208dee54403044ad563bdd49b4ddb16503625a. The EP-J4 comparison uses
f0c99d95ed2409cf867c7559ce579b0aa71fc1ff. Preserve earlier evidence against its
own inputs.

## Purpose and context

PR148 hosted CI 52553089813 failed three inherited capability CLI tests because
coverage runs under .venv-coverage and the production command requires the
locked project .venv. Each intended refusal instead stopped at that earlier
guard. Local .venv execution did not expose this arrangement defect. Preserve
the production interpreter restriction and the unconditional retired host-route
refusal. No account or service command may execute.

Surveyed tests/installed_retirement_fixture.py: copy_command already copies
actual installed helpers into an owned private root with .venv linked to the
active interpreter. Surveyed test_capability_recovery.py: the diagnostic test
already uses a synthetic execution action, while direct-route tests invoke the
real command. Reuse the private-root approach; supply the required managed
helpers to that copy rather than widening the existing copier for all callers.
Do not add a generic launcher or compatibility layer.

## Conformance basis

ADR 001 A1-A3 and ADR 002 are unchanged. User instruction requires Podman for
physical account/service fixtures; these command refusal tests execute only
Python in private directories, with no fixture account or manager creation.
PR142 owns disabled host dispatch; PR146 and PR148 remain independent journal
work. Integrate the repair at this earliest predecessor, preserving histories.

## Constraints

Change test arrangements only. Retain exact current production command bytes
and interpreter guard. Any synthetic root must be declared as such and must not
qualify a wheel, real source revision or physical container. Preserve the
actual command entry point, diagnostics and refused result. No engine or host
account/service operations. Test files stay below 400 lines.

## Verification plan

I1: all three intended refusal paths are reached under both normal project
Python and a differently named Python environment. Use a disposable private
root with actual copied helpers and an explicit .venv link to the executing
interpreter; retain the existing parent helper path when importing tests.
Demonstrate the current arrangement fails under a differently named prefix
before the repair. Real subprocesses must report the intended refusal text.

I2: interpreter mismatch still refuses before dispatch. Retain or add a direct
wrong-prefix command test; seed omission of the guard and require that oracle
to fail. Seed the retired-route refusal omission behind an execution trap;
require the intended test to fail before any host command is constructed.
Existing Cuprum and OS interfaces are assumptions, not newly proved code.
Finite command cases do not prove arbitrary subprocess retirement.

## Milestones and commands

EP-C1: commit the plan, open a draft successor to PR142 and obtain an
independent challenge. EP-C2: implement the bounded arrangement repair, run
normal and alternate-prefix red/green controls and all local gates, then exact
hosted coverage CI. Gates: make check-fmt, make typecheck, make lint,
serialized make test PYTEST_XDIST_WORKERS=2, make audit, make markdownlint and
make nixie. Inspect CodeScene output and preserve failures in leased scratch.

## Tolerances

Against the comparison base, allow 70 net test/helper code lines, zero
configuration lines and 30 non-plan prose lines. ExecPlans are excluded. Reuse
existing modules and at most one local test fixture; no new module is planned.
A required larger change triggers a concrete plan revision before execution.

## Risks

Copying incomplete helpers could fail before the intended boundary. Assert the
actual refusal diagnostic and trap disabled dispatch. Avoid claiming coverage
for child processes merely because the parent runs under a coverage Python.

## Progress

- [x] 2026-12-29: inspect the exact failed hosted test diagnostics and existing
  private-root command-copy fixture.
- [x] EP-C1 independent challenge 8191372655 reconciled before implementation.
- [x] EP-C2 local repair and bounded negative controls.
- [x] EP-C2 prior candidate 249 hosted checks pass, with the limitations below.
- [x] EP-C2 assessment 8192975667 of ca1e6276.

## Surprises & discoveries

Local green .venv tests did not establish compatibility with hosted coverage
Python. The interpreter admission guard is working as designed.

## Decision log

Use a separately reviewable test-only repair based at PR142. Keep product
admission unchanged and label private-root evidence as synthetic.

## Outcomes & retrospective

The CLI coverage repair passed locally and under hosted coverage at
153e4c017bf6d0889f1ec125f6abc07cbb78feb2. Review 8219786765 found no
implementation defect. The requested formal review remains separate. Neither
physical Podman acceptance nor pytest branch instrumentation is established.

Revision 2026-12-29: record the actual hosted failure and bounded repair before
implementation.

### Independent challenge reconciliation

Assessment 8191372655 requires complete private imports, child-local traps and
explicit alternate-prefix evidence. Copy managed_creation_diagnostic.py as well
as managed_capability helpers. Verify imported helper __file__ paths resolve
inside the private tests directory; do not use inherited PYTHONPATH. Keep the
parent fixture import separate. The private .venv links to sys.prefix, never
the resolved executable or base prefix. Record both child and parent prefixes
and require a distinct alternate environment.

Before app dispatch, child-local traps replace command construction/execution,
fixture preparation, revision lookup and publication. All normal cases must
reach the intended refusal without any trap. For seeded retired-route defects,
replace _task only in the disposable copy with a controlled task and surveyed
context so execute reaches Commands and publish reaches packet.publish; the
expected trap must fire and the ordinary refusal assertion must fail. Seed the
attribute refusal/redaction independently. Do not delete a raise and credit an
unrelated unpacking failure. Preserve nonzero exit, public label, exact refusal
and hidden untrusted label oracles.

The existing 70-line budget remains the target. If copying, traps and prefix
observations cannot fit clearly, revise this concrete boundary before expanding
source. No host account, service or engine fixture is authorized by this plan.

Revision 2026-12-29: adopt the independent challenge before implementation;
production source and interpreter admission remain unchanged.

## Local execution receipt

At 249cc8fe all seven local gates passed on Python 3.14.10 with 4,375 tests,
810 optional skips, 16 snapshots, formatting, types, lint and audit. The last
Markdown failure was caused by the separately created alternate environment
beneath build/, whose third-party README files were included by the broad glob.
After checking that no process used that owned environment, preserve it intact
under .tools as an archived prior location and create a fresh
.tools/coverage-python environment. The existing .tools exclusion applies; no
linter setting changes. Rerun the failed Markdown gate and Nixie successfully.
Keep every earlier failed log.

The actual pre-repair alternate-prefix run failed all three intended cases at
the earlier interpreter guard. Repaired normal focused tests pass 26 cases, and
both distinct alternate-prefix environments pass all four CLI partitions. Child
and parent prefixes are explicitly compared; private .venv resolves to the
active sys.prefix. Child imports are checked against the private copy.

Four actual seeded faults each fail one intended assertion, with restored
positive runs and exact byte restoration: missing interpreter guard in the
disposable command copy, controlled _task bypass for execute and publish (each
reaches the child-local command trap), and omitted attribute refusal. Receipts:
guard-review-dec29/capability-coverage-controls/combined-cases/
snapshots/receipt.json. The trap cases require the actual child's terminal
AssertionError diagnostic, not the trap literal in test source. No host
command, account, service or engine operation was reached.

The gate requested stable output assertions; three focused Syrupy snapshots
cover only the terminal refusal text, paired with exact JSON/public-name and
redaction assertions, nonzero status, prefix identity and child-trap checks.
All product/helper bytes match the comparison base. Own changes are 48 net
Python test lines and 10 snapshot lines (58 total), zero configuration and zero
non-plan prose. The existing module is 362 lines, below 400. No runtime or
packaging dependency changes. Hosted coverage is still required.

Revision 2026-12-29: record the implemented private-copy boundary, focused
snapshots, actual negative controls and local gates without transferring them
to hosted, installed or native qualification.

### Whole-plan assessment repair

Assessment 8192271717 of rc-149-capability-coverage-1 confirms the bounded
coverage-prefix repair but identifies an incomplete child-prefix oracle.
Require the complete list of PREFIX= output lines to equal the one exact
parent-prefix line; substring containment is insufficient. Seed a child report
that extends the parent prefix and require the new oracle to fail, alongside
the four retained controls. Keep the 70-net-test-line ceiling and unchanged
production/helper bytes. This adds no execution authority or interface.

Correct the plan's mistaken publish-control description: execute reaches
Commands after the controlled task return; publish reaches packet.publish.
Publication, not revision lookup, is its actual trapped next boundary. This is
a factual plan-record correction matching existing code, not a new behaviour.

The prior exact candidate 249cc8fe6d97eabb814a4c65e15160039eb8d8eb passes CI
52562562166, Act 52562562179 and installed-cargo 52562562042, including all
four intended CLI partitions in the coverage environment. The hosted log warns
that SlipCover could not activate pytest branch coverage; no branch-coverage
qualification is claimed here. The repair qualifies command refusal under the
coverage interpreter, not the instrumentation tool's internals. Keep this
limitation visible in the acceptance receipt.

Requalify the prefix-oracle repair locally and on its new hosted head before
candidate-bound reassessment. This prior qualified candidate is not silently
credited as the post-repair head.

Revision 2026-12-29: reconcile the three assessment findings before changing
the prefix oracle. Whole-plan clearance remains pending the repaired candidate.

At ca1e6276 the exact-prefix repair passed all seven gates with 4,375 tests,
810 optional skips and 16 snapshots. The distinct alternate prefix passes all
four CLI partitions and the same three focused snapshots. Five actual seeded
faults each fail one intended assertion, with restored positive runs and exact
bytes: the original four plus an extended child prefix, which the complete-line
equality rejects. Final receipt:
guard-review-dec29/capability-coverage-controls/combined-cases/snapshots/
exact-prefix/receipt.json. CodeScene reports no introduced finding.

Own test code is 50 net Python lines plus 10 snapshot lines (60 total), below
70; the existing module is 364 lines. Configuration, product and helper bytes
are unchanged. Publish this implementation milestone, inspect its actual hosted
results in the PR/ledger and request a renewed candidate-bound assessment. The
prior 249 hosted record remains separate, including its unavailable branch
instrumentation warning. No physical/native/installed qualification follows.

Revision 2026-12-29: record exact-prefix implementation and repeated controls;
the subsequent whole-plan assessment 8192975667 covered ca1e6276.

## Repeat coverage after the custody and installed harness joins

- [x] EP-C1. Hosted CI 52708597382 on the joined parent failed the same
  three command assertions under coverage Python. Review 8192975667 already
  assessed the correction at ca1e6276. Neither the installed command nor its
  managed adapters changed in the parent update. The rehearsal leaves only the
  original test, snapshot and plan differences.
- [x] EP-C2. Join the current PR142 checkpoint without rewriting either
  branch. Verify exact source and snapshot equality against ca1e6276. Require
  all four CLI partitions under both project and alternate prefixes including
  the mismatched interpreter control. Retain the copied child traps and the
  same terminal refusals. Do not use physical accounts, services or a relaxed
  interpreter guard. Stop on any unexpected command.
- [x] EP-C3. Run the seven gates as before. Require new hosted coverage and
  ordinary installed recovery separately. Check the exact joined head and renew
  review before integration. Preserve the previous failed parent evidence.
  Revert the join on a changed execution boundary.

The joined candidate retains the test and snapshot bytes from ca1e6276. Four
partitions and three snapshots passed under the project interpreter. An initial
alternate environment exposed dependencies only via PYTHONPATH, which isolated
Python ignores. All four failed before the prefix check could observe the
child. Give the private alternate environment access to the project site
packages through its own site configuration. All four partitions and three
snapshots then passed, including the exact child prefix and the deliberate
mismatched interpreter. This exercises prefix selection only. Hosted coverage
remains separate.

### EP-C3 and module documentation

The failed parent CI subject was abe1a346. Only the plan changed between that
source and the comparison base a3208dee. At 62431479 all seven local gates
passed with 4659 tests, 786 skips and sixteen snapshots. Hosted CI 52711195043,
Act 52711195095 and ordinary installed recovery 52711195049 passed. Independent
verification checked all 810 Git inputs, seventeen native cases, seven semantic
controls and 160 Cargo commands. The wheel digest was
`77e807358ce6f98c58e6b05ae179345e7d491b52840acc9d8d84aa963a627c08`. The earlier
verifier configuration retained PR144's workflow reference and correctly
rejected the packet. Repeating with PR149's merge reference and a new Git
export passed. No service qualification follows.

Review 8214932943 found no implementation defect. The saved documentation check
identified the incomplete description of the copied command in the recovery
module. Explain the two command tests, interpreter choice and command traps
there. Preserve executable statements and snapshots. Repeat the focused command
partitions, gates and review after this repair.

### Reconcile EP-J4 on PR142

PR142 at f0c99d95ed2409cf867c7559ce579b0aa71fc1ff now includes the private
copy, interpreter assertions and refusal checks from this branch. Keep the
entire recovery test module and its snapshots from 7f5f9088. The remaining
change against the predecessor contains only this plan, that module's
documentation and snapshot plumbing, and the three snapshots. The four CLI
cases and three snapshots passed in both the project and alternate
environments. No runtime or workflow file differs from PR142. Verify hosted
coverage and installed recovery on the new subject before acceptance. No
account or service operation is permitted.

### EP-J4 results after the merge

At 153e4c01 all four CLI partitions and three snapshots passed under each
prefix. The five earlier seeded omissions and substitutions belong to the
exact-prefix repair above. They were not repeated on this merge. The seven
local gates and hosted CI 52741832853 passed with 4,675 passes, 786 skips and
16 snapshots. The hosted log confirms that SlipCover could not activate pytest
branch coverage. Act 52741832921 passed.

Independent verification of installed recovery 52741832840 covered 810 Git
inputs, 17 native cases, seven semantic controls and 160 Cargo commands. The
job took 120 seconds on ext4 with coalesced access times. The wheel SHA-256 was
`4d6d84a7254fc57fa68d030b34153ce3961b234cbb67a630f684b99187b3bbd7`. This
separate installed run does not turn the synthetic command checks into a
managed service receipt. Keep roadmap 3.2.3 open.
