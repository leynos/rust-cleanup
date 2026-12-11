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
[users' guide](users-guide.md) documents the new surface.

## New command

The package installs a `rust-cleanup` console script. It reads an optional XDG
configuration file, accepts command-line overrides, and returns documented exit
statuses for configuration errors, failed runs, and unresolved pressure. See the
[users' guide](users-guide.md) for installation, configuration, and operation.

## Behaviour change

The tool removes whole Cargo target directories that carry positive evidence
and are older than the selected retention cutoff. It does not prune fingerprint
groups or individual artefacts; that work is proposed in the
[technical design](design-doc.md#11-proposed-combined-target-and-artefact-cleanup)
and is not available in this release.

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
