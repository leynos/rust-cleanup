"""One-shot, producer-owned custody for the proposed Buildlimits RFC 0004."""

import contextlib
import errno
import fcntl
import os
import re
import socket
import time
import typing as typ
import uuid
from pathlib import Path

from rust_cleanup.lease_handoff import LEASE_FDS_VARIABLE, listed_descriptors

if typ.TYPE_CHECKING:
    import collections.abc as cabc

OFFER = "BUILD_RESOURCE_LEASE_FDS"
CONTROL = "BUILD_RESOURCE_LEASE_CONTROL"
_MAX_LOCKS = 16
_FIRST_FD = 3


def marker_conflicts(environment: cabc.Mapping[str, str]) -> tuple[int, ...]:
    """Collect possible lease and control numbers before reporting refusal.

    Parse even malformed envelopes conservatively. No descriptor collected
    here is trusted for custody or closed by the launcher.

    Returns
    -------
    tuple[int, ...]
        Candidate aliases to exclude from refusal-marker writes.
    """
    fields = [environment.get(name, "") for name in (OFFER, CONTROL)]
    numbers = re.findall(r"[0-9]+", ",".join(fields))
    return listed_descriptors(environment) + listed_descriptors({
        LEASE_FDS_VARIABLE: ",".join(numbers)
    })


def incompatible(environment: cabc.Mapping[str, str], *, strict: bool) -> bool:
    """Refuse nested v1 and mixed offers before opening any new descriptors.

    Returns
    -------
    bool
        True for a received neutral offer, or inherited legacy leases in v1.
    """
    return (
        OFFER in environment
        or CONTROL in environment
        or (strict and LEASE_FDS_VARIABLE in environment)
    )


def _populated(events: int) -> bool | None:
    """Read the scope through its original descriptor, never by recycled name.

    Returns
    -------
    bool | None
        None means that emptiness could not be established.

    Raises
    ------
    OSError
        On an unexpected kernel read failure.
    """
    try:
        lines = os.pread(events, 4096, 0).splitlines()
    except OSError as error:
        if error.errno == errno.ENODEV:
            return False
        raise
    if b"populated 1" in lines:
        return True
    return False if b"populated 0" in lines else None


def _scope(events: int) -> bool:
    """Require a readable cgroup v2 events descriptor for a populated scope.

    Returns
    -------
    bool
        Whether a trusted supervisor supplied a live scope.
    """
    path = Path(f"/proc/self/fd/{events}").readlink()
    return (
        path.is_relative_to("/sys/fs/cgroup")
        and path.name == "cgroup.events"
        and fcntl.fcntl(events, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY
        and _populated(events) is True
    )


def _fence(directory: Path, locks: tuple[int, ...]) -> list[Path]:
    """Pin each locked inode with a unique, crash-persistent registry link.

    Returns
    -------
    list[pathlib.Path]
        Links belonging to this invocation only.

    Raises
    ------
    OSError
        Refuse acknowledgement on any uncertain identity or persistence.
    """
    pending: list[Path] = []
    for descriptor in locks:
        source = Path(f"/proc/self/fd/{descriptor}").readlink()
        if source.parent != directory.resolve() or source.suffix != ".lock":
            msg = "unrecognized registry lock"
            raise OSError(msg)
        marker = directory / f"{source.stem}.{uuid.uuid4().hex}.pending"
        os.link(source, marker, follow_symlinks=False)
        if not os.path.samestat(marker.lstat(), os.fstat(descriptor)):
            msg = "registry lock changed"
            raise OSError(msg)
        pending.append(marker)
    registry = os.open(directory, os.O_DIRECTORY)
    try:
        os.fsync(registry)
    finally:
        os.close(registry)
    return pending


def _received_scope(control: socket.socket) -> int | None:
    """Accept only the arm packet carrying one live cgroup events handle.

    Returns
    -------
    int or None
        The accepted events descriptor, or None for a rejected offer.

    Examples
    --------
    An invalid packet or a descriptor outside cgroup v2 returns ``None`` so the
    custodian exits without acknowledging ownership.
    """
    packet, rights, flags, _ = socket.recv_fds(control, 4, 1)
    if packet != b"arm" or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
        return None
    if len(rights) != 1 or not _scope(rights[0]):
        return None
    return rights[0]


def _wait_for_empty(events: int) -> None:
    """Keep the lease fence until its original cgroup reports empty.

    Examples
    --------
    A populated scope is polled until the descriptor reports ``populated 0``.
    """
    while _populated(events) is not False:
        time.sleep(0.1)


def _remove_fences(pending: list[Path]) -> None:
    """Remove this custodian's persistent lock links after scope completion.

    Examples
    --------
    Each path recorded by ``_fence`` is unlinked once the original scope is
    known to be empty.
    """
    for marker in pending:
        marker.unlink()


def _watch(control: socket.socket, directory: Path, locks: tuple[int, ...]) -> None:
    """Hold until the original scope empties, failing closed on ambiguity."""
    events = _received_scope(control)
    if events is None:
        return
    pending = _fence(directory, locks)
    control.sendall(b"armed")
    _wait_for_empty(events)
    _remove_fences(pending)


def _close_unrelated_descriptors(
    control: socket.socket, locks: tuple[int, ...]
) -> None:
    """Drop pipe ends and inherited jobserver rights before custody starts.

    Examples
    --------
    The child retains only its control endpoint and the lock descriptors whose
    lifetime it protects.
    """
    keep = {control.fileno(), *locks}
    for entry in tuple(Path("/proc/self/fd").iterdir()):
        number = int(entry.name)
        if number not in keep:
            with contextlib.suppress(OSError):
                os.close(number)


def _child(
    control: socket.socket, directory: Path, locks: tuple[int, ...]
) -> typ.NoReturn:
    """Drop unrelated pipe ends and jobserver rights before waiting for arm."""
    try:
        os.setsid()
        _close_unrelated_descriptors(control, locks)
        _watch(control, directory, locks)
    finally:
        # Never unwind into the workload launcher, even on a signal.
        os._exit(0)


def offer(
    environment: cabc.Mapping[str, str], directory: Path, locks: tuple[int, ...]
) -> socket.socket | None:
    """Start an independent custodian before replacing the launcher.

    Returns
    -------
    socket.socket | None
        Inheritable endpoint for the verified adapter, or None on refusal.
    """
    if not _offer_has_valid_locks(environment, locks):
        return None
    try:
        guard, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with guard:
            if min(guard.fileno(), peer.fileno()) < _FIRST_FD:
                peer.close()
                return None
            peer.set_inheritable(True)
            if os.fork() == 0:
                _child(guard, directory, locks)
    except OSError:
        return None
    return peer


def _offer_has_valid_locks(
    environment: cabc.Mapping[str, str], locks: tuple[int, ...]
) -> bool:
    """Validate the bounded unique lock descriptors for one strict offer.

    Returns
    -------
    bool
        Whether the locks and execution environment permit a strict offer.

    Examples
    --------
    An empty descriptor tuple is refused before socket or process creation.
    """
    if not 0 < len(locks) <= _MAX_LOCKS or min(locks) < _FIRST_FD:
        return False
    return len(set(locks)) == len(locks) and not incompatible(environment, strict=True)
