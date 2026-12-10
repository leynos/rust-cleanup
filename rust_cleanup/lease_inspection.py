"""Read-only inspection of managed lease state.

Planning is a query: it must know whether a unit is leased without creating a
registry, marker, lock file, or unit sidecar, and without taking a transient
``flock``. This module reads the kernel's lock table for an existing lock file
instead. The command path in :mod:`rust_cleanup.lease_registry` owns every
write.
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


def inspect_lock(lock: Path) -> LeaseStatus:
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
    if status is None:
        return LeaseStatus.UNKNOWN
    return _lock_table_status(status)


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


def _lock_table_status(status: os.stat_result) -> LeaseStatus:
    """Report whether the kernel lock table shows a holder for ``status``.

    Returns
    -------
    LeaseStatus
        ``BUSY`` for any shared or exclusive ``flock`` holder, ``ACQUIRED``
        when none is listed, and ``UNKNOWN`` when the table cannot be read.
    """
    inode = str(status.st_ino)
    try:
        with Path("/proc/locks").open(encoding="ascii", errors="replace") as table:
            for line in table:
                fields = line.split()
                if len(fields) < _LOCK_TABLE_FIELDS:
                    continue
                if fields[1] != "FLOCK":
                    continue
                # The kernel reports the superblock device, which differs from
                # os.stat's anonymous btrfs device. An inode match can collide
                # across filesystems, but a false BUSY only preserves a tree.
                if fields[5].rpartition(":")[2] == inode:
                    return LeaseStatus.BUSY
    except OSError:
        return LeaseStatus.UNKNOWN
    return LeaseStatus.ACQUIRED
