"""Human-readable rendering of one sweep's observations.

The sweep returns what it saw; this module is the only place that turns that
into operator-facing lines. Keeping it apart from :mod:`rust_cleanup.cli`
leaves the command line responsible for parsing, locking, and exit statuses,
and makes the rendered output straightforward to pin in snapshot contracts.

Every function here writes to standard output or standard error and returns
nothing. None of them decides whether something should be deleted.
"""

import sys
import typing as typ

if typ.TYPE_CHECKING:
    from rust_cleanup.diagnostics import CleanupOutcome, FilesystemDiagnostics
    from rust_cleanup.roots import RootSelection
    from rust_cleanup.run import CleanupRun


def summary_needed(run: CleanupRun, outcome: CleanupOutcome, *, verbose: bool) -> bool:
    """Return whether the sweep summary is worth printing.

    Returns
    -------
    bool
        Whether verbose, dry-run, or deletion output applies.
    """
    if verbose or run.dry_run:
        return True
    return outcome.deleted > 0


def render_protected_targets(filesystem: FilesystemDiagnostics) -> None:
    """Name every preserved target, one per line."""
    for path in filesystem.protected_targets:
        print(f"  Keeping (protected): {path}")


def render_planned_deletions(filesystem: FilesystemDiagnostics) -> None:
    """Report the selected mode, the planned count, and each planned candidate."""
    mode = filesystem.selected_mode.value
    planned = filesystem.planned_deletions
    print(f"  Would clean (mode={mode}): {len(planned)} candidate(s)")
    for path in planned:
        print(f"  Would delete (mode={mode}): {path}")


def render_deletion_failures(filesystem: FilesystemDiagnostics) -> None:
    """Report every failed deletion on standard error."""
    for failure in filesystem.deletion_failures:
        print(f"Error deleting {failure.path}: {failure.message}", file=sys.stderr)


def render_filesystem(
    filesystem: FilesystemDiagnostics, run: CleanupRun, *, verbose: bool
) -> None:
    """Render one filesystem's preserved and planned targets.

    Verbose mode names each protected target; dry-run mode reports the selected
    mode and every planned candidate whether or not verbose is set. Neither
    depends on the other, so the two blocks are rendered independently, and a
    failed deletion is reported whatever the mode.
    """
    if verbose:
        render_protected_targets(filesystem)
    if run.dry_run:
        render_planned_deletions(filesystem)
    render_deletion_failures(filesystem)


def render_outcome(run: CleanupRun, outcome: CleanupOutcome, *, verbose: bool) -> None:
    """Render everything the sweep observed and summarize the run.

    Successful deletions stay an aggregate count: a real run names each
    protected target under ``--verbose`` but never each deleted one. The
    omission notice is deliberately rendered outside the summary guard, because
    the case it explains - a quiet run that found nothing - is the case where
    that guard suppresses output.
    """
    if verbose:
        render_omissions(outcome)
    for filesystem in outcome.filesystems:
        render_filesystem(filesystem, run, verbose=verbose)
    if summary_needed(run, outcome, verbose=verbose):
        action = "Would delete" if run.dry_run else "Deleted"
        print(f"{action} {outcome.deleted} of {outcome.scanned} target directories")
    render_omission_summary(outcome, verbose=verbose)


def render_omissions(outcome: CleanupOutcome) -> None:
    """Name each candidate discovery declined, with its fixed reason."""
    for omission in outcome.omissions:
        print(f"  Not a target ({omission.reason}): {omission.path}")


def render_omission_summary(outcome: CleanupOutcome, *, verbose: bool) -> None:
    """Explain an empty scan when discovery declined what it found.

    An empty result has two very different meanings: the roots held no build
    output, or the scan refused every candidate it saw. Without this line an
    operator cannot tell a correct quiet run from a discovery rule that has
    stopped matching, which is exactly the failure that hid this issue.
    """
    if outcome.scanned or not outcome.omitted:
        return
    hint = "" if verbose else "; rerun with --verbose to list them"
    print(
        f"rust-cleanup: no target directories found in {len(outcome.roots)} "
        f"scan root(s); {outcome.omitted} candidate(s) were not treated as "
        f"build output{hint}"
    )


def render_skipped_roots(selection: RootSelection, *, verbose: bool) -> None:
    """Report each root the selection declined, one per line, on stderr.

    A built-in default the host does not have is withheld unless ``--verbose``
    is set. The timer runs every five minutes, so reporting an absence the
    operator never chose would fill the journal with a warning about a
    directory that was simply never created. A configured root is the
    operator's own instruction, and an explicit one has already failed the
    invocation, so every other skip is reported on every run.
    """
    for skipped in selection.skipped:
        if skipped.is_absent_default and not verbose:
            continue
        print(
            f"rust-cleanup: skipping scan root {skipped.path} ({skipped.reason})",
            file=sys.stderr,
        )
