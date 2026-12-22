"""Start a workload without a lease after a refusal, when the caller asks.

A wrapper in front of every build must not stop one, so with
``--unleased-on-refusal`` the launcher records the refusal and runs the
workload anyway. "Unleased" means the cleaner cannot be relied on to see the
lease, not that the cleaner is ignored: every lock file that can still be
reached for the trees the workload would write is taken shared, waiting for a
cleaner that holds it, and kept by the workload. That covers a registry whose
version marker another release wrote, and output settings that moved while the
launcher waited. A tree that cannot be named at all has no lock to wait for.
"""

import datetime as dt
import fcntl
import os
import stat
import typing as typ

from rust_cleanup.cargo_dirs import build_lease_units
from rust_cleanup.errors import CleanupError
from rust_cleanup.lease_identity import canonical_path, reclaim_unit
from rust_cleanup.lease_lock import close_all, flock_descriptor
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.lease_workload import say
from rust_cleanup.private_directory import open_private_directory
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.lease_refusal import RefusalClass

# The reason is Cargo configuration text in places, so it is kept to one short
# printable line.
_DETAIL_LIMIT = 200
_PRINTABLE = range(0x20, 0x7F)


class Workload(typ.NamedTuple):
    """What decides the directories a workload would write.

    Attributes
    ----------
    command : collections.abc.Sequence[str]
        Workload command words.
    environment : collections.abc.Mapping[str, str]
        Environment the workload will run with.
    cwd : pathlib.Path
        Directory the workload will run in.
    """

    command: cabc.Sequence[str]
    environment: cabc.Mapping[str, str]
    cwd: Path


def hold_reachable_locks(
    directory: Path, workload: Workload, *, wait: bool
) -> tuple[LeaseStatus, list[int]]:
    """Take a shared lock on every lock file the workload's trees can reach.

    Unlike the registry's own acquisition this does not require the version
    marker to match and skips, rather than fails on, a unit it cannot lock: a
    cleaner that uses the same registry cannot lock that unit either.

    Parameters
    ----------
    directory : pathlib.Path
        Registry directory holding the lock files.
    workload : Workload
        Workload the output directories are resolved from.
    wait : bool
        Whether to wait for an exclusive holder.

    Returns
    -------
    tuple[LeaseStatus, list[int]]
        ``ACQUIRED`` with the held descriptors, which may be none, or ``BUSY``
        with none when a non-waiting caller met an exclusive holder. An
        interrupted wait closes what was held and lets the exception escape.

    Examples
    --------
    A command whose output directories cannot be named holds nothing:

    >>> import pathlib
    >>> workload = Workload(
    ...     ["cargo", "build", "--config", "a=b"], {}, pathlib.Path("/")
    ... )
    >>> hold_reachable_locks(pathlib.Path("/nonexistent"), workload, wait=False)
    (<LeaseStatus.ACQUIRED: 1>, [])
    """
    targets = _lock_targets(workload)
    directory_fd = open_private_directory(directory) if targets else None
    if directory_fd is None:
        return LeaseStatus.ACQUIRED, []
    held: list[int] = []
    try:
        for target in targets:
            descriptor = LeaseRegistry.open_lock(target, directory_fd)
            if descriptor is None:
                continue
            held.append(descriptor)
            status = flock_descriptor(descriptor, fcntl.LOCK_SH, wait=wait)
            if status is LeaseStatus.BUSY:
                close_all(held)
                return status, []
            if status is not LeaseStatus.ACQUIRED:
                os.close(held.pop())
    except BaseException:
        close_all(held)
        raise
    finally:
        os.close(directory_fd)
    return LeaseStatus.ACQUIRED, held


def _lock_targets(workload: Workload) -> tuple[Path, ...]:
    """Return the paths whose locks cover the workload.

    Returns
    -------
    tuple[pathlib.Path, ...]
        The paths, or none when the output directories cannot be named.
    """
    try:
        units = build_lease_units(workload.cwd, workload.command, workload.environment)
        return tuple(
            dict.fromkeys(
                path
                for unit in units
                for path in (reclaim_unit(unit), canonical_path(unit))
            )
        )
    except CleanupError:
        return ()


def record_unleased(journal: Path, refusal: RefusalClass, reason: str) -> None:
    r"""Append one line naming a refusal the workload is about to run past.

    The line is ``<time> kind=refused pid=<pid> class=<class> detail=<reason>``.
    The PID is the workload's too, because the launcher execs it. A journal
    that cannot be written is reported on standard error and does not stop the
    workload.

    Parameters
    ----------
    journal : pathlib.Path
        File to append to; missing parent directories are created.
    refusal : RefusalClass
        Class the launcher would have refused in.
    reason : str
        Human-readable reason, reduced to one bounded printable line.

    Examples
    --------
    >>> import pathlib, tempfile
    >>> from rust_cleanup.lease_refusal import RefusalClass
    >>> with tempfile.TemporaryDirectory() as directory:
    ...     journal = pathlib.Path(directory) / "unleased.log"
    ...     record_unleased(journal, RefusalClass.UNRESOLVED, "two\nlines")
    ...     journal.read_text().split(" ", 1)[1].split(" ", 2)[2]
    'class=unresolved detail=two lines\n'
    """
    detail = bytes(
        byte if byte in _PRINTABLE else 0x20
        for byte in reason.encode("utf-8", "replace")
    )[:_DETAIL_LIMIT]
    line = (
        f"{dt.datetime.now(dt.UTC):%Y-%m-%dT%H:%M:%SZ} kind=refused "
        f"pid={os.getpid()} class={refusal.value} detail="
    ).encode("ascii") + detail
    try:
        _append(journal, line + b"\n")
    except OSError:
        say(f"could not record this run in {journal}")


def _append(journal: Path, line: bytes) -> None:
    """Append ``line`` to a regular file, never blocking on anything else.

    Raises
    ------
    OSError
        If the file cannot be opened or written, or is not a regular file.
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
        os.write(descriptor, line)
    finally:
        os.close(descriptor)


def announce(refusal: RefusalClass, message: str) -> None:
    """Say on standard error why the workload is about to run unleased.

    Parameters
    ----------
    refusal : RefusalClass
        Class the launcher would have refused in.
    message : str
        Human-readable reason.

    Examples
    --------
    >>> from rust_cleanup.lease_refusal import RefusalClass
    >>> announce(RefusalClass.UNRESOLVED, "no manifest")
    """
    say(message)
    say(f"starting the workload without a lease ({refusal.value})")
