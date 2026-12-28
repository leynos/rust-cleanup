# Migrating from the generated package

This guide describes the change from the generated greeting package on `main`
to the imported `rust-cleanup` tool. The project version remains `0.1.0`; the
change replaces the scaffold before the first release, so there is no earlier
released behaviour to preserve.

## Removed API

The generated package exported `hello()`, `PACKAGE_NAME`, and the `rust` module
attribute. All three are removed from `rust_cleanup`. The package now exports
the cleanup API instead, including `main`, `advisory_lock`,
`cleanup_scan_roots`, `CleanupRun`, and `CleanupOutcome`. The
[users' guide](users-guide.md) documents the new surface. `build_parser` is
removed from `rust_cleanup.cli` and `rust_cleanup.cleanup` with no replacement,
because Cyclopts has no parser object to return.

## New command

The package installs a `rust-cleanup` console script. It reads an optional XDG
configuration file, accepts command-line overrides, and returns documented exit
statuses for configuration errors, failed runs, and unresolved pressure. See the
[users' guide](users-guide.md) for installation, configuration, and operation.

## Command-line grammar

Cyclopts now parses the `rust-cleanup` command line
([ADR 005](adr-005-cyclopts-cleaner-command-line.md)). Anyone who scripted an
earlier build should note that options must be spelled in full (`--dry` is no
longer an abbreviation), `--dry-run=false` and `--verbose=false` are accepted
as explicit booleans, paths may appear after options, and the help layout and
usage-error wording changed. Exit statuses are unchanged.

## Default scan roots

With no positional roots or configured list, the command now looks under
`~/.lody/repos`, `~/Projects`, `~/scratch`, `~/worktrees` and `~/work`. It
skips absent defaults and reports their count. Before upgrading, preview the
expanded fallback with the candidate's `rust-cleanup --dry-run`. Read both
`Scan roots` lines on standard error to compare selection and actual walks. To
keep the earlier scope, set `roots = ["~/.lody/repos", "~/Projects"]` under
`[scan]`. See [Choose scan roots](users-guide.md#choose-scan-roots).

## Behaviour change

The tool removes whole Cargo target directories that carry positive evidence
and are older than the selected retention cutoff. It does not prune fingerprint
groups or individual artefacts; that work is proposed in the
[technical design](design-doc.md#11-proposed-combined-target-and-artefact-cleanup)
and is not available in this release.

A removal now
[first renames entries into a holding directory](users-guide.md#stopped-removals)
inside the target. If it stops partway,
[a later sweep finishes it](users-guide.md#stopped-removals). A target with
something [mounted inside it is kept](users-guide.md#mounted-directories).

## Artefact settings, the `d` unit, and stricter validation

A `[cleanup.artefacts]` table and three options are accepted and checked. No
artefact is removed yet; a dry run previews what they select: see
[Artefact settings](users-guide.md#artefact-settings). Durations also take `d`,
for days. A duration too large to convert, and an integer too long to read in
the configuration file, are now configuration errors: see
[Configure retention and pressure](users-guide.md#configure-retention-and-pressure).

## Process-lifetime build-tree leases

The same unreleased `0.1.0` version also adds the `rust-cleanup-lease` console
script. Managed builds must run beneath it so the cleaner can see their shared
lease; a build whose output directories cannot be resolved is refused before it
starts. The launcher and cleaner share one registry and receipt tree under
`$XDG_STATE_HOME/rust-cleanup/`.

Cleanup now preserves a tree while a managed build holds its lease or while the
lease answer is unknown, and pressure modes never bypass that decision. Cargo
aliases and opaque wrappers that could redirect output are refused. Launcher
and cleaner must run as the same user with the same `HOME` and
`XDG_STATE_HOME`. The
[users' guide](users-guide.md#coordinate-builds-with-process-lifetime-leases)
documents the command, receipts, and rollout.

## Discovery query failure reporting

The same unreleased `0.1.0` version removes the `find_target_dirs` helper,
which returned a list of paths and so discarded the scan's failure count.
Importing the name from `rust_cleanup`, `rust_cleanup.cleanup`, or
`rust_cleanup.discovery` now fails, and callers use `scan_target_dirs` and check
`scan.complete` before relying on `scan.targets`. The
[users' guide](users-guide.md#migrating-from-find_target_dirs) gives the
replacement and the errors raised by the removed import paths.
