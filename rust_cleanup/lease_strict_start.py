"""Establish strict custody before the launcher can execute a writer.

lease_launcher composes the starter, refusal command and diagnostic callback.
This adapter orders failure cleanup before diagnostics and returns an explicit
outcome. It does not own acquisition, workload execution or the custody protocol.
"""

import contextlib
import dataclasses as dc
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import pathlib
    import socket

    from rust_cleanup import custody_diagnostics, lease_custody


@dc.dataclass(frozen=True, slots=True)
class StartPorts:
    """Startup effects, e.g. refuse releases leases before report writes a warning."""

    start: cabc.Callable[[pathlib.Path, tuple[int, ...]], lease_custody.CustodianStart]
    refuse: cabc.Callable[[str], int]
    report: cabc.Callable[[custody_diagnostics.CustodyCategory], None]


@dc.dataclass(frozen=True, slots=True)
class StartOutcome:
    """A channel enables exec; an absent channel carries the refusal exit status."""

    channel: socket.socket | None
    status: int = 0


def start_strict(
    ports: StartPorts, directory: pathlib.Path, locks: tuple[int, ...]
) -> StartOutcome:
    """Establish custody, e.g. a failed fork refuses before its warning is sent.

    Returns
    -------
    StartOutcome
        An owned channel or the completed refusal's exit status.
    """
    started = ports.start(directory, locks)
    if started.channel is not None:
        return StartOutcome(started.channel)
    failure = started.failure or "unavailable"
    status = ports.refuse(f"cannot establish lease custody: {failure}")
    with contextlib.suppress(OSError):
        ports.report(failure)
    return StartOutcome(None, status)
