"""Read and lock the files of a Cargo profile, for the witness modules."""

import contextlib
import fcntl
import os
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

_WAITING = b"Blocking waiting for file lock"
type Snapshot = dict[str, tuple[int, int, int]]


def lock_names(profile: Path) -> set[str]:
    """Name the Cargo lock files of a profile.

    Returns
    -------
    set[str]
        Names like ``.cargo-lock``; empty when the directory is absent.
    """
    return {path.name for path in profile.glob(".cargo*lock")}


def layout_of(profile: Path) -> str:
    """Name a built profile's layout.

    Returns
    -------
    str
        ``legacy``, ``per-unit``, or ``unknown``.
    """
    if (profile / ".fingerprint").is_dir():
        return "legacy"
    return "per-unit" if any(profile.glob("build/*/*/fingerprint")) else "unknown"


def snapshot(directory: Path) -> Snapshot:
    """Record every entry below ``directory`` except the lock files.

    Returns
    -------
    Snapshot
        Relative path to inode, size, and modification time.
    """
    entries = {}
    for path in directory.rglob("*"):
        if path.parent == directory and path.name in lock_names(directory):
            continue
        status = path.lstat()
        entries[str(path.relative_to(directory))] = (
            status.st_ino,
            status.st_size,
            status.st_mtime_ns,
        )
    return entries


@contextlib.contextmanager
def held(
    paths: cabc.Iterable[Path | str], *, directory: int | None = None
) -> cabc.Generator[list[os.stat_result]]:
    """Hold an exclusive lock on each existing file.

    Yields
    ------
    list[os.stat_result]
        What each held descriptor is, in the order given.
    """
    descriptors = []
    try:
        for path in paths:
            descriptors.append(
                os.open(path, os.O_RDWR | os.O_NOFOLLOW, dir_fd=directory)
            )
            fcntl.flock(descriptors[-1], fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield [os.fstat(descriptor) for descriptor in descriptors]
    finally:
        for descriptor in descriptors:
            os.close(descriptor)


def is_locked(path: Path) -> bool:
    """Report whether another descriptor holds a lock on ``path``.

    Returns
    -------
    bool
        ``True`` when an exclusive lock cannot be taken.
    """
    try:
        with held([path]):
            return False
    except BlockingIOError:
        return True


def waits_for_a_profile(output: bytes) -> bool:
    """Report whether a complete line says Cargo waits for a profile lock.

    Waiting for the shared package cache does not count: another build on the
    machine causes it.

    Returns
    -------
    bool
        ``True`` when such a line is present.
    """
    return any(
        _WAITING in line and b"package cache" not in line
        for line in output.split(b"\n")[:-1]
    )
