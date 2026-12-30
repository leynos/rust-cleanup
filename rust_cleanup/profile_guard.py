"""Hold a Cargo profile's locks while something is removed from it.

The guard takes every lock of the certified set exclusively and without
waiting, and yields whether it holds them. It creates, truncates, and removes
no file. Design §11.6 says what Cargo holds and when.

**It is not proof of safety.** Cargo frees every profile lock while a test
binary, a doc test, or a ``cargo run`` program executes, and ``rustdoc``
compiles doc tests with them free; ``cargo clean`` without ``-p`` takes none.
A Cargo that took its locks before a ``clean`` removed the files still writes,
while this guard holds the new ones. A caller must also inspect processes and
list again what it means to remove.

**Lock order.** A build takes its build-tree lease (``rust-cleanup-lease``)
and then Cargo's locks, and may wait for either. The cleaner takes the
build-tree lease and then this guard, and waits for neither, so it cannot be
one of a cycle of waiters. ``flock`` is not fair, so a waiting ``cargo`` can
be overtaken by the next acquisition: use the guard only inside a batch with a
bounded hold time. Do not call ``FileLockProbe`` on a guarded profile: it
opens a description of its own and would report our lock as a build's.

A file system that cannot exclude is never "free" here, unlike in that probe.
"""

import contextlib
import dataclasses
import fcntl
import os
import stat
import typing as typ

from rust_cleanup import anchored, atime_mounts, lease_lock
from rust_cleanup.artefact_vocabulary import (
    CERTIFIED_LOCKS,
    GuardResult,
    PreservationReason,
    lock_file_shortfall,
)
from rust_cleanup.cargo_locks import HELD_ERRNOS, UNAVAILABLE_ERRNOS
from rust_cleanup.profile_guard_mounts import ACCEPTED_TYPES as ACCEPTED_TYPES
from rust_cleanup.profile_guard_mounts import filesystem_reason

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

# Cargo takes the build lock first. The conditional lock is looked for only
# once these are held, so that no admitted writer can create it unseen.
_REQUIRED_IN_ORDER: typ.Final = (".cargo-build-lock", ".cargo-lock")
_CONDITIONAL: typ.Final = ".cargo-artifact-lock"
# For writing, as Cargo opens them, so that on overlay both reach one inode.
_LOCK_FLAGS = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_UNKNOWN: typ.Final = (GuardResult.UNKNOWN, PreservationReason.GUARD_UNKNOWN)


@dataclasses.dataclass(slots=True)
class HeldProfile:
    """A profile whose every lock is held.

    Attributes
    ----------
    target : pathlib.Path
        The target directory.
    profile : pathlib.PurePosixPath
        The profile, relative to the target.
    directory : int
        The open profile directory.
    locks : dict[str, int]
        The held descriptor of each lock name.
    closed : bool
        Whether the guard has let the locks go.
    """

    target: Path
    profile: PurePosixPath
    directory: int
    locks: dict[str, int]
    closed: bool = False

    def current(self) -> bool:
        """Say whether the held locks are still the profile's locks.

        ``cargo clean`` removes lock files without taking them, and a later
        build then locks new ones.

        A profile moved away takes its locks with it, so the path is walked
        again too.

        Returns
        -------
        bool
            ``True`` only while the guard is open, the target and profile still
            lead to the held directory, the profile's lock names are those held,
            and each name leads to the held file.

        Raises
        ------
        OSError
            If something cannot be read. A directory gone from the path cannot
            be confused with that: the answer is ``False``.
        """  # ruff: ignore[extraneous-docstring-exception] - the reads raise it.
        if self.closed:
            return False
        try:
            return _still_reached(self) and _still_leads(self.directory, self.locks)
        except FileNotFoundError, NotADirectoryError:
            return False


@dataclasses.dataclass(frozen=True, slots=True)
class GuardOutcome:
    """What asking for the guard gave.

    Attributes
    ----------
    result : GuardResult
        Whether the profile is held, and if not why.
    reason : PreservationReason | None
        Why to keep the profile's groups; ``None`` when it is held.
    held : HeldProfile | None
        The held profile, only when the result is ``acquired``.
    """

    result: GuardResult
    reason: PreservationReason | None
    held: HeldProfile | None


class _RefusedError(Exception):
    """The guard cannot be had; carries the outcome."""

    def __init__(self, result: GuardResult, reason: PreservationReason) -> None:
        """Keep the outcome to be yielded."""
        super().__init__(reason)
        self.outcome = GuardOutcome(result, reason, None)


def _filesystem_reason(
    directory: int, mount_source: cabc.Callable[[], bytes]
) -> PreservationReason | None:
    """Say why the profile's file system rules it out.

    Returns
    -------
    PreservationReason | None
        ``None`` for an accepted type. An unreadable or unmatched mount table
        gives ``guard-unknown``.
    """
    try:
        wanted = atime_mounts.mount_id(directory)
        table = mount_source()
    except OSError, ValueError, IndexError:
        return PreservationReason.GUARD_UNKNOWN
    return filesystem_reason(table, wanted)


def _lock_names(directory: int) -> frozenset[str]:
    """List the names in a profile that Cargo's lock files could have.

    Returns
    -------
    frozenset[str]
        Entries of any kind named like ``.cargo-lock``.
    """
    return frozenset(
        name
        for name in anchored.names_at(directory)
        if name.startswith(".cargo") and name.endswith("lock")
    )


def _open_lock(directory: int, name: str, opened: list[int]) -> int | None:
    """Open an existing lock file as it is.

    Returns
    -------
    int | None
        The descriptor, or ``None`` when the name is gone.

    Raises
    ------
    _RefusedError
        If the name is something other than a regular file.
    """
    try:
        opened.append(os.open(name, _LOCK_FLAGS, dir_fd=directory))
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(os.fstat(opened[-1]).st_mode):
        raise _RefusedError(*_UNKNOWN)
    return opened[-1]


def _lock_result(error: OSError) -> tuple[GuardResult, PreservationReason]:
    """Map a failed ``flock`` to an outcome.

    ``ENOLCK`` says the kernel is out of lock records, nothing about a holder.

    Returns
    -------
    tuple[GuardResult, PreservationReason]
        ``busy``, ``unsupported``, or ``unknown``, with the reason.
    """
    if error.errno in HELD_ERRNOS:
        return GuardResult.BUSY, PreservationReason.GUARD_BUSY
    if error.errno in UNAVAILABLE_ERRNOS:
        return (
            GuardResult.UNSUPPORTED,
            PreservationReason.GUARD_FILESYSTEM_UNSUPPORTED,
        )
    return _UNKNOWN


def _lock(directory: int, name: str, opened: list[int]) -> int | None:
    """Take one lock exclusively, without waiting.

    Returns
    -------
    int | None
        The descriptor holding it, or ``None`` when the name is gone.

    Raises
    ------
    _RefusedError
        If it cannot be taken.
    """
    descriptor = _open_lock(directory, name, opened)
    if descriptor is None:
        return None
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as error:
        raise _RefusedError(*_lock_result(error)) from error
    return descriptor


def _require_supported(directory: int, mount_source: cabc.Callable[[], bytes]) -> None:
    """Refuse a profile whose file system or lock names rule it out.

    Raises
    ------
    _RefusedError
        ``unsupported``, or ``unknown`` when the mount cannot be read.
    """
    reason = _filesystem_reason(directory, mount_source)
    if reason is PreservationReason.GUARD_UNKNOWN:
        raise _RefusedError(*_UNKNOWN)
    reason = reason or lock_file_shortfall(_lock_names(directory), CERTIFIED_LOCKS)
    if reason is not None:
        raise _RefusedError(GuardResult.UNSUPPORTED, reason)


def _take(directory: int, opened: list[int]) -> dict[str, int]:
    """Take the whole lock set of a profile, in order.

    Returns
    -------
    dict[str, int]
        The held descriptor of each lock name.

    Raises
    ------
    _RefusedError
        If any lock cannot be taken, or the names changed meanwhile.
    """
    held: dict[str, int] = {}
    for name in _REQUIRED_IN_ORDER:
        descriptor = _lock(directory, name, opened)
        if descriptor is None:
            raise _RefusedError(
                GuardResult.UNSUPPORTED, PreservationReason.GUARD_LOCK_MISSING
            )
        held[name] = descriptor
    conditional = (
        _lock(directory, _CONDITIONAL, opened)
        if _CONDITIONAL in _lock_names(directory)
        else None
    )
    if conditional is not None:
        held[_CONDITIONAL] = conditional
    # Only now: opening for writing can give a file on overlay a new inode.
    if not _still_leads(directory, held):
        raise _RefusedError(*_UNKNOWN)
    return held


def _still_leads(directory: int, locks: dict[str, int]) -> bool:
    """Say whether the lock names are those held and lead to the held files.

    Returns
    -------
    bool
        Compared by the device and inode of the descriptor held.
    """
    if _lock_names(directory) != locks.keys():
        return False
    return all(
        os.path.samestat(anchored.stat_at(directory, name), os.fstat(descriptor))
        for name, descriptor in locks.items()
    )


def _still_reached(held: HeldProfile) -> bool:
    """Say whether the profile's path still leads to the held directory.

    Returns
    -------
    bool
        ``True`` when a walk without following links ends where it did.
    """
    opened: list[int] = []
    try:
        root = anchored.open_directory(held.target, opened)
        again = anchored.open_below(root, held.profile, opened)
        return os.path.samestat(os.fstat(again), os.fstat(held.directory))
    finally:
        lease_lock.close_all(opened)


def _acquire(
    target: Path,
    profile: PurePosixPath,
    opened: list[int],
    mount_source: cabc.Callable[[], bytes],
) -> GuardOutcome:
    """Open the profile and take its locks.

    Returns
    -------
    GuardOutcome
        ``acquired`` with the held profile, or why not.
    """
    try:
        root = anchored.open_directory(target, opened)
        directory = anchored.open_below(root, profile, opened)
        _require_supported(directory, mount_source)
        locks = _take(directory, opened)
    except _RefusedError as refused:
        return refused.outcome
    except OSError:
        return GuardOutcome(*_UNKNOWN, None)
    held = HeldProfile(target, profile, directory, locks)
    return GuardOutcome(GuardResult.ACQUIRED, None, held)


@contextlib.contextmanager
def profile_guard(
    target: Path,
    profile: PurePosixPath,
    *,
    mount_source: cabc.Callable[[], bytes] | None = None,
) -> cabc.Generator[GuardOutcome]:
    """Hold every lock of one profile for the length of a ``with`` block.

    Nothing is waited for. An outcome other than ``acquired`` holds nothing by
    the time the block starts. Leaving the block, on an exception or an
    interrupt too, closes every descriptor. A process forked inside the block
    keeps them until it ends or execs. An interrupt during the release is raised
    once all are closed; one before it starts can leave a lock held until the
    process ends.

    Parameters
    ----------
    target : pathlib.Path
        The target directory, itself not a link.
    profile : pathlib.PurePosixPath
        The profile below it, such as ``debug`` or ``<triple>/release``.
    mount_source : collections.abc.Callable[[], bytes] | None
        Fresh mountinfo bytes for each acquisition; defaults to the live kernel
        table. OSError, ValueError or IndexError preserves as unknown. This
        adapter test seam is not a CLI option or the higher AttemptPorts port.

    Yields
    ------
    GuardOutcome
        The result, the reason to keep, and the held profile.

    Raises
    ------
    ValueError
        If ``profile`` is empty, absolute, or holds ``..``.
    """  # ruff: ignore[extraneous-docstring-exception] - anchored.open_below raises it.
    opened: list[int] = []
    outcome = None
    try:
        source = (
            atime_mounts.MOUNTINFO.read_bytes if mount_source is None else mount_source
        )
        outcome = _acquire(target, profile, opened, source)
        if outcome.held is None:
            lease_lock.close_all(opened)
        yield outcome
    finally:
        if outcome is not None and outcome.held is not None:
            outcome.held.closed = True
        lease_lock.close_all(opened)
