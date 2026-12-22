"""Append one line to the journal of runs that went ahead without a lease.

The line is ``<time> kind=refused pid=<pid> class=<class> detail=<reason>``.
The PID is the workload's too, because the launcher execs it.
"""

import os
import stat
import typing as typ

from rust_cleanup.lease_workload import say

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import datetime as dt
    from pathlib import Path

    from rust_cleanup.lease_refusal import RefusalClass

# The reason is Cargo configuration text in places, so it is kept to one short
# printable line.
_DETAIL_LIMIT = 200
_PRINTABLE = range(0x20, 0x7F)


def record_unleased(
    journal: Path,
    refusal: RefusalClass,
    reason: str,
    *,
    now: cabc.Callable[[], dt.datetime],
) -> None:
    r"""Append one line naming a refusal the workload is about to run past.

    A journal that cannot be written in full is reported on standard error and
    does not stop the workload.

    Parameters
    ----------
    journal : pathlib.Path
        File to append to; missing parent directories are created.
    refusal : RefusalClass
        Class the launcher would have refused in.
    reason : str
        Human-readable reason, reduced to one bounded printable line.
    now : collections.abc.Callable[[], datetime.datetime]
        Clock returning the current time in UTC.

    Examples
    --------
    >>> import datetime, pathlib, tempfile
    >>> from rust_cleanup.lease_refusal import RefusalClass
    >>> clock = lambda: datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.UTC)
    >>> with tempfile.TemporaryDirectory() as directory:
    ...     journal = pathlib.Path(directory) / "unleased.log"
    ...     record_unleased(journal, RefusalClass.UNRESOLVED, "two\nlines", now=clock)
    ...     line = journal.read_text().split()
    >>> line[0], line[3], line[4:]
    ('2026-01-02T03:04:05Z', 'class=unresolved', ['detail=two', 'lines'])
    """
    detail = bytes(
        byte if byte in _PRINTABLE else 0x20
        for byte in reason.encode("utf-8", "replace")
    )[:_DETAIL_LIMIT]
    head = (
        f"{now():%Y-%m-%dT%H:%M:%SZ} kind=refused "
        f"pid={os.getpid()} class={refusal.value} detail="
    ).encode("ascii")
    try:
        _append(journal, head + detail + b"\n")
    except OSError:
        say(f"could not record this run in {journal}")


def _append(journal: Path, line: bytes) -> None:
    """Append ``line`` to a regular file, never blocking on anything else.

    Raises
    ------
    OSError
        If the file cannot be opened, is not a regular file, or takes only
        part of the line.
    """
    journal.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(
        journal,
        os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
        0o600,
    )
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            msg = "the journal is not a regular file"
            raise OSError(msg)
        if os.write(descriptor, line) != len(line):
            msg = "the journal line was only partly written"
            raise OSError(msg)
    finally:
        os.close(descriptor)
