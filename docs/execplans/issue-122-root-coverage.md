# Show how much of the five-root fallback was scanned (#122)

Status: M1 to M6 are implemented. Hosted checks passed on a published head, and
the review of the final head is recorded on the pull request. The plan was
reopened for M2 after private controls demonstrated root redirection, and M2 is
closed.

Branch: `issue-122-root-coverage`. No numbered roadmap task. This independent
prerequisite for scheduled acceptance complements roadmap 5.1.2.

## Purpose and conformance basis

On 27 December a host reported 19 protected targets under two roots, leaving
three conventional locations outside the sweep. After this change, running
`rust-cleanup --dry-run` without configuration in a disposable home containing
all five directories reports five selected and five successfully scanned roots.
An explicit empty list still scans none.

Issue 122[^1], design sections 4, 7.3 and 11.8 and architectural decision
records 001–005 at `8710b3cbe01fd5a80e1670035f5e49f7d6d63e45` govern milestone
M1 below. There is no separate terms of reference. No change depends on the
proposed plugin, partial removal, or shared lease handoff.

## Context and orientation

In `rust_cleanup/`, `scan_root_expressions.py` names two defaults. The
`roots.py` selector canonicalizes paths, then retains only outermost roots.
Explicit duplicates can disappear without a skip record. In `cli.py` validate
positional roots before loading configuration. In `sweep_discovery.py` the
single loop aggregates failed inspections, which cannot by themselves count
failed roots. Follow their projection through `sweep_telemetry.py`, `sweep.py`
and `diagnostics.py`. The bounded event vocabulary is in `observability.py`.
Existing tests cover root properties, CLI precedence, discovery failures,
service teardown and protection. Two tests pin the old default pair. The 1.3.4
plan records earlier budget growth for docstrings and helpers. There is no
comparable five-root budget. The 1.3.4 code budget grew from 600 to 730 net
lines and its prose from 5 to 12. This work counts churn instead. The current
development environment lacks pytest-bdd. Include that required test runner
only in the development group and record the change in the developers’ guide.

## Constraints

Keep Python 3.14, Cyclopts, the existing runtime dependencies, one lock, one
walk per effective root, the existing classifier, guards, target counts and
result unpacking. No service rollout or host sweep. Never use a real home as a
test fixture. No new metric labels containing paths. Retain existing error
codes, including status 1 for incomplete discovery and 3 for unresolved
pressure. Preserve explicit and configured path validation.

## Tolerances (exception triggers)

Review `git diff --numstat 8710b3cb` including staged additions. Exclude
ExecPlans. Allow 1,200 changed lines (added plus removed) in production, tests,
features and snapshots for the reporting chain and behavioural cases. Allow 350
separately for the example, development manifest and lockfile, and 300
separately in other documentation for guides and a receipt. These include
headroom for validation and wrapping. Stop and record options if a budget,
400-line code file limit or deletion boundary would be breached.

## Risks

Treat a partial walk as failed even if it found targets. Never infer success
from selection or lock contention. Check built-in aliases to home or its
ancestors before walking. Keep the installed test service isolated by setting
HOME and all relevant XDG paths, with a unique transient unit and dry runs.

## Milestone M1

1. Add pytest-bdd with `uv add --dev pytest-bdd` and run `make build`. Extend
   the existing selection and discovery tests and add
   `tests/features/root_coverage.feature` with the following behaviour. Run the
   affected tests with `.venv/bin/pytest` before changing production. Require a
   failure showing the old pair or missing coverage. Remove temporary strict
   expected failures after observing them.

   ```gherkin
   Feature: Root coverage
     Scenario: Conventional output
       Given a home with output under all five defaults
       When the operator previews cleanup without roots
       Then five roots and five targets are scanned

     Scenario: Deliberately empty scope
       Given a home with output under all five defaults
       When the operator previews cleanup with an empty root list
       Then no root or target is scanned

     Scenario: Incomplete discovery
       Given two roots with two failures in one
       When the operator runs cleanup on both
       Then one root succeeds and neither loses output
   ```

2. Extend the fallback in order to `~/.lody/repos`, `~/Projects`, `~/scratch`,
   `~/worktrees` and `~/work`. Count selection by source and outcome, then
   count completed roots and failures in the existing walk. Carry the result to
   human and structured diagnostics. Update the design, guides, README and
   example, distinguishing a role override from deployed state.
3. Run `make fmt`, then `make check-fmt`, `make typecheck`, `make lint`,
   `make test PYTEST_XDIST_WORKERS=2`, `make audit`, `make markdownlint`,
   `make nixie` and `git diff --check` sequentially. Require successful exits.
   Check the budgets, receipt, guards and examples before closing M1.
4. Build a wheel with `uv build --wheel`, install it into a clean environment
   with `uv pip install --python` pointing there, and invoke its absolute
   command with `systemd-run --user --on-active=2s --collect` using the
   isolated environment above and `--dry-run`. Compare fallback and configured
   results against the fixtures. Record the tested revision, command, counts
   and unit teardown. A missing manager blocks this receipt.

## Verification plan

- Every requested entry is effective, absent, invalid or redundant. Count
  redundant aliases and descendants exactly once, including explicit repeats.
  Exercise these partitions with generated and named cases and a symlink to
  home. A seeded two-root fallback must miss three targets. Assume the OS
  supplies the canonical paths returned at selection. These tests cannot
  exclude concurrent path substitution.
- An effective root contributes one successful walk only when discovery
  enters it and its scan completes. A recognized holding root is excluded. It
  contributes neither a success nor a failure. Aggregate per-root completeness
  before combining inspections. Inject multiple errors under one root beside a
  successful sibling. A subtraction of error totals would undercount. Check no
  deletion after a failed scan and no successes on lock contention.
- Assert bounded tokens and counters with real emitted records and focused
  snapshots. Exercise absent defaults, invalid paths, configuration and CLI
  replacement, empty selection, and the two scenarios above. Check protected
  and out-of-scope sentinels survive and exercise the existing mount, source,
  active-build and lease controls. The installed service tests packaging and
  environment assumptions separately. Neither tests nor a receipt establish
  rollout on any host.

Both the human and event summaries give the origin (builtin, config or cli),
requested count, effective count, absent and invalid counts, and the count
deduplicated (equal canonical aliases plus nested roots). Count all supplied
entries before collapsing them. A scan result reports successful roots and
failed roots separately from failed inspections. The lock is acquired before
discovery. An invalid explicit root, inaccessible configured root or busy lock
cannot report any completed walk. Exercise those early exits with named CLI
tests. Use a marked target under each default and prove the discovered set.

## Recovery

Retry with fresh isolated paths and unique units. Stop only a test-owned unit
if interrupted. Restore the previous fallback with an explicit two-root list or
revert M1. This cannot restore files already removed. Keep evidence under the
renewable marathon lease.

## Progress

- [x] 2026-12-28 01:24 UTC. Inspected the reporting and selection boundaries.
- [x] 2026-12-28 01:29 UTC. Captured failures against the two-root fallback.
- [x] 2026-12-28 01:36 UTC. Implemented M1 and repeated installed acceptance.
- [x] 2026-12-28 01:39 UTC. Passed final gates on the revised tests.
- [x] 2026-12-28 01:41 UTC. Reproduced missing explicit rejection counts,
  fixed the reporting boundary and repeated both scheduled previews.
- [x] 2026-12-28 01:43 UTC. Validated the review changes.
- [x] 2026-12-28 02:29 UTC. Reproduced the two holding-root miscounts and
  the strict home inspection error on `d68eda15`. Added the two-root fallback
  control. Repaired selection and walk accounting and checked generated cases.
- [x] Rerun full M1 gates and installed acceptance from a clean checkpoint.
      Record the full source commit, runtime tree, wheel digest and receipts.

Entries below were added on 1 January 2027 from the milestone records in this
plan. Commit names are those the records cite; later rebases renamed them.

- [x] 2026-12-28. M2 kept selection authoritative. At `46933a6c` eight gates
      passed with 2,053 tests and 542 skips; see the wheel receipt under
      "M2 installed command receipt".
- [x] 2026-12-30. M3 generated changes to the selected names. At `a152e079`
      seven gates passed with 2,084 tests and 513 skips; see "M3 controls".
- [x] 2026-12-30. M4 separated selected names from direct input. At `6a00f95e`
      seven gates passed with 2,085 tests and 513 skips.
- [x] 2026-12-30. M5 observed the directories entered. At `86e37240` seven
      gates passed with 2,085 tests and 513 skips; see "M5 source evidence".
- [x] 2026-12-31. M6 distinguished traversal from accepted observations. At
      `7beb4687` seven gates passed with 2,085 tests and 513 skips; the parent
      redirection control followed, see "M6 evidence".
- [x] 2026-12-31. Qualified a wheel from transient user units; see
      "Scheduled-service qualification".
- [x] 2027-01-01. Review round: named each unwalked root with its reason,
      separated enrolment from request resolution, and repeated the
      qualification with timer-triggered sweeps at `2a6562f8`; see
      "Timer witness, 1 January 2027".
- [x] 2027-01-01. Replayed onto supervised lease custody and repeated the
      timer witness at `26bc2b35`.

## Surprises & discoveries

Explicit duplicates were silently collapsed separately from configured ones.
Both now retain a skip record for every alias. The generated property compares
the two skip sequences over the same real directories and symbolic links.

The first full suite passed 2,020 tests with 542 skips. The duplication gate
then required consolidation in the fixture and early-return checks. Vulture
needed the qualified names of the three runtime step decorators. Markdown lint
initially included dependency documentation in a temporary installed
environment. Keep that environment at `build/installed/.venv` instead.

## Decision log

Use counts in diagnostics so the summary length does not scale with the number
or length of paths. Keep the existing path-specific error messages.

Review of PR 124 found that a missing positional argument ended validation
before a selection event. For that early exit, classify just the first error,
withhold the other arguments and omit deduplication, which never ran. Check
`test_invalid_explicit_selection_stops_at_first_failure` with a missing path
and a regular file. Both failed against `ddc23d5d` because no selection record
existed. They now require zero effective and two withheld entries out of three,
no configuration load, no lock and no walk.

CodeScene reported nine branches in `_bounded_text`. Use a single mapping for
the three controlled vocabularies. Keep the correlation token subject to the
existing regular expression. Check accepted and rejected tokens in
`tests/test_telemetry_properties.py`, and run `cs delta origin/main HEAD` and
`cs check` on every changed Python file.

Reviews 8136563132 and 8136594156 identified a root that discovery never
enters. The absence of errors alone cannot establish completion. Count actual
walks alongside failures in discovery. The same value feeds telemetry and the
human summary. Keep pre-lock selection separate so a refusal cannot imply that
any root was walked. Split typed reason classification, presentation and
refusal policy after the unit architecture review. Generated aliases exposed a
second case where repeated unsafe defaults were reported as duplicates. Check
safety before deduplication and retain the repeated-home regression.

## Installed acceptance commands

Run from a clean worktree. Set `evidence` to the canonical absolute path of the
leased evidence directory. A transient timer may unload automatically before
teardown. Stop any remaining active unit and check both load states.

```bash
set -eu
test -z "$(git status --porcelain)"
git rev-parse HEAD HEAD:rust_cleanup
case_dir=$(mktemp -d "${evidence:?}/service-XXXXXXXX")
install="$PWD/build/${case_dir##*/}/.venv"
wheel="$PWD/dist/rust_cleanup-0.1.0-py3-none-any.whl"
uv build --wheel
sha256sum "$wheel"
uv venv --python 3.14 "$install"
uv pip install --python "$install/bin/python" "$wheel"
mkdir -m 700 "$case_dir"/{home,config,state,runtime}
for root in .lody/repos Projects scratch worktrees work
do
    target="$case_dir/home/$root/project/target"
    mkdir -p "$target"
    touch "$target/CACHEDIR.TAG" "$target/build.o"
done

preview() (
    unit="rust-cleanup-${case_dir##*/}-$1"
    log="$case_dir/$1.err"
    systemd-run --user --on-active=2s --timer-property=AccuracySec=100ms --collect \
        --unit="$unit" --working-directory="$case_dir" \
        --property="StandardOutput=file:$case_dir/$1.out" --property="StandardError=file:$log" \
        /usr/bin/env -i PATH=/usr/bin HOME="$case_dir/home" XDG_CONFIG_HOME="$case_dir/config" \
        XDG_STATE_HOME="$case_dir/state" XDG_RUNTIME_DIR="$case_dir/runtime" \
        "$install/bin/rust-cleanup" --dry-run
    trap 'systemctl --user stop "$unit.timer" "$unit.service" || true' EXIT
    for attempt in {1..30}
    do
        if grep -qs '"operation": "invocation", "outcome": "completed"' "$log"
        then
            break
        fi
        sleep 1
    done
    grep '"operation": "invocation", "outcome": "completed"' "$log"
    grep -E 'Scan roots|"operation": "discovery"' "$log"
    for suffix in timer service
    do
        name="$unit.$suffix"
        if systemctl --user is-active --quiet "$name"
        then
            systemctl --user stop "$name"
        fi
        state=$(systemctl --user show -p LoadState --value "$name")
        printf '%s %s\n' "$name" "$state"
        test "$state" = not-found
    done
    trap - EXIT
)
preview builtin
mkdir "$case_dir/config/rust-cleanup"
printf '%s\n' '[scan]' 'roots = ["~/scratch", "~/work"]' > "$case_dir/config/rust-cleanup/config.toml"
preview config
find "$case_dir/home" -type f -print
```

Require five roots and five targets for the fallback, then two of each for the
configuration. Check that all ten fixture files remain and both services and
timers have unloaded. A timeout or missing record blocks qualification.

## Outcomes & retrospective

On 28 December 2026, source commit `0f01a0c48211497a24598c1000163540a6a1a907`
with runtime Git tree `c92587a8687a2e2270a19b7a52e9777fbf51b116` (check with
`git rev-parse HEAD:rust_cleanup` after committing) produced wheel
`rust_cleanup-0.1.0-py3-none-any.whl` with SHA-256
`90546af59a9732618151c08b023773471edc7a862b51447bb69631db348a24ef`. The command
ran under CPython 3.14 with Cyclopts 5.10.0 and systemd 258.11-1.fc43. Use the
wheel commands above, set a test-owned working directory and pass
`--timer-property=AccuracySec=100ms`. Start the command via `/usr/bin/env -i`
with PATH set to `/usr/bin` and HOME, XDG_CONFIG_HOME, XDG_STATE_HOME and
XDG_RUNTIME_DIR each pointing to a separate new private directory. Put a
project with `target/CACHEDIR.TAG` and `target/build.o` in each default.
Redirect each unit's output and error to its own test log.

- Built-in run `run_58f251` requested, selected and scanned five roots, found
  five targets, and completed in 45 ms.
- With `[scan]` and `roots = ["~/scratch", "~/work"]` in the XDG configuration,
  run `run_ccd6d6` reported origin `config`, selected and scanned exactly two
  roots, found two targets, and completed in 33 ms.
- Neither run reported missing, invalid, redundant or failed roots. Both
  scheduled previews finished successfully. All ten fixture files remained.
  After teardown, `systemctl --user show -p LoadState` reported `not-found` for
  both services and both timers.

These observations concern root scope only. The deletion control in
`tests/test_root_coverage.py` separately removed a cold marked target while
preserving a source tree, ordinary scratch file and out-of-scope target. The
existing tests in `test_mount_protection.py`, `test_pressure_cleanup.py` and
`test_reclamation_leases.py` exercise the unchanged guards. The role at
`8de71c28` in df12-ansible and a site override were inspected separately.
Neither establishes any host's installed state.

Revision note, 28 December 2026. Review incorporated. The plan separates scope
evidence from target totals and the deployment owner's subsequent verification.

Revision note, 28 December 2026. Recorded the scheduled wheel checks and
replaced direct service execution with transient timer activation. Remaining
validation covers the consolidated tests and documentation.

Revision note, 28 December 2026. All M1 commands passed. The full suite
reported 2,020 passes, 542 skips and six passing snapshots. The test base was a
unique directory on the session runtime filesystem with relative access time
updates, outside the host's high-pressure temporary mount. The audit found no
known dependency vulnerabilities. It skipped the unpublished local package. No
workflow, Cargo build or host deployment changed. Churn excluding this plan was
446 code, 117 configuration and 90 documentation lines.

Revision note, 28 December 2026. Replaced the receipt after the explicit
validation and vocabulary changes. Recheck local gates before publishing.

Revision note, 28 December 2026. All M1 gates passed after the review repairs.
The suite reported 2,022 passes, 542 skips and six passing snapshots. Churn
excluding this plan is 538 code, 122 configuration and 101 documentation lines.
CodeScene 1.0.67 found no new issues against `8710b3cb`. File checks also
reproduced the base's existing complexity warnings in
`rust_cleanup/discovery.py` and `tests/test_scan_root_properties.py`. The
constants-only `tests/telemetry_vocabulary.py` had no score on either tree.

Revision note, 28 December 2026. The corrected holding-directory accounting
passed 2,029 tests with 542 skipped. The two installed previews above replace
the earlier receipt. A first setup used a non-canonical output path that
systemd rejected. A second run encountered a timer already collected at
teardown. The final pair verified all four unloaded units explicitly.

## M2. Keep selection authoritative when a root changes

This repair belongs on issue-122-root-coverage before the 4.2.2 join. The
review of `2590a027` identified a second resolution of an accepted canonical
name at sweep construction and after discovery. If the selected path becomes a
symlink to home, that resolution can turn a changed name into wider authority.
Selection-time alias rejection alone cannot prevent it.

- [x] Reproduce on the published head using only a private home, a stale
      outside control and a deterministic replacement after selection.
- [x] Freeze the canonical path through both confinement and revalidation.
      Check the selected name immediately before and after each root walk.
      Treat an unresolvable or redirected name as an incomplete scan, with
      bounded failure counters. Do not rescan or substitute a different root.
- [x] Prove an earlier valid target survives a later failure. Prove an alias
      resolved at selection still permits a valid canonical scan and a fresh
      operation after restoration. Check a parent substitution, a loop, and
      substitution at the end of discovery. Requalify installed root coverage.
      Closed 1 January 2027: `tests/test_root_substitution.py` holds the
      substitution, alias and restoration cases, `tests/test_root_faults.py`
      the loop, and the timer witness below is the installed requalification.

For selected canonical path R and any candidate P, only the original R can
confer authority. If resolving R no longer gives R, discard that root's
observations and abandon reclamation. Existing mount-omission receipts and
their bounded retention still apply to abandoned sweeps under the design
document’s mount receipt contract. Resolve P for containment against the frozen
set and retain live scope checks. A pair of name checks cannot exclude an
adversarial swap and restoration within one walk. Do not claim universal race
freedom or add a second traversal. Keep explicit replacement, holding
exclusions and built-in absence semantics. Use the existing discovery failure
and abandonment ports. Explain any additional helper in the developer guide.
Keep test trees and receipts isolated as in M1.

Run the focused coverage, selection, sweep and failure tests before and after
the fix, then all eight gates and CodeScene delta. Stop at a failing gate,
record the evidence and repair before the next milestone push. Re-run the
private installed wheel and disposable service checks on the corrected head
before transferring their claims. Keep prior results historical. Roll back by
explicit safe roots and a forward fix. Do not change deployment pins or
exercise the live timer.

The private rehearsal reproduced widened discovery for all three sources. The
late substitution rehearsal had 12 failures and three passes. Review added a
final check of the whole selected set after the last walk, including the case
where scanning a later root changes the first. Reject redirection during target
identification and under a whole-target or holding lease, even into another
selected root. Check the ordinary positive controls and a fresh sweep after
restoration. Direct sweep callers supply canonical absolute paths. Aliases are
resolved at selection.

M2 reproduced 18 failures before the fix. The two regression modules then
passed 24 cases, including the added cross-root invalidation. Review required
an inspection failure to be distinguished from a known escape. The selected
canonical path is the boundary. It does not identify an inode before the first
observation. Keep this limit explicit in the design.

The broader suite found three compatibility failures. Keep stable aliases
supported by canonicalizing once at the public library entry point. The CLI
marks its roots as already selected, preserving the names validated before
locking. The accounting property injects stable-root observations alongside its
synthetic walk reports. All 74 affected cases then passed.

### M2 installed command receipt

The [wheel receipt](../design/root-scope-wheel-2026-12-28.json) pins
`46933a6c967a2d68c2f10f698c4377bbefd8b970`. All eight gates passed with 2,053
tests and 542 skips. Installed previews passed five default roots, configured
replacement with two roots, and the empty list. All fixture bytes remained
unchanged. The owned installation stage was removed. Earlier service evidence
remains historical. The restarted host has no active user manager or user bus,
so the new service receipt is blocked until an isolated manager can run without
activating managed timers.

## Review follow-up on M2

Retain M2 and the wheel receipt at e946f305. Resolve comments 5072381525 and
5072381535 by moving the issue reference to a footnote and documenting both
rendering parameters and examples. Keep every output byte, configuration
precedence and root boundary intact. Recheck formatting, types, lint, tests,
audit, Markdown, spelling and Nixie. Compare both root snapshots and the
production syntax tree excluding docstrings. No service invocation is part of
this documentation correction. A fresh isolated service witness must use
disposable Podman after the pilot is qualified.

[^1]: [Issue 122, default roots and coverage](https://github.com/leynos/rust-cleanup/issues/122).

## M3. Generate changes to the selected names

On 30 December 2026 the installed command receipt remains historical and the
new service trial remains blocked pending disposable Podman. Do not touch the
host manager. Review 8135784589 requests generated redirection controls.
Discussion 8218406401 records the scope. M1 changed 1,026 lines through
2590a027. The distinct M2 fix subsequently changed 602 lines of code and tests.
The combined comparison to 8710b3cb is 1,620, beyond the original 1,200.
Shrinking M2 would remove redirection checks. Preserve that history, report the
overrun and separate any functional refactor from this test work.

Use a new allowance of 110 changed test lines and 25 non-plan prose lines
against 4dc0b772. No production behaviour, configuration or dependency changes.
Reuse the current private walk and lease fixtures. When a selected name changes
and stays changed, its observations must be absent at the end of discovery. A
valid spelling on the next invocation permits a new scan. The model cannot
observe changes reversed between checks.

- [x] Generate a sequence of walks over private roots. Replace a parent
  before a walk, at its end or before a subsequent walk. Require no widened
  traversal, an incomplete scan, exactly the unchanged candidates and a
  successful restored scan. Omit the final recheck in a private copy and
  require detection.
- [x] Generate repeated moves of a target or holding during real exclusion.
  Check the moved contents each time and reclaim after restoring the name.
  Remove the held-name check in isolation and require the holding control to
  fail between passing runs. Never follow a redirect outside the fixture.
- [x] Check the inventory, snapshots, CodeScene and all gates. Keep the prior
  receipts and stop if a positive control cannot reclaim or an omission is
  missed. This cannot establish native or installed service acceptance.

### M3 controls

At 1c1ed92c the two focused modules passed 26 tests including the new
properties in the working tree. Omitting the final root check admitted stale
observations. Omitting only the held name comparison recorded removal of the
redirected holding. Both faults failed between passing runs. The diff adds 104
test lines and removes two. This base has no verification-inventory file. The
developers' guide records both properties. When joining into the combined
branch add both rows to its existing inventory and check collection.

Review 8218438988 requests actual visits. Compare the ordered root calls with
the selected names and exclude the pre-walk failure. The initial lint gate
reported a repeated type import block. Use the session temporary-path factory
for a fresh directory per lease example. This preserves the original imports
and avoids expanding the duplication exceptions.

The second duplication check matched unchanged type imports with a production
module. Keep both properties in test_root_substitution and reuse the existing
late-scope fixtures. This leaves the other module unchanged and excludes no
matches from future checks.

## M4. Separate selected names from direct input

Issue 122 and review 8218438988 require one authoritative name per root.
Re-resolving after selection could follow a substitution. A caller-controlled
flag on CleanupRun also lets direct callers skip alias resolution. There are
two callers of the sweep boundary. Preserve the public signature and route the
CLI straight to the selected-name function. Both paths must construct the same
sweep exactly once. Keep the existing walk, lock, lease and reporting sequence.
No other caller can select an alternate path through run options.

- [x] Remove the flag and document the selection boundary. Exercise a direct
  alias, a changed CLI name and empty selection. In a private copy route the
  CLI through the public entry point. The changed-name test must fail between
  passes. Preserve original bytes outside the selected roots.
- [x] Pass a keyword-only stability predicate through the existing scan
  checks. Default to the real filesystem check at all three observations.
  Supply a deterministic predicate only in the synthetic accounting test.
  Remove its patch of the private predicate. Repeat both generated schedules
  from M3. Retain the limitation on changes reversed within one walk.
- [x] Compare the focused tests before and after, CodeScene and seven ordered
  gates. Request another assessment of the complete change. Restore the earlier
  boundary if direct aliases fail or a redirected root receives credit. This
  change confers no deployment authority.

M3 passed the seven gates at a152e079 with 2,084 tests, 513 skips and six
snapshots. For M4 the initial focused suite passed 220 cases. The substitution
suite including the added direct caller passed 12. Re-resolving the selected
names under the lock failed the CLI redirection test. Passing unresolved
aliases to the sweep failed the direct test. Dropping the final check or the
held name check still failed the corresponding generated schedule. Each control
passed before and after its private change.

## M5. Observe the actual directories entered during substitutions

Review 8219540085 distinguishes the root argument from the directories walked.
At 6a00f95e the seven gates passed with 2,085 tests, 513 skips and six
snapshots. Retain the existing mount omission receipt before the completeness
gate and its bounded retention. A failed sweep grants no authority to remove
build output. The corrected installed service witness remains separate.

- [x] Reuse the existing walk observer scoped to each generated example.
  Compare the exact ordered root, project and target visits against the
  fixture. Retain assertions about submitted roots, surviving candidates,
  protected bytes and the restored positive control. Budget 15 test lines.
- [x] In a private copy walk an additional sibling inside the temporary
  fixture without returning its observations. Require the new visit check alone
  to fail between passes. Repeat the redirection and receipt tests, CodeScene,
  seven gates and review. Maintain the within-walk limitation. Restore the
  original test if the observer changes the walk.

The 43 focused tests passed. Walking the private sibling without including its
candidates failed the ordered directory assertion. The generated case passed
both before the change and after restoration. This control narrows the
traversal claim to the observed generated schedules.

### M5 source evidence and remaining qualification

M4 at 6a00f95e and M5 at 86e37240 each passed the seven gates with 2,085 tests,
513 skips and six snapshots. The final substitution, accounting, coverage and
receipt suites passed 55 cases and one snapshot. The sibling omission control
failed between passes. CodeScene found no new issue. Assessment 8220194457
identified an outdated persistence statement in the sweep and guide. Correct
both. A mount omission receipt may precede abandonment. This cannot authorize
target reclamation or a mode write.

- [x] Reconcile final hosted checks on the published head. `lint-test` and
  `act-validation` passed on `badf435ff17fdc1afd06542402cf4b5098fc404d`; a
  later head gets its own checks on the pull request. The limitation on changes
  restored inside a walk stands.

The formal review of the published head is recorded on the pull request, not
here. Once it has run, that record completes this milestone, with no further
edit to this plan.

1 January 2027: this item also asked for a repeated wheel and an isolated
Podman service witness. The decision of 31 December under "Scheduled-service
qualification" replaced Podman with transient user units, and the timer witness
below repeats the wheel. The same applies to the Podman statements under M2 and
M3.

## M6. Distinguish traversal from accepted observations

At 7beb4687 all seven gates passed with 2,085 tests, 513 skips and six
snapshots after correcting an extra blank line. Review 8221072693 identified a
gap between boundary schedules. A pathname walk may look up a child through a
replaced parent before returning. A persistent redirection at the post-walk
check must invalidate every observation, including valid earlier candidates.
There is no claim that pathname discovery prevents every read outside the root
during concurrent renames. Stronger read confinement would require a separate
traversal design. No deletion rule changes here.

- [x] In a private fixture redirect the selected name after the first real
  directory yield. Keep it changed until aggregation. Verify the schedule,
  failed root and empty accepted result, including base provenance. Contrast
  the stable walk. Omit the post-walk check in a private copy and verify the
  observation is rejected at the intended boundary independently of the final
  set check. Document both the read limit and the abandonment boundary in the
  design, guide and telemetry docstring.
- [x] Require complete human selection lines for aliases, invalid config
  and both explicit failures alongside the structured assertions. Substitute an
  incorrect final field and require the new tests to fail between passes. Reuse
  the existing walk and CLI fixtures. Limit additions to 75 Python lines.
  Repeat focused coverage and substitution checks, CodeScene, all seven gates
  and review. Discard any fixture that needs a live home or permits a changed
  name to supply accepted output.

M6 evidence, 31 December 2026: a second fixture redirects the parent of the
only selected root after its first directory yield, under the default
predicate, and requires no completed walk. Four seeded faults each failed their
control: no name recheck, swapped absent and invalid counts, a deduplicated
label on withheld arguments and a wrong failed count. Omitting only the
post-walk check also failed the yield-time control. The test additions came to
about 100 lines, over the 75-line limit above, because of the parent case.
CodeScene and hosted review were still outstanding then.

1 January 2027, CodeScene at `10b3f05d` against `main` at `f318508e`:
`cs delta` reports no new issue and two fixed, the large
`_CleanupSweep.execute` in `sweep.py` and the complex `_finish_one` in
`leftovers.py`. `cs check` passed on all 37 changed Python files: 32 score
10.00, `test_verify_contracts_shipped.py` 9.38, `discovery.py` 9.57,
`cli_support.py` 9.59 and `leftovers.py` 9.84, and `telemetry_vocabulary.py`
has no score. The CodeScene item is closed.

2 January 2027, two review checks on the published head, both upheld. A root
that could not be inspected was reported as `missing`; `root_fault` now decides
with `lstat` and answers `uninspectable`, counted as `root_uninspectable`. The
refusal to sweep a selection whose inspection failed lived only in the CLI;
`cleanup_selected_roots` now takes the `RootSelection` and raises
`UninspectedSelectionError` before any walk, and the CLI asks the same question
before it takes the lock. Message and status are unchanged. The tests failed
first. The witness runs recorded above predate this change to `rust_cleanup/`.

2 January 2027, parked. Both checks were raised again against `c0dc24e4`, with
two wrong sentences from the plan assessment. Only the sentences are corrected:
`cleanup_scan_roots` takes no invocation lock, and the walk check uses `lstat`.

The two failed pre-merge checks, listed at 02:40:17Z on 2 January 2027:

- Unit Architecture: `cleanup_scan_roots` takes bare paths and cannot refuse an
  uninspected selection; the refusal's wording sits in the domain;
  `split_unsafe_defaults` is away from selection; and `withheld` is an optional
  count standing for two cases.
- Domain Architecture: telemetry counter names live in the domain module.

The plan assessment's verdict is that the change substantially delivers this
plan and does not complete it.

The eight points, with the decisions of 2 January 2027 on each. Only the sixth
is done.

- [ ] 1. `cleanup_scan_roots` stays public with bare paths: it is documented and
  callers may choose paths themselves. A `RootSelection` whose
  `inspection_failed` is set must not hand out its roots. One guarded accessor
  raises `UninspectedSelectionError`; accounting reads a separately named field
  that cannot be mistaken for it; `require_inspected` becomes that accessor or
  goes. Export `cleanup_selected_roots` from the package and `cleanup.py`, and
  name it first in the docstring and guides. Tests: reading the roots of a
  failed selection raises; the library entry refuses before any walk; a sound
  selection gives its roots; caller-supplied paths are swept as given. If a
  caller in the code makes this shape wrong, report before building another.
- [ ] 2. Move `FAULT_COUNTERS` and `fault_counts` to the telemetry vocabulary,
  names and exporter mapping unchanged. `RootFault` stays in the domain.
- [ ] 3. The domain error carries a typed cause and the CLI words it; message
  and exit status unchanged. Move `split_unsafe_defaults` to `roots.py`, within
  400 lines.
- [ ] 4. Make the selected and refused cases of `RootCoverage.withheld`
  explicit; output and event fields unchanged, pinned by the snapshots.
- [ ] 5. Test that `select_scan_roots` and `root_fault` leave contents, modes
  and modification times unchanged. Access times are not compared.
- [x] 6. Correct the two sentences: the sweep's shared lock and the walk check.
- [ ] 7. Run `cs delta origin/main HEAD` on the new head and record it here with
  the commit.
- [ ] 8. Repeat the installed-wheel and timer runs (five built-in roots,
  configured pair, empty list) on the final code head in a disposable home, and
  replace the pull request's note that they predate the change.

Next step: point 1, failing test first. Run one local review after points 1 to
6, then short gates and chosen tests. The head and range are read before the
full run and point 8.

1 January 2027: the desk approves the test-size overrun recorded above as an
exception to the 75-line tolerance.

## Scheduled-service qualification, 31 December 2026

A docstring-only change to `sweep_enrolment.py` followed this run, so the
runtime tree recorded below differed from that day's head in no executable
line. The branch was replayed onto later changes afterwards.

Decision: M2 and M3 waited for a disposable Podman environment before making a
new service claim. The issue asks for a disposable scheduled-service context,
so this run uses transient user units instead, as M1 did, with every unit's
`HOME` and XDG directory inside one new tree. No managed timer or installed
service was touched.

Source `d62770aa2ec0b8b4eaf457b57c99c1d4566646cb` with runtime Git tree
`aa11ca9155f06217cafb3bab959fb5717b5994bd` built a wheel with SHA-256
`fce4dce3d662611e8b774510d82b0567a2be112e3ad01647ae413c2ed688e535`. It was
installed into a new environment and run under systemd 258 with
`systemd-run --user --wait --collect` and `/usr/bin/env -i`. Before each dry
run a unit resolved the selection with the installed package and required every
root to lie inside the tree. Each dry run changed no file, and its output named
no path outside the tree. The real run followed.

| Declaration           | Origin    | Roots walked | Targets removed | Run          |
| --------------------- | --------- | ------------ | --------------- | ------------ |
| None, one root absent | `builtin` | 4            | 4               | `run_ea7cfc` |
| None                  | `builtin` | 5            | 5               | `run_fad2db` |
| Two roots             | `config`  | 2            | 2               | `run_0a0c15` |
| `roots = []`          | `config`  | 0            | 0               | `run_5fb098` |

With `~/worktrees` absent, the summary read `requested=5 effective=4 absent=1`,
the verbose preview named the root as missing, and no run created it.

No walk failed. A marked target outside the roots, an unmarked `target`
directory and an ordinary file under `scratch` survived every run. All twelve
units reported `LoadState` `not-found` afterwards. This establishes root scope
and removal in a transient unit, not any host's installed state.

## Timer witness, 1 January 2027

Source `2a6562f8e3bb7367551a4751cd9a093ed55e17b1` with runtime Git tree
`d70f724aedc0ab1363222d1e66532b199c46e5c2` built a wheel with SHA-256
`e66d16518a3d0ce75c595ea428dc078ed0bfd6ff0fbe66730ed449994671fbb4`. It was
installed into a new environment and run under systemd 258 with every unit's
`HOME` and XDG directory inside one new tree. Each real sweep,
`rust-cleanup --verbose` under `/usr/bin/env -i`, was started by a timer made
with `systemd-run --user --on-active=3s --timer-property=AccuracySec=100ms`.
Each service recorded its `TRIGGER_UNIT`, which named that timer, and exited 0.
The selection checks and dry runs before them ran with `--wait --collect`.

| Declaration           | Origin    | Roots walked | Targets removed | Run          |
| --------------------- | --------- | ------------ | --------------- | ------------ |
| None, one root absent | `builtin` | 4            | 4               | `run_5a5b29` |
| None                  | `builtin` | 5            | 5               | `run_73e2d3` |
| Two roots             | `config`  | 2            | 2               | `run_6dd15c` |
| `roots = []`          | `config`  | 0            | 0               | `run_7f890c` |

No walk failed, each dry run changed no file, and the controls survived. All
services and timers reported `LoadState` `not-found` afterwards. No managed
timer or installed service was touched.

### Repeated after the rebase

The branch was then replayed onto supervised lease custody and per-path
vanished-directory handling, so the witness was run again the same day at
`26bc2b35e11c480541affd4c4fe5500432382d20`, runtime Git tree
`e238aa1399f45f6f59efbc690a0c836f025affd8`, wheel SHA-256
`bd591b4baafd91eaee64e4b69e4c98de2cb9ce50472944aaf89d264c701e40fa`. The same
four declarations removed 4, 5, 2 and 0 targets in runs `run_4132b3`,
`run_5bd95c`, `run_857517` and `run_517111`. All four timers fired their
services, and every unit reported `LoadState` `not-found` afterwards.

### Repeated on the final base

The branch was replayed onto the finished changes for #158 and #159, and gained
the two vanished-directory scenarios. The witness was run again the same day at
`7811ac8422862f61ae61c1393041e6413e0cccaf`, runtime Git tree
`b7a927865ce6d7071a9ceef5d1b8be50f0a16861`, wheel SHA-256
`c7909dea80a92c39c649705386cea62936ed17359c4c7db0f9f36620f06ebf5f`. The same
four declarations removed 4, 5, 2 and 0 targets in runs `run_eb79e6`,
`run_ee1796`, `run_9d8e5c` and `run_ca156d`. No walk failed, and every unit
reported `LoadState` `not-found` afterwards.

### Repeated on merged main

The change for #158 was merged, with the fallback's reading of units
reorganized, and the branch was replayed onto it. The witness was run again the
same day at `e7bc7b2b3961feab632aec029bfb13e48974d0c8`, runtime Git tree
`6197a8e8aeca985d5a26f62e2f141f2404ced16e`, wheel SHA-256
`7c712807c86bf5b9fcbefcb857292f32d6dc7b9f9895db951715485cbb9cdac5`. The same
four declarations removed 4, 5, 2 and 0 targets in runs `run_bccaab`,
`run_138ee7`, `run_80f611` and `run_35366a`. No walk failed, and every unit
reported `LoadState` `not-found` afterwards. The access-time witness module,
`tests/test_atime_evidence.py`, passed its 20 tests at the same commit. No
other witness module exercises code this branch changes.

### Repeated after #159 merged

The branch was replayed onto `main` with the change for #159, and both
witnesses were run again the same day at
`777596cc8f1b2240bcc74658ff7a00a7c7ce66cd`, runtime Git tree
`0af0eecc7d2a9bc3441ded3af358c6634b041d3f`, wheel SHA-256
`0fa891c6b20f5b3660f6ffd4aec23685e470eb26ff570ce004dcb9833f896f04`. The four
timer declarations removed 4, 5, 2 and 0 targets in runs `run_7cd86d`,
`run_94c557`, `run_77b7ba` and `run_92e8c9`, and every unit reported `LoadState`
`not-found` afterwards. `tests/test_atime_evidence.py` passed its 20 tests.
