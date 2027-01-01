"""Script how a record can be opened, and keep the events a sweep emits.

A test chooses whether an open with ``O_NOATIME``, and the plain open that may
follow it, succeeds or fails with a given ``errno``, without patching
``os.open``. :func:`inject_opener` puts such an opener underneath
:func:`rust_cleanup.bounded_reads.open_without_renewal`, so the reader's own
retry rule still runs. :class:`KeptEvents` records the telemetry that
:class:`rust_cleanup.read_notices.ReadNotices` publishes at the end of a sweep.

``test_read_notices.py``, ``test_fallback_survey.py``,
``test_fallback_noatime.py`` and ``test_metrics_sweep.py`` use these helpers.
"""

import os
import typing as typ

from rust_cleanup import bounded_reads

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    import pytest


def inject_opener(
    monkeypatch: pytest.MonkeyPatch, opener: cabc.Callable[[Path, int], int]
) -> None:
    """Have every record be opened with ``opener``, below the reader's rules."""
    opening = bounded_reads.open_without_renewal

    def opened(path: Path, _opener: object) -> tuple[int | OSError, bool]:
        """Open by the real rule, through the scripted system call.

        Returns
        -------
        tuple[int | OSError, bool]
            As :func:`~rust_cleanup.bounded_reads.open_without_renewal` gives.
        """
        return opening(path, opener)

    monkeypatch.setattr(bounded_reads, "open_without_renewal", opened)


def scripted_opener(
    refusal: int | None, then: int | None = None
) -> cabc.Callable[[Path, int], int]:
    """Make an opener that refuses the flag, and may refuse the retry too.

    Parameters
    ----------
    refusal : int | None
        The ``errno`` for a request with ``O_NOATIME``, or ``None`` to allow it.
    then : int | None, default=None
        The ``errno`` for a request without it, or ``None`` to allow it.

    Returns
    -------
    collections.abc.Callable[[pathlib.Path, int], int]
        The opener.
    """

    def opening(path: Path, flags: int) -> int:
        """Fail as asked, or open.

        Returns
        -------
        int
            The descriptor.

        Raises
        ------
        OSError
            As the case says.
        """
        code = refusal if flags & os.O_NOATIME else then
        if code is not None:
            raise OSError(code, os.strerror(code))
        return os.open(path, flags)

    return opening


class KeptEvents:
    """Keep each event a sweep emits."""

    def __init__(self) -> None:
        """Start with none."""
        self.seen: list[tuple[str, dict[str, object]]] = []

    def emit(self, operation: str, _lifecycle: str, /, **fields: object) -> None:
        """Keep one."""
        self.seen.append((operation, fields))

    def evidence_reads(self) -> list[tuple[object, ...]]:
        """List what the sweep said of records it could not read as asked.

        Returns
        -------
        list[tuple[object, ...]]
            Each event's outcome, error, and count.
        """
        return [
            (fields["outcome"], fields["error"], fields["count"])
            for operation, fields in self.seen
            if operation == "evidence_read"
        ]
