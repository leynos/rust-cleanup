"""Read-only inspection of managed lease state.

Planning is a query: it must know whether a unit is leased without creating a
registry, marker, lock file, or unit sidecar, and without taking a transient
``flock``: even a momentary exclusive request would make a managed build's
non-blocking shared acquisition fail. This module reads the kernel's lock table
for an existing lock file instead. The command path in
:mod:`rust_cleanup.lease_registry` owns every write.

``/proc/locks`` is a sequential file. One ``read`` returns at most a page and
is a consistent snapshot, but a table longer than a page needs several reads,
and each resumes by position rather than from a snapshot: locks other processes
take and drop between two reads can shift an entry past the reader, so a lock
held throughout goes missing. Only absence is unreliable; a listed lock is
certainly held. The reader therefore trusts a table that arrived in a single
``read`` and otherwise reads it several times with different read sizes, so the
page boundaries fall on different entries, and takes the union. A lock is
missed only if every pass skips it. That makes a miss unlikely, not impossible,
and it is a forecast for planning: deletion never relies on it, because the
reclaimer takes the real exclusive lock.
"""

import os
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
        The inode numbers, or ``None`` when the table cannot be read. A table
        longer than one ``read`` is the union of several differently split
        reads, so a listed inode may already have been released but an inode
        held throughout is very unlikely to be absent.
    """
    first = _read_table(_READ_SIZES[0])
    if first is None:
        return None
    identities, single_read = first
    if single_read:
        return identities
    merged = set(identities)
    for size in _READ_SIZES[1:]:
        later = _read_table(size)
        if later is not None:
            merged |= later[0]
    return frozenset(merged)


def _read_table(size: int) -> tuple[frozenset[str], bool] | None:
    """Read the lock table once in pieces of at most ``size`` bytes.

    Returns
    -------
    tuple[frozenset[str], bool] | None
        The holder inodes, and whether the table arrived in a single ``read``
        and is therefore a consistent snapshot; ``None`` when unreadable.
    """
    chunks: list[bytes] = []
    try:
        with Path("/proc/locks").open("rb", buffering=0) as table:
            while chunk := table.read(size):
                chunks.append(chunk)
    except OSError:
        return None
    text = b"".join(chunks).decode("ascii", errors="replace")
    return _parse_identities(text), len(chunks) <= 1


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
        ``BUSY`` for any shared or exclusive ``flock`` holder, ``ACQUIRED``
        when the file is absent or unheld, and ``UNKNOWN`` when the entry is
        unsafe or the lock table cannot be read.
    """
    try:
        status = _checked_lock(lock)
    except FileNotFoundError:
        return LeaseStatus.ACQUIRED
    if status is None or identities is None:
        return LeaseStatus.UNKNOWN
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
    """  # ruff: ignore[docstring-extraneous-exception] - open_regular_file raises it.
    opened = open_regular_file(lock, require_owner=True)
    if opened is None:
        return None
    descriptor, status = opened
    os.close(descriptor)
    return status
