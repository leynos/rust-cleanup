"""Read-only inspection of managed lease state.

Planning is a query: it must know whether a unit is leased without creating a
registry, marker, lock file, or unit sidecar, and without taking a transient
``flock``: even a momentary exclusive request would make a managed build's
non-blocking shared acquisition fail. This module reads the kernel's lock table
for an existing lock file instead. The command path in
:mod:`rust_cleanup.lease_registry` owns every write.

``/proc/locks`` is a sequential file. One ``read`` returns at most a page, and
the next resumes by position rather than from a snapshot: locks other processes
take and drop between two reads can shift an entry past the reader, so a lock
held throughout goes missing. A table that arrived in one piece is no
exception, because the table may have shrunk before the ``read`` that found its
end. Only absence is unreliable; a listed lock was held when it was read. The
reader therefore always reads the table several times with different read sizes,
so the page boundaries fall on different entries, and takes the union. A lock
is missed only if every pass skips it. That makes a miss unlikely, not
impossible, and it is a forecast for planning: deletion never relies on it,
because the reclaimer takes the real exclusive lock.
"""

import os
import stat
from pathlib import Path

from rust_cleanup.lease_marker import (
    MARKER_CONTENT,
    MARKER_NAME,
    open_regular_file,
    read_marker,
)
from rust_cleanup.private_directory import is_private_directory
from rust_cleanup.reclaim import LeaseStatus

_LOCK_TABLE_FIELDS = 6
# The first size lets the kernel fill a page. The others make it split the table
# elsewhere, so an entry skipped at one boundary is read at another.
_READ_SIZES = (1 << 16, 3500, 3001, 2503)


def is_link_fenced(status: os.stat_result) -> bool:
    """Report whether a registry lock has a persistent custody fence.

    Returns
    -------
    bool
        Whether an extra hard link must prevent reclamation.
    """
    return status.st_nlink > 1


def _valid_sample(sample: os.stat_result) -> bool:
    """Check one observation of the exclusive registry lock.

    Returns
    -------
    bool
        True for a regular file with a name and the current effective owner.
    """
    if not stat.S_ISREG(sample.st_mode):
        return False
    return sample.st_uid == os.geteuid() and sample.st_nlink > 0


def exclusive_status(
    directory_fd: int, name: str, descriptor: int, result: LeaseStatus
) -> LeaseStatus:
    """Corroborate an exclusive attempt against its live registry entry.

    A moved inode may still have one name, and following a symlink can make
    the old inode appear to be present. Sample the name last without following
    links. Either observation can establish a fence.

    Returns
    -------
    LeaseStatus
        The original result or a veto. For example, an unlinked lock yields
        UNKNOWN even when the operation on its descriptor succeeded.
    """
    try:
        held = os.fstat(descriptor)
        live = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except OSError:
        return LeaseStatus.UNKNOWN
    if not os.path.samestat(held, live):
        return LeaseStatus.UNKNOWN
    if not all(map(_valid_sample, (held, live))):
        return LeaseStatus.UNKNOWN
    if is_link_fenced(held) or is_link_fenced(live):
        return LeaseStatus.FENCED
    return result


def readable_registry(directory: Path) -> bool:
    """Report whether an existing registry can be inspected without writing.

    Returns
    -------
    bool
        Whether the directory is private, owned, and carries the marker.
    """
    if not is_private_directory(directory):
        return False
    return read_marker(directory / MARKER_NAME) == MARKER_CONTENT


def lock_table_identities() -> frozenset[str] | None:
    """Return the inode identities of every ``flock`` holder.

    Returns
    -------
    frozenset[str] | None
        The union of several differently split reads, or ``None`` when the
        table cannot be read. A listed inode may already have been released,
        but an inode held throughout is very unlikely to be absent.
    """
    merged: set[str] = set()
    for size in _READ_SIZES:
        identities = _read_table(size)
        if identities is None:
            return None
        merged |= identities
    return frozenset(merged)


def _read_table(size: int) -> frozenset[str] | None:
    """Read the lock table once in pieces of at most ``size`` bytes.

    Returns
    -------
    frozenset[str] | None
        The holder inodes this pass saw, or ``None`` when unreadable.
    """
    chunks: list[bytes] = []
    try:
        with Path("/proc/locks").open("rb", buffering=0) as table:
            while chunk := table.read(size):
                chunks.append(chunk)
    except OSError:
        return None
    return _parse_identities(b"".join(chunks).decode("ascii", errors="replace"))


def _parse_identities(text: str) -> frozenset[str]:
    """Collect the inode of every ``FLOCK`` entry in ``text``.

    Returns
    -------
    frozenset[str]
        The inode numbers as the kernel prints them.
    """
    identities: set[str] = set()
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < _LOCK_TABLE_FIELDS:
            continue
        if fields[1] != "FLOCK":
            continue
        # The kernel reports the superblock device, which differs from
        # os.stat's anonymous btrfs device. An inode match can collide
        # across filesystems, but a false BUSY only preserves a tree.
        identities.add(fields[5].rpartition(":")[2])
    return frozenset(identities)


def inspect_lock(lock: Path, identities: frozenset[str] | None) -> LeaseStatus:
    """Report who holds an existing lock file, without locking it.

    Returns
    -------
    LeaseStatus
        A missing lock file yields ``ACQUIRED``. An unsafe entry or an
        unreadable lock table yields ``UNKNOWN`` for an existing file.
        With a valid file and readable table, an extra hard link yields
        ``FENCED`` before checking holders. It takes precedence over
        ``BUSY`` for a shared or exclusive holder and ``ACQUIRED`` for
        an unheld file.
    """
    try:
        status = _checked_lock(lock)
    except FileNotFoundError:
        return LeaseStatus.ACQUIRED
    if status is None or identities is None:
        return LeaseStatus.UNKNOWN
    if is_link_fenced(status):
        return LeaseStatus.FENCED
    return (
        LeaseStatus.BUSY if str(status.st_ino) in identities else LeaseStatus.ACQUIRED
    )


def _checked_lock(lock: Path) -> os.stat_result | None:
    """Open and validate an existing lock file without locking it.

    Returns
    -------
    os.stat_result | None
        The descriptor's status, or ``None`` when the entry is unsafe.

    Raises
    ------
    FileNotFoundError
        If the lock file does not exist.
    """  # ruff: ignore[extraneous-docstring-exception] - open_regular_file raises it.
    opened = open_regular_file(lock, require_owner=True)
    if opened is None:
        return None
    descriptor, status = opened
    os.close(descriptor)
    return status
