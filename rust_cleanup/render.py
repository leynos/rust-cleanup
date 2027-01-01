"""Human-readable rendering of one sweep's observations.

The sweep returns what it saw; this module is the only place that turns that
into operator-facing lines. Keeping it apart from :mod:`rust_cleanup.cli`
leaves the command line responsible for parsing, locking, and exit statuses,
and makes the rendered output straightforward to pin in snapshot contracts.

Every function here writes to standard output or standard error and returns
nothing. None of them decides whether something should be deleted.

A line that can hold a path passes through :func:`shown`: a print that fails on
a file name would lose every line after it.
"""

import logging
import sys
import typing as typ

if typ.TYPE_CHECKING:
    from rust_cleanup.diagnostics import CleanupOutcome, FilesystemDiagnostics
    from rust_cleanup.root_coverage import RootCoverage
    from rust_cleanup.roots import RootSelection
    from rust_cleanup.run import CleanupRun


def shown(value: object, stream: typ.IO[str]) -> str:
    r"""Return ``value`` as one line of text that ``stream`` can write.

    Unprintable characters, bytes that are not UTF-8 (lone surrogates in a file
    name), and characters the stream cannot encode become backslash escapes. A
    backslash is left alone, so that ordinary names print as before.

    Returns
    -------
    str
        The text for a person to read.

    Examples
    --------
    >>> shown("a\nb\udcff", sys.__stderr__)
    'a\\nb\\xff'
    """
    encoding = getattr(stream, "encoding", None) or "utf-8"
    return "".join(
        character
        if character.isprintable() and character.encode(encoding, "ignore")
        else character.encode("unicode_escape").decode().replace(r"\udc", r"\x")
        for character in str(value)
    )


class LineFormatter(logging.Formatter):
    """Keep a log message, which may name a path, on one writable line."""

    def __init__(self, stream: typ.IO[str]) -> None:
        """Format bare messages for ``stream``."""
        super().__init__("%(message)s")
        self._stream = stream

    def format(self, record: logging.LogRecord) -> str:
        """Return the record's text as :func:`shown` gives it.

        Returns
        -------
        str
            One line.
        """
        return shown(super().format(record), self._stream)


def summary_needed(run: CleanupRun, outcome: CleanupOutcome, *, verbose: bool) -> bool:
    """Return whether the sweep summary is worth printing.

    Parameters
    ----------
    run : CleanupRun
        Sweep options, read for the dry-run flag.
    outcome : CleanupOutcome
        Completed sweep result, read for the deleted count.
    verbose : bool
        Whether per-target detail was requested.

    Returns
    -------
    bool
        Whether verbose, dry-run, or deletion output applies.
    """
    if verbose or run.dry_run:
        return True
    return outcome.deleted > 0


def render_protected_targets(filesystem: FilesystemDiagnostics) -> None:
    """Name every preserved target, one per line.

    Parameters
    ----------
    filesystem : FilesystemDiagnostics
        Per-filesystem record whose protected targets are named.
    """
    for path in filesystem.protected_targets:
        print(shown(f"  Keeping (protected): {path}", sys.stdout))


def render_planned_deletions(filesystem: FilesystemDiagnostics) -> None:
    """Report the selected mode, the planned count, and each planned candidate.

    Parameters
    ----------
    filesystem : FilesystemDiagnostics
        Per-filesystem record whose dry-run plan is rendered.
    """
    mode = filesystem.selected_mode.value
    planned = filesystem.planned_deletions
    print(f"  Would clean (mode={mode}): {len(planned)} candidate(s)")
    for path in planned:
        print(shown(f"  Would delete (mode={mode}): {path}", sys.stdout))


def render_deletion_failures(filesystem: FilesystemDiagnostics) -> None:
    """Report every failed deletion on standard error.

    Parameters
    ----------
    filesystem : FilesystemDiagnostics
        Per-filesystem record whose deletion failures are rendered on stderr.
    """
    for failure in filesystem.deletion_failures:
        line = f"Error deleting {failure.path}: {failure.message}"
        print(shown(line, sys.stderr), file=sys.stderr)


def render_filesystem(
    filesystem: FilesystemDiagnostics, run: CleanupRun, *, verbose: bool
) -> None:
    """Render one filesystem's preserved and planned targets.

    Verbose mode names each protected target; dry-run mode reports the selected
    mode and every planned candidate whether or not verbose is set. Neither
    depends on the other, so the two blocks are rendered independently, and a
    failed deletion is reported whatever the mode.

    Parameters
    ----------
    filesystem : FilesystemDiagnostics
        Per-filesystem record to render.
    run : CleanupRun
        Sweep options, read for the dry-run flag.
    verbose : bool
        Whether per-target detail was requested.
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

    Parameters
    ----------
    run : CleanupRun
        Sweep options, read for the dry-run flag.
    outcome : CleanupOutcome
        Completed sweep result to render.
    verbose : bool
        Whether per-target detail was requested.
    """
    if verbose:
        render_omissions(outcome)
    for filesystem in outcome.filesystems:
        render_filesystem(filesystem, run, verbose=verbose)
    if summary_needed(run, outcome, verbose=verbose):
        action = "Would delete" if run.dry_run else "Deleted"
        print(f"{action} {outcome.deleted} of {outcome.scanned} target directories")
    render_leftovers(run, outcome)
    render_omission_summary(outcome, verbose=verbose)


def render_leftovers(run: CleanupRun, outcome: CleanupOutcome) -> None:
    """Report what stopped removals had left behind.

    Parameters
    ----------
    run : CleanupRun
        Sweep options, read for the dry-run flag.
    outcome : CleanupOutcome
        Completed sweep result.
    """
    action = "Would finish" if run.dry_run else "Finished"
    for path in outcome.leftovers.removed:
        print(shown(f"{action} a stopped removal: {path}", sys.stdout))
    for failure in outcome.leftovers.failures:
        line = f"Error deleting {failure.path}: {failure.message}"
        print(shown(line, sys.stderr), file=sys.stderr)


def render_omissions(outcome: CleanupOutcome) -> None:
    """Name each candidate discovery declined, with its fixed reason.

    Parameters
    ----------
    outcome : CleanupOutcome
        Completed sweep result whose omissions are named.
    """
    for omission in outcome.omissions:
        line = f"  Not a target ({omission.reason}): {omission.path}"
        print(shown(line, sys.stdout))


def render_omission_summary(outcome: CleanupOutcome, *, verbose: bool) -> None:
    """Explain an empty scan when discovery declined what it found.

    An empty result has two very different meanings: the roots held no build
    output, or the scan refused every candidate it saw. Without this line an
    operator cannot tell a correct quiet run from a discovery rule that has
    stopped matching, which is exactly the failure that hid this issue.

    Parameters
    ----------
    outcome : CleanupOutcome
        Completed sweep result to summarize.
    verbose : bool
        Whether per-target detail was requested; the hint is withheld then.
    """
    if outcome.scanned or not outcome.omitted:
        return
    hint = "" if verbose else "; rerun with --verbose to list them"
    print(
        f"rust-cleanup: no target directories found in {len(outcome.roots)} "
        f"scan root(s); {outcome.omitted} candidate(s) were not treated as "
        f"build output{hint}"
    )


def render_root_selection(coverage: RootCoverage) -> None:
    """Show the pre-lock scope, including withheld roots on explicit refusal.

    Parameters
    ----------
    coverage : RootCoverage
        Counts and origin determined by selection before any root is walked.

    Examples
    --------
    For an empty configured list, ``render_root_selection(coverage)`` reports
    ``origin=config requested=0 effective=0`` on standard error.
    """
    detail = (
        f"deduplicated={coverage.deduplicated}"
        if coverage.withheld is None
        else f"withheld={coverage.withheld}"
    )
    print(
        f"Scan roots origin={coverage.origin} requested={coverage.requested} "
        f"effective={coverage.effective} absent={coverage.absent} "
        f"invalid={coverage.invalid} {detail}",
        file=sys.stderr,
    )


def render_root_walks(outcome: CleanupOutcome) -> None:
    """Show observed walks, for example zero for a lone holding directory.

    Parameters
    ----------
    outcome : CleanupOutcome
        The completed sweep, including successful and failed root walks.

    Examples
    --------
    For a lone holding directory, ``render_root_walks(outcome)`` reports
    ``Scan roots scanned=0 failed=0`` on standard error.
    """
    print(
        f"Scan roots scanned={outcome.scanned_roots} failed={outcome.failed_roots}",
        file=sys.stderr,
    )
    for root, fault in outcome.root_faults:
        line = f"Warning: scan root {root} was not completely walked ({fault})"
        print(shown(line, sys.stderr), file=sys.stderr)


def render_skipped_roots(selection: RootSelection, *, verbose: bool) -> None:
    """Report each root the selection declined, one per line, on stderr.

    A built-in default the host does not have is withheld unless ``--verbose``
    is set. The timer runs every five minutes, so reporting an absence the
    operator never chose would fill the journal with a warning about a
    directory that was simply never created. A configured root is the
    operator's own instruction, and an explicit one has already failed the
    invocation, so every other skip is reported on every run.

    Parameters
    ----------
    selection : RootSelection
        Root selection whose skipped roots are reported on stderr.
    verbose : bool
        Whether absent built-in defaults should also be reported.
    """
    for skipped in selection.skipped:
        if skipped.is_absent_default and not verbose:
            continue
        line = f"rust-cleanup: skipping scan root {skipped.path} ({skipped.reason})"
        print(shown(line, sys.stderr), file=sys.stderr)
