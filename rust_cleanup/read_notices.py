"""Gather what the fallback's reads and Git queries could not do (design §11.7).

The sweep owns one :class:`ReadNotices`, hands each candidate's survey a view
of it, and reports the counts as bounded events. Events carry no path: the
targets whose records needed a plain open are kept here, for the report of
evidence that roadmap task 2.2.2 makes.
"""

import collections
import errno
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.observability import EventPort


class TargetNotices(typ.Protocol):
    """What the survey of one candidate reports."""

    def atime_refused(self) -> None:
        """Note that a record could only be opened in a way that renews it."""

    def open_failed(self, code: int, /) -> None:
        """Note that a record could not be opened or read.

        Parameters
        ----------
        code : int
            The ``errno`` of the failure.
        """

    def git_failed(self, error: str, /) -> None:
        """Note that Git could not be asked about the candidate.

        Parameters
        ----------
        error : str
            The failure, as a lower-case ``errno`` or exception name.
        """


class _Discard:
    """Keep nothing, for a survey that gathers no age evidence."""

    def atime_refused(self) -> None:
        """Keep nothing."""

    def open_failed(self, _code: int, /) -> None:
        """Keep nothing."""

    def git_failed(self, _error: str, /) -> None:
        """Keep nothing."""


DISCARD: TargetNotices = _Discard()


def error_name(code: int | None) -> str:
    """Give the stable name of an ``errno`` as telemetry writes it.

    Parameters
    ----------
    code : int | None
        The ``errno``, if the failure had one.

    Returns
    -------
    str
        The lower-case symbolic name, or ``unknown``.

    Examples
    --------
    >>> error_name(13), error_name(None)
    ('eacces', 'unknown')
    """
    return errno.errorcode.get(code or 0, "unknown").lower()


class ReadNotices:
    """Count the notices of every candidate's survey in one sweep.

    Examples
    --------
    >>> from pathlib import Path
    >>> notices = ReadNotices()
    >>> notices.for_target(Path("target")).atime_refused()
    >>> sorted(notices.refused_targets)
    [PosixPath('target')]
    """

    def __init__(self) -> None:
        """Start with nothing noticed."""
        self.refused_targets: set[Path] = set()
        self._counts: collections.Counter[tuple[str, str, str]] = collections.Counter()

    def for_target(self, target: Path) -> TargetNotices:
        """Give the view one candidate's survey reports to.

        Parameters
        ----------
        target : pathlib.Path
            The candidate.

        Returns
        -------
        TargetNotices
            A view that counts here, under the candidate.

        Examples
        --------
        >>> from pathlib import Path
        >>> ReadNotices().for_target(Path("target")).open_failed(13)
        """
        return _ForTarget(self.refused_targets, self._counts, target)

    def publish(self, events: EventPort, *, correlation: str, dry_run: bool) -> None:
        """Emit one event for each kind of notice, with how often it happened.

        Parameters
        ----------
        events : EventPort
            Where the events go.
        correlation : str
            The run's token.
        dry_run : bool
            Whether the sweep plans rather than deletes.

        Examples
        --------
        >>> from rust_cleanup.observability import EventEmitter
        >>> ReadNotices().publish(EventEmitter(), correlation="run_1", dry_run=True)
        """
        for (operation, outcome, error), count in sorted(self._counts.items()):
            events.emit(
                operation,
                "finish",
                outcome=outcome,
                error=error,
                count=count,
                dry_run=dry_run,
                correlation=correlation,
            )


class _ForTarget(typ.NamedTuple):
    """One candidate's view of the sweep's notices."""

    refused: set[Path]
    counts: collections.Counter[tuple[str, str, str]]
    target: Path

    def atime_refused(self) -> None:
        """Count a refused flag and keep the candidate."""
        self.refused.add(self.target)
        self.counts["evidence_read", "refused", error_name(errno.EPERM)] += 1

    def open_failed(self, code: int, /) -> None:
        """Count a record that stayed unread."""
        self.counts["evidence_read", "failed", error_name(code)] += 1

    def git_failed(self, error: str, /) -> None:
        """Count a Git query that gave no answer."""
        self.counts["git_query", "failed", error] += 1
