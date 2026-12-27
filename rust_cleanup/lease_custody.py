"""Producer-owned custody for the ratified Buildlimits RFC 0004.

The launcher offers leases before exec. A custodian receives a cgroup events
handle, creates persistent registry fences, then acknowledges launch. It
retains the original lock descriptors and removes its own fences only after
the original scope empties. Unknown state preserves the fences.
"""

import contextlib
import os
import typing as typ

from rust_cleanup.custody_fences import _fence, _remove_fences
from rust_cleanup.custody_process import PROCESS, CustodyProcess
from rust_cleanup.custody_protocol import CONTROL as CONTROL
from rust_cleanup.custody_protocol import OFFER as OFFER
from rust_cleanup.custody_protocol import _received_scope, offer_is_locally_valid
from rust_cleanup.custody_protocol import incompatible as incompatible
from rust_cleanup.custody_protocol import marker_conflicts as marker_conflicts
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
    events = _received_scope(control, process.kernel)
    if events is None:
        process.report("arm-rejected")
        return False
    try:
        pending = _fence(directory, locks, process.kernel)
    except OSError:
        process.report("fence-failed")
        raise
    control.sendall(b"armed")
    process.report("armed")
    _wait_for_empty(events, process.kernel)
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


def offer(
    environment: cabc.Mapping[str, str],
    directory: Path,
    locks: tuple[int, ...],
    *,
    process: CustodyProcess = PROCESS,
) -> socket.socket | None:
    """Start an independent custodian before replacing the launcher.

    Returns
    -------
    socket.socket | None
        Inheritable endpoint for the verified adapter, or None on refusal.
    """
    if not offer_is_locally_valid(environment, locks):
        return None
    try:
        guard, peer = process.socketpair()
        with guard:
            if min(guard.fileno(), peer.fileno()) < _FIRST_FD:
                peer.close()
                return None
            peer.set_inheritable(True)
            if process.fork() == 0:
                _child(guard, directory, locks, process)
    except OSError:
        return None
    return peer


class CustodianStart(typ.NamedTuple):
    """Explicit endpoint or bounded refusal from starting custody."""

    channel: socket.socket | None
    failure: typ.Literal["invalid-offer", "unavailable"] | None = None


def start_custodian(
    environment: cabc.Mapping[str, str], directory: Path, locks: tuple[int, ...]
) -> CustodianStart:
    """Fork a custodian and return its adapter endpoint before workload exec.

    This explicit command name is used by new callers. ``offer`` remains the
    compatibility interface. Both create persistent links only after arm.

    Returns
    -------
    CustodianStart
        The control endpoint or a bounded refusal category.
    """
    if not offer_is_locally_valid(environment, locks):
        return CustodianStart(None, "invalid-offer")
    peer = offer(environment, directory, locks)
    return CustodianStart(peer, None if peer is not None else "unavailable")
