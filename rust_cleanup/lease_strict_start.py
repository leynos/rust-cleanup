"""Establish strict custody before the launcher can execute a writer.

lease_launcher supplies execution state and its refusal callback. This module
binds the custody process, orders refusal before diagnostics and executes the
workload only with an accepted channel. Acquisition stays with the launcher.
"""

import contextlib
import dataclasses as dc
import functools as ft
import os
import typing as typ

from rust_cleanup import custody_protocol, lease_custody
from rust_cleanup.lease_workload import start_workload

_NOT_INHERITED = False

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import pathlib
    import socket

    from rust_cleanup import custody_diagnostics, custody_process
    from rust_cleanup.lease_launcher import CustodianStarter, _Execution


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


def bind_starter(process: custody_process.CustodyProcess) -> CustodianStarter:
    """Bind process effects, e.g. a test process controls socket and fork failure.

    Returns
    -------
    CustodianStarter
        A starter accepting the classified offer, directory and lock descriptors.
    """
    return ft.partial(lease_custody.start_custodian, process=process)


def run_strict(
    execution: _Execution,
    own: tuple[int, ...],
    directory: pathlib.Path,
    refuse: cabc.Callable[[str], int],
) -> int:
    """Execute with accepted custody, e.g. a fork refusal returns its exit status.

    Returns
    -------
    int
        Refusal or workload execution status.
    """
    withhold_descriptor(execution.channel.descriptor)
    ports = StartPorts(
        ft.partial(execution.custodian_start, execution.offer_kind),
        refuse,
        execution.report,
    )
    outcome = start_strict(ports, directory, own)
    peer = outcome.channel
    if peer is None:
        return outcome.status
    with peer:
        child = custody_protocol.child_environment(
            execution.environment, own, peer.fileno()
        )
        return start_workload(execution.command, child)


def withhold_descriptor(descriptor: int | None) -> None:
    """Keep the marker descriptor out of a workload about to be exec'd.

    A descriptor the caller opened is inheritable, so without this it would
    pass to the workload, which could then forge a refusal.
    """
    if descriptor is not None:
        # A descriptor that is already gone cannot be inherited either.
        with contextlib.suppress(OSError):
            os.set_inheritable(descriptor, _NOT_INHERITED)
