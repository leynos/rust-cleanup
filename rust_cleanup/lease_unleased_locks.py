"""Decide which locks an unleased start must hold before it may go ahead.

One rule governs every case: **a lock is skipped only when no cleaner could be
holding it.** Otherwise the start waits for the holder or is refused.

The cleaner takes a lock only on a regular file it owns, inside a registry
directory it owns beneath ancestors no other account can rename. So an entry
that fails those tests, or a file that does not exist and cannot be made,
cannot be held. Anything that says something about this process or leaves the
question open - no descriptors, no lock records, an I/O error, any errno not
listed here - refuses.

No ``flock`` failure but contention rules out a holder. A seccomp filter can
make this process's call report ``ENOSYS`` or ``EOPNOTSUPP`` while a cleaner
outside the filter holds the lock, so those refuse too.

This does not require the registry's version marker to match, so a cleaner from
another release is still waited for.
"""

import contextlib
import errno
import fcntl
import os
import stat
import typing as typ

from rust_cleanup.lease_lock import close_all
from rust_cleanup.lease_lock_targets import (
    UnsafeStartError,
    Workload,
    lock_targets,
)
from rust_cleanup.lease_registry import LOCK_SUFFIX
from rust_cleanup.lease_sidecar import digest
from rust_cleanup.private_directory import (
    ancestors_are_trusted,
    open_private_directory,
)
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

# Creating or writing the file is denied by the filesystem or its permissions.
_CANNOT_WRITE = frozenset({
    errno.ENOSPC,
    errno.EDQUOT,
    errno.EROFS,
    errno.EACCES,
    errno.EPERM,
})
_MAX_ROUNDS = 4
_OPEN_FLAGS = os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


class HeldLocks(typ.NamedTuple):
    """What an unleased start holds, and what it could not.

    Attributes
    ----------
    status : LeaseStatus
        ``ACQUIRED`` when the workload may start, ``BUSY`` when a non-waiting
        caller met a holder, and ``UNKNOWN`` when a lock that a cleaner may
        hold could not be taken.
    descriptors : tuple[int, ...]
        Held lock descriptors; empty unless ``ACQUIRED``.
    skipped : tuple[str, ...]
        One line for each lock passed over because no cleaner could hold it.
    reason : str
        Why the status is ``UNKNOWN``; otherwise empty.
    """

    status: LeaseStatus
    descriptors: tuple[int, ...] = ()
    skipped: tuple[str, ...] = ()
    reason: str = ""


class _BusyError(Exception):
    """A non-waiting caller met an exclusive holder."""


def hold_reachable_locks(
    directory: Path, workload: Workload, *, wait: bool
) -> HeldLocks:
    """Take a shared lock on every lock file the workload's trees can reach.

    The output directories are resolved again after the locks are taken,
    because Cargo's settings can change during a wait, until the held set
    covers the current one. The number of rounds is bounded.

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
    HeldLocks
        The outcome. An interrupted wait closes what was held and lets the
        exception escape.

    Examples
    --------
    A command whose output directories cannot be named holds nothing:

    ``a=b`` is neither a file nor TOML, so it cannot be decided, and ``/``
    holds no manifest:

    >>> from pathlib import Path
    >>> workload = Workload(
    ...     ["cargo", "build", "--config", "a=b"], {}, Path("/")
    ... )
    >>> held = hold_reachable_locks(Path("/nonexistent"), workload, wait=False)
    >>> held.status.name, held.descriptors
    ('ACQUIRED', ())
    """
    held: list[int] = []
    locking = _Locking(held, wait=wait)
    try:
        locking.hold_until_settled(directory, workload)
    except _BusyError:
        close_all(held)
        return HeldLocks(LeaseStatus.BUSY)
    except UnsafeStartError as error:
        close_all(held)
        return HeldLocks(LeaseStatus.UNKNOWN, reason=str(error))
    except BaseException:
        close_all(held)
        raise
    return HeldLocks(LeaseStatus.ACQUIRED, tuple(held), tuple(locking.skipped))


class _Locking:
    """One start's attempt to hold every lock a cleaner could be holding.

    Attributes
    ----------
    held : list[int]
        Descriptors locked or about to be, which the caller closes on failure.
    skipped : list[str]
        One line for each lock no cleaner could hold.
    wait : bool
        Whether to wait for an exclusive holder.
    """

    def __init__(self, held: list[int], *, wait: bool) -> None:
        """Start with nothing held."""
        self.held = held
        self.skipped: list[str] = []
        self.wait = wait

    def hold_until_settled(self, directory: Path, workload: Workload) -> None:
        """Lock targets, resolving again, until no current target is unvisited.

        Raises
        ------
        UnsafeStartError
            If the output directories are still moving after the last round.
        """
        visited: set[Path] = set()
        rounds = 0
        while new := [p for p in lock_targets(workload) if p not in visited]:
            if rounds == _MAX_ROUNDS:
                msg = "the output directories would not settle"
                raise UnsafeStartError(msg)
            rounds += 1
            visited.update(new)
            registry = _open_registry(directory)
            if registry is None:
                self.skipped.append(
                    f"there is no lease registry a cleaner could use at {directory}"
                )
                return
            try:
                for path in new:
                    self._hold_one(registry, path)
            finally:
                os.close(registry)
        if not visited:
            self.skipped.append("no output directory could be named")

    def _hold_one(self, registry: int, path: Path) -> None:
        """Take the shared lock for ``path``.

        Raises
        ------
        _BusyError
            If the caller does not wait and the unit is held.
        UnsafeStartError
            If the lock may be held and cannot be taken.
        """
        descriptor = self._open_lock(registry, path)
        if descriptor is None:
            return
        self.held.append(descriptor)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_SH if self.wait else _SHARED_NOW)
        except BlockingIOError as error:
            raise _BusyError from error
        except OSError as error:
            msg = f"cannot lock {path}: {error.strerror}"
            raise UnsafeStartError(msg) from error

    def _open_lock(self, registry: int, path: Path) -> int | None:
        """Open the lock file for ``path`` if a cleaner could be holding it.

        Returns
        -------
        int | None
            A descriptor on the file, or ``None`` when no cleaner could hold it.

        Raises
        ------
        UnsafeStartError
            If the file may be held and cannot be examined.
        """
        try:
            descriptor = os.open(
                _lock_name(path),
                os.O_RDWR | os.O_CREAT | _OPEN_FLAGS,
                0o600,
                dir_fd=registry,
            )
        except OSError as error:
            return self._after_failed_open(registry, path, error)
        try:
            status = os.fstat(descriptor)
        except OSError as error:
            os.close(descriptor)
            msg = f"cannot examine the lock for {path}: {error.strerror}"
            raise UnsafeStartError(msg) from error
        if _is_own_file(status):
            # Tightening is best effort: holding the lock does not depend on it.
            with contextlib.suppress(OSError):
                os.fchmod(descriptor, 0o600)
            return descriptor
        os.close(descriptor)
        self.skipped.append(f"the lock entry for {path} is not this user's file")
        return None

    def _after_failed_open(
        self, registry: int, path: Path, failure: OSError
    ) -> int | None:
        """Classify a lock file that could not be opened for writing.

        A file that exists may be held by a cleaner with a writable view of the
        registry, so a read-only refusal falls back to a read-only descriptor,
        which ``flock`` accepts.

        Returns
        -------
        int | None
            A read-only descriptor, or ``None`` when no cleaner could hold it.

        Raises
        ------
        UnsafeStartError
            If neither can be established.
        """
        msg = f"cannot open the lock for {path}: {failure.strerror}"
        name = _lock_name(path)
        try:
            status = os.stat(name, dir_fd=registry, follow_symlinks=False)
            if not _is_own_file(status):
                self.skipped.append(
                    f"the lock entry for {path} is not this user's file"
                )
                return None
            if failure.errno in _CANNOT_WRITE:
                return os.open(name, os.O_RDONLY | _OPEN_FLAGS, dir_fd=registry)
        except FileNotFoundError as error:
            if failure.errno in _CANNOT_WRITE:
                self.skipped.append(f"no lock for {path} exists or can be made")
                return None
            raise UnsafeStartError(msg) from error
        except OSError as error:
            raise UnsafeStartError(msg) from error
        raise UnsafeStartError(msg) from failure


def _lock_name(path: Path) -> str:
    """Return the registry entry that covers ``path``.

    Returns
    -------
    str
        The lock file's name.
    """
    return f"{digest(path)}{LOCK_SUFFIX}"


def _open_registry(directory: Path) -> int | None:
    """Open the registry directory unless no cleaner could be using it.

    Returns
    -------
    int | None
        A directory descriptor, or ``None`` when there is no usable registry.

    Raises
    ------
    UnsafeStartError
        If a registry may exist but cannot be opened.
    """
    descriptor = open_private_directory(directory)
    if descriptor is not None:
        return descriptor
    try:
        status = os.lstat(directory)
        usable = (
            stat.S_ISDIR(status.st_mode)
            and status.st_uid == os.geteuid()
            and ancestors_are_trusted(directory)
        )
        if usable:
            return os.open(directory, os.O_RDONLY | os.O_DIRECTORY | _OPEN_FLAGS)
    except FileNotFoundError, NotADirectoryError:
        return None
    except OSError as error:
        msg = f"cannot open the lease registry: {error.strerror}"
        raise UnsafeStartError(msg) from error
    return None


_SHARED_NOW = fcntl.LOCK_SH | fcntl.LOCK_NB


def _is_own_file(status: os.stat_result) -> bool:
    """Report whether the cleaner would accept the entry as a lock file.

    Returns
    -------
    bool
        Whether it is a regular file this user owns.
    """
    return stat.S_ISREG(status.st_mode) and status.st_uid == os.geteuid()
