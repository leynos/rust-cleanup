"""Producer-owned custody for the ratified Buildlimits RFC 0004.

The launcher offers leases before exec. A custodian receives a cgroup events
handle, creates persistent registry fences, then acknowledges launch. It
retains the original lock descriptors and removes its own fences only after
the original scope empties. Unknown state preserves the fences.
"""

import contextlib
import os
import typing as typ

from rust_cleanup.custody_arm import receive_scope_or_close_rights
from rust_cleanup.custody_fences import _fence, _remove_fences
from rust_cleanup.custody_policy import OfferKind, offer_is_locally_valid
from rust_cleanup.custody_process import PROCESS, CustodyProcess
from rust_cleanup.custody_protocol import offer_kind
from rust_cleanup.custody_scope import _wait_for_empty

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import socket
    from pathlib import Path


_FIRST_FD = 3


def _watch(
    control: socket.socket,
    directory: Path,
    locks: tuple[int, ...],
    process: CustodyProcess = PROCESS,
) -> bool:
    """Hold until the original scope empties, failing closed on ambiguity.

    Returns
    -------
    bool
        Whether custody completed after an accepted arm.

    Raises
    ------
    OSError
        When fencing, acknowledgement or completion cannot be established.
    """
    events = receive_scope_or_close_rights(control, process.kernel)
    if events is None:
        process.report("arm-rejected")
        return False
    try:
        pending = _fence(directory, locks, process.kernel, process.report)
    except OSError:
        process.report("fence-failed")
        raise
    control.sendall(b"armed")
    process.report("armed")
    _wait_for_empty(events, process.kernel, process.report)
    process.report("scope-empty")
    try:
        _remove_fences(pending, process.kernel)
    except OSError:
        process.report("fence-removal-failed")
        raise
    process.report("fences-removed")
    return True


def _close_unrelated_descriptors(
    control: socket.socket, locks: tuple[int, ...], process: CustodyProcess = PROCESS
) -> None:
    """Drop pipe ends and inherited jobserver rights before custody starts.

    Examples
    --------
    The child retains only its control endpoint and the lock descriptors whose
    lifetime it protects.
    """
    keep = {control.fileno(), *locks}
    for entry in process.descriptors():
        number = entry
        if number not in keep:
            with contextlib.suppress(OSError):
                os.close(number)


def _child(
    control: socket.socket,
    directory: Path,
    locks: tuple[int, ...],
    process: CustodyProcess = PROCESS,
) -> typ.NoReturn:
    """Drop unrelated pipe ends and report failures through nonzero child status."""
    exit_status = 1
    try:
        process.setsid()
        _close_unrelated_descriptors(control, locks, process)
        process.report("offer-accepted")
        if _watch(control, directory, locks, process):
            exit_status = 0
    except OSError:
        process.report("custody-failed")
    finally:
        # Never unwind into the workload launcher, even on a signal.
        os._exit(exit_status)


type _StartFailure = typ.Literal[
    "invalid-offer",
    "unavailable",
    "socketpair-failed",
    "descriptor-collision",
    "descriptor-setup-failed",
    "fork-failed",
]


class CustodianStart(typ.NamedTuple):
    """Explicit endpoint or bounded refusal from starting custody."""

    channel: socket.socket | None
    failure: _StartFailure | None = None


def _open_custodian(
    directory: Path,
    locks: tuple[int, ...],
    *,
    process: CustodyProcess = PROCESS,
) -> CustodianStart:
    """Start an independent custodian before replacing the launcher.

    Returns
    -------
    CustodianStart
        The adapter endpoint or the operation that refused custody.
    """
    peer: socket.socket | None = None
    failure: _StartFailure = "socketpair-failed"
    try:
        guard, peer = process.socketpair()
        with guard:
            if min(guard.fileno(), peer.fileno()) < _FIRST_FD:
                failure = "descriptor-collision"
            else:
                failure = "descriptor-setup-failed"
                peer.set_inheritable(True)
                failure = "fork-failed"
                if process.fork() == 0:
                    _child(guard, directory, locks, process)
                return CustodianStart(peer)
    except OSError:
        # Keep the stage name, never the underlying error or descriptor.
        pass
    if peer is not None:
        with contextlib.suppress(OSError):
            peer.close()
    return CustodianStart(None, failure)


def start_custodian(
    environment: cabc.Mapping[str, str] | OfferKind,
    directory: Path,
    locks: tuple[int, ...],
    *,
    process: CustodyProcess = PROCESS,
) -> CustodianStart:
    """Fork a custodian and return its adapter endpoint before workload exec.

    Validate the offer once, then create the socket and child process.
    Persistent links are created only after the supervisor supplies its scope.

    Returns
    -------
    CustodianStart
        The control endpoint or a bounded refusal category.
    """
    selected = (
        environment if isinstance(environment, OfferKind) else offer_kind(environment)
    )
    if (
        not offer_is_locally_valid(selected, locks, strict=True)
        or min(locks) < _FIRST_FD
    ):
        return CustodianStart(None, "invalid-offer")
    return _open_custodian(directory, locks, process=process)
