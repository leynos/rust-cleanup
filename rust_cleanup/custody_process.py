"""Process operations supplied to the custodian supervisor.

This adapter keeps fork, descriptor discovery and session creation injectable
without changing the offered lease protocol.
"""

import dataclasses as dc
import os
import socket
import typing as typ
from pathlib import Path

from rust_cleanup.custody_diagnostics import CustodyCategory, record
from rust_cleanup.custody_environment import KERNEL, CustodyEnvironment
from rust_cleanup.lease_workload import start_workload

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _descriptors() -> tuple[int, ...]:
    """List candidate inherited descriptor numbers.

    Returns
    -------
    tuple[int, ...]
        Kernel descriptor numbers, possibly already closed.
    """
    return tuple(int(entry.name) for entry in Path("/proc/self/fd").iterdir())


def _socketpair() -> tuple[socket.socket, socket.socket]:
    """Create the sequenced-packet custody channel.

    Returns
    -------
    tuple[socket.socket, socket.socket]
        Custodian and adapter endpoints.
    """
    return socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)


@dc.dataclass(frozen=True, slots=True)
class CustodyProcess:
    """Injected process supervision and bounded diagnostic operations."""

    workload: cabc.Callable[[cabc.Sequence[str], cabc.Mapping[str, str]], int] = (
        start_workload
    )
    kernel: CustodyEnvironment = KERNEL
    socketpair: cabc.Callable[[], tuple[socket.socket, socket.socket]] = _socketpair
    fork: cabc.Callable[[], int] = os.fork
    setsid: cabc.Callable[[], None] = os.setsid
    descriptors: cabc.Callable[[], tuple[int, ...]] = _descriptors
    report: cabc.Callable[[CustodyCategory], None] = record


PROCESS = CustodyProcess()
