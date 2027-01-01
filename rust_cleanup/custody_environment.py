"""Kernel operations used by custody adapters.

The port makes descriptor identity, persistence, waiting and random naming
visible to custody policy tests while the default adapter uses the kernel.
"""

import dataclasses as dc
import fcntl
import os
import time
import typing as typ
import uuid
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@dc.dataclass(frozen=True, slots=True)
class DescriptorQueries:
    """Read-only descriptor identity and scope observations."""

    readlink: cabc.Callable[[int], Path]
    read_events: cabc.Callable[[int], bytes]
    flags: cabc.Callable[[int], int]
    stat: cabc.Callable[[Path], os.stat_result]
    descriptor_stat: cabc.Callable[[int], os.stat_result]


@dc.dataclass(frozen=True, slots=True)
class CustodyEnvironment(DescriptorQueries):
    """Compose fence persistence and waiting for one custodian transaction.

    Fence writes and polling share the original descriptor identities throughout
    arm, acknowledgement and completion. The process composition supplies this
    immutable bundle once. Read-only helpers accept DescriptorQueries instead,
    so they expose no persistence or scheduling operations. Keeping the command
    operations together avoids separate adapters with independent identity or
    timing state during the same custody lifetime.
    """

    token: cabc.Callable[[], str]
    link: cabc.Callable[[Path, Path], None]
    sync_directory: cabc.Callable[[Path], None]
    unlink: cabc.Callable[[Path], None]
    sleep: cabc.Callable[[float], None]


def _read_events(descriptor: int) -> bytes:
    """Read the original cgroup events handle.

    Returns
    -------
    bytes
        The current bounded events contents.
    """
    return os.pread(descriptor, 4096, 0)


def _sync_directory(path: Path) -> None:
    """Persist directory entry changes before acknowledging custody."""
    descriptor = os.open(path, os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


KERNEL = CustodyEnvironment(
    readlink=lambda descriptor: Path(f"/proc/self/fd/{descriptor}").readlink(),
    read_events=_read_events,
    flags=lambda descriptor: fcntl.fcntl(descriptor, fcntl.F_GETFL),
    token=lambda: uuid.uuid4().hex,
    link=lambda source, target: os.link(source, target, follow_symlinks=False),
    stat=lambda path: path.lstat(),
    descriptor_stat=os.fstat,
    sync_directory=_sync_directory,
    unlink=lambda path: path.unlink(),
    sleep=time.sleep,
)
