# Stabilize baseline helper checks (1.2.2)

## Purpose and conformance

Review repair for #117 on main, starting at `32599245`. Preserve the two
generated baseline checks and the real console entry point. Give child process
tests deterministic host observations through the existing `CleanupRun` ports.
The baseline remains the one in design section 9.1.

## Constraints and risks

A command-line or configuration switch to disable process protection would be
unsafe. Expose neither. Limit injection to explicit Python arguments, keep the
default adapters and leave the invocation lock, discovery, deletion and
reporting real. Keep tests of the installed script without injection. No
dependency changes or new host abstraction.

## Work and verification

- [x] Reproduce the host dependence. During #120 qualification the command
  reported an active build in a disposable tree. The #117 fixed host passed all
  13 affected cases on that same checkout.
- [x] Replace global adapter assignments with explicit port injection.
  Pass the chosen ports into the same run as the parsed configuration, events
  and correlation. Test both injected and default calls. Passing a usage getter
  into the old command must fail before the repair.
- [x] Run the CLI and generated helper tests, then formatting, types,
  lint, tests, audit, Markdown and Nixie. Inspect the CodeScene delta.

## Decision log and recovery

The Unit Architecture review found that changing class methods affects
unrelated calls in the same process. Use invocation-local arguments. An empty
process observation is allowed only in a disposable fixture. A default call
must retain real inspection. Revert this repair if the default route changes.
Report any unsupported host checks separately.

## Outcomes

The old entry point failed all three leftover cases with the new usage
argument. The repaired focused suite passed 49 tests with one host skip. A
separate regression checks injection followed by a default command.

The initial repair passed 1,988 tests with 542 skipped. Hosted validation then
reported ten spelling errors in untouched identifiers and titles. The
spelling-only prerequisite in #128 reproduced those errors on main with the
pinned offline dictionary. The branch then integrated that prerequisite and
main's generated sweeps.

## Review follow-up on 28 December 2026

The integration at `684f9b4a` passed 2,016 tests with 542 skipped. Against the
new base `555e8226`, CodeScene flagged both generated unit builders. Keep the
share and removal fixtures independent. A share check records bytes and run
markers, while a removal check records names and private directories. Neither
may call the helper under test to classify its expected result.

- [x] Separate the link setup and output writes in the share fixture. Separate
  file creation from ownership accounting in the removal fixture. Preserve both
  strategies, example budgets and assertions.
- [x] Compare the prior and revised fixtures on both layouts, including links,
  nested targets, empty outputs and overlapping roots. Check the recorded
  answers, file bytes, directory names and link destinations.
- [x] Repeat all local gates and check both files for new CodeScene issues.

The differential checks agreed in 224 share cases and 192 removal cases,
including the hard-link groups. Formatting, types, lint, audit, Markdown,
spelling and Nixie passed. Two workers passed 2,016 tests with five snapshots
and 542 skips. Both property files scored 10.00. The CodeScene comparison
against `555e8226` checked all nine eligible files and found no new issues.
These checks used disposable synthetic files and did not invoke Cargo.

## Review follow-up on 31 December 2026

The architecture review found that `_dispatch` took a `CleanupRun` template and
so received the event port twice. It now takes the two host ports by name, as
`_HostPorts`, and builds the run itself. `_run_cleanup` takes the event port as
an argument, gives it to the run, and reads the correlation from that run. The
users' guide now documents both `main` arguments. Behaviour is unchanged.
