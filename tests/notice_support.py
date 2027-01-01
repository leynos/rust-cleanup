"""A scripted kernel for record reads, and the events a sweep emitted."""

import os
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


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
