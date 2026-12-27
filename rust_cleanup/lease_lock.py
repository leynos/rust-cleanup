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

import collections
import errno
import fcntl
import functools
import operator
import os
import typing as typ

from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

_HELD_ERRNOS = frozenset({errno.EWOULDBLOCK, errno.EAGAIN})


def close_all(descriptors: list[int]) -> None:
    """Close every descriptor and empty the list, in one call into C.

    Python raises an interrupt only between bytecodes, so none can split this:
    one raised during it arrives with everything closed, and only one raised
    before it leaves all of them open. Errors and negative numbers are ignored.
    """
    # Where Python uses close_range(2), closerange(-1, 0) closes every descriptor.
    steps: list[cabc.Callable[[], None]] = [
        functools.partial(os.closerange, n, n + 1) for n in descriptors if n >= 0
    ]
    steps.append(descriptors.clear)
    # ``operator.call`` is typed over one signature, which ``ty`` cannot fit here.
    collections.deque(map(operator.call, steps), maxlen=0)  # ty: ignore[invalid-argument-type]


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
