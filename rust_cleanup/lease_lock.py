"""Kernel advisory-lock primitives for the build-tree lease registry.

The registry owns lock files and descriptors; this module owns the one
``flock`` mapping and the small containment and cleanup helpers it needs.
Keeping them here lets the registry read as registry policy rather than as a
second copy of ``errno`` handling.

``flock`` reports an incompatible holder as ``EWOULDBLOCK``, which is
``EAGAIN`` on Linux. Every other error - an unsupported mount, an exhausted
lock table, a bad descriptor - leaves the question unanswered, so it maps to
``UNKNOWN`` rather than to free.
"""

import contextlib
import errno
import fcntl
import os
import typing as typ

from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

_HELD_ERRNOS = frozenset({errno.EWOULDBLOCK, errno.EAGAIN})


def close_all(descriptors: list[int]) -> None:
    """Close every descriptor and empty the list, one interrupt notwithstanding.

    An interrupted close is made again with the rest, and the interrupt raised
    afterwards. A second interrupt can still leave some open.
    """
    files: dict[int, tuple[int, int] | None] = {}
    try:
        _close_each(descriptors, files)
    except BaseException:
        _close_each(descriptors, files)
        raise


def _close_each(
    descriptors: list[int], files: dict[int, tuple[int, int] | None]
) -> None:
    """Close from the front, noting each file first and forgetting it last.

    An interrupted close may have been made, and the number taken again: one
    that no longer shows the file noted is left alone.
    """
    while descriptors:
        number, seen = descriptors[0], None
        with contextlib.suppress(OSError):
            status = os.fstat(number)
            seen = status.st_dev, status.st_ino
        if files.setdefault(number, seen) == seen:
            with contextlib.suppress(OSError):
                os.close(number)
        del descriptors[0]


def inside(registry: Path, candidate: Path) -> bool:
    """Report whether ``registry`` is the candidate or lies below it.

    Returns
    -------
    bool
        Whether deleting the candidate would remove the registry.
    """
    return registry == candidate or candidate in registry.parents


def flock_descriptor(descriptor: int, operation: int, *, wait: bool) -> LeaseStatus:
    """Apply one ``flock`` operation, mapping every failure honestly.

    Returns
    -------
    LeaseStatus
        ``ACQUIRED``, ``BUSY``, or ``UNKNOWN``. Waiting calls retry after a
        signal interrupts the lock; non-waiting calls never block.
    """
    while True:
        try:
            fcntl.flock(descriptor, operation if wait else operation | fcntl.LOCK_NB)
        except BlockingIOError:
            return LeaseStatus.BUSY
        except InterruptedError:
            if not wait:
                return LeaseStatus.BUSY
            continue
        except OSError as error:
            return (
                LeaseStatus.BUSY if error.errno in _HELD_ERRNOS else LeaseStatus.UNKNOWN
            )
        else:
            return LeaseStatus.ACQUIRED
