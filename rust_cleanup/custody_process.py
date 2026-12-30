"""Process operations supplied to the custodian supervisor.

This adapter keeps fork, descriptor discovery and session creation injectable
without changing the offered lease protocol.
"""

import contextlib
import dataclasses as dc
import os
import socket
import typing as typ
from pathlib import Path

from rust_cleanup.custody_diagnostics import CustodyCategory, record
from rust_cleanup.custody_environment import KERNEL, CustodyEnvironment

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

    kernel: CustodyEnvironment = KERNEL
    socketpair: cabc.Callable[[], tuple[socket.socket, socket.socket]] = _socketpair
    fork: cabc.Callable[[], int] = os.fork
    setsid: cabc.Callable[[], None] = os.setsid
    descriptors: cabc.Callable[[], tuple[int, ...]] = _descriptors
    report: cabc.Callable[[CustodyCategory], None] = record

    def notice(self, category: CustodyCategory) -> None:
        """Attempt a bounded diagnostic without interrupting custody cleanup.

        For example, a failed ``scope-empty`` transport must not strand the
        fences whose scope has already been established empty. Programmer
        errors and process interruption retain their ordinary propagation.
        """
        with contextlib.suppress(OSError):
            self.report(category)


PROCESS = CustodyProcess()
