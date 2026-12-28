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
pinned offline dictionary. Integrate that prerequisite and main's generated
sweeps, and repeat the full gates before retargeting this branch.
