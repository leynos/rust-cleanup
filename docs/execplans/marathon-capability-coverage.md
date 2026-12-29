# Qualify retired capability CLI under coverage Python

Status: PROPOSED. Roadmap 3.2.3 qualification repair. Comparison base:
b1b0f7e8a72b52982159a0450d92219443812330 (PR142).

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
- [ ] EP-C1 independent challenge.
- [ ] EP-C2 repair and exact candidate qualification.

## Surprises & discoveries

Local green .venv tests did not establish compatibility with hosted coverage
Python. The interpreter admission guard is working as designed.

## Decision log

Use a separately reviewable test-only repair based at PR142. Keep product
admission unchanged and label private-root evidence as synthetic.

## Outcomes & retrospective

Pending execution and hosted qualification.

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
context so execute reaches Commands and publish reaches revision lookup; the
expected trap must fire and the ordinary refusal assertion must fail. Seed the
attribute refusal/redaction independently. Do not delete a raise and credit an
unrelated unpacking failure. Preserve nonzero exit, public label, exact refusal
and hidden untrusted label oracles.

The existing 70-line budget remains the target. If copying, traps and prefix
observations cannot fit clearly, revise this concrete boundary before expanding
source. No host account, service or engine fixture is authorized by this plan.

Revision 2026-12-29: adopt the independent challenge before implementation;
production source and interpreter admission remain unchanged.
