"""Ask the kernel whether anything is mounted at or below a directory.

Deleting a tree descends into whatever is mounted inside it, including a bind
mount of the same file system, which a comparison of device numbers would not
show. The mount table lists every mount point this process can see, so the
question is answered without walking the tree.

The answer is an observation, not a reservation: a mount made after the table
was read is not seen.
"""

import os
from pathlib import Path

from rust_cleanup.diagnostics import PROTECT_MOUNT_POINT, PROTECT_MOUNT_UNKNOWN
from rust_cleanup.mount_table import has_mount_at_or_below, parse_mount_points

MOUNT_TABLE = Path("/proc/self/mountinfo")

# Before Linux 5.8 a ``mountinfo`` read spanning several ``read`` calls resumed
# by position, so a mount removed meanwhile could make a later entry go unseen.
# Differently sized reads split the table at different places, and the union of
# the passes misses a mount only if every pass does. See
# :mod:`rust_cleanup.lease_inspection`, where the same was seen for
# ``/proc/locks``.
_READ_SIZES = (1 << 16, 3500, 3001, 2503)


def mount_reason(directory: Path) -> str | None:
    """Return why mounts require ``directory`` to be kept, or ``None``.

    Parameters
    ----------
    directory : pathlib.Path
        Directory about to be accepted or deleted. It is resolved first,
        because the table names canonical paths.

    Returns
    -------
    str | None
        ``None`` only when the table was read and nothing is mounted at or
        below the directory; ``mount-point`` when something is; and
        ``mount-unknown`` when the question could not be answered, which
        includes every system without ``/proc/self/mountinfo``.

    Examples
    --------
    >>> from pathlib import Path
    >>> mount_reason(Path("/nonexistent/target"))
    'mount-unknown'
    """
    try:
        canonical = os.fsencode(directory.resolve(strict=True))
    except OSError, RuntimeError:
        return PROTECT_MOUNT_UNKNOWN
    points = _read_mount_points()
    if points is None:
        return PROTECT_MOUNT_UNKNOWN
    if has_mount_at_or_below(points, canonical):
        return PROTECT_MOUNT_POINT
    return None


def _read_mount_points() -> frozenset[bytes] | None:
    """Return the mount points seen by several differently split reads.

    Returns
    -------
    frozenset[bytes] | None
        Their union, or ``None`` when any pass cannot be read or parsed.
    """
    merged: set[bytes] = set()
    for size in _READ_SIZES:
        chunks: list[bytes] = []
        try:
            with MOUNT_TABLE.open("rb", buffering=0) as table:
                while chunk := table.read(size):
                    chunks.append(chunk)
        except OSError:
            return None
        points = parse_mount_points(b"".join(chunks))
        if points is None:
            return None
        merged |= points
    return frozenset(merged)
