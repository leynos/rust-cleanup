"""Owner-controlled lease registry backing process-lifetime build leases.

The registry is a private directory of persistent lock files, one per managed
reclamation unit, keyed by a digest of the unit's canonical path. It lives
under the per-user state directory, outside the trees the cleaner deletes.
Lock files are opened without following links, checked for regular-file kind
and ownership, and locked with the kernel's ``flock`` primitive. A lock is
released when the last descriptor referring to its open file description is
closed, which is what ties protection to process lifetime rather than to a
timestamp, a PID, or a heartbeat.

A file is created once and never truncated, unlinked, or rotated while clients
may use it. A ``.unit`` sidecar records the canonical path the digest stands
for, so an operator can resolve an identifier without recomputing hashes. A
versioned marker file makes an incompatible registry visible: participants
that do not share the same marker content must not operate together.

Shared leases are held by managed builds; the cleaner takes the matching
exclusive lease without waiting. ``flock`` reports an incompatible holder as
``EWOULDBLOCK``, and any unsupported or unreadable capability is reported as
unknown rather than as free, so the cleaner preserves the tree.
"""

import contextlib
import dataclasses
import errno
import fcntl
import hashlib
import os
import stat
import typing as typ

from rust_cleanup.errors import CleanupError
from rust_cleanup.lease_identity import reclaim_unit
from rust_cleanup.private_directory import prepare_private_directory
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.state import default_state_path

if typ.TYPE_CHECKING:
    from pathlib import Path

REGISTRY_DIR_NAME = "leases"
MARKER_NAME = "registry-v1"
MARKER_CONTENT = "rust-cleanup lease registry version 1\n"
LOCK_SUFFIX = ".lock"
UNIT_SUFFIX = ".unit"

# ``flock`` reports an incompatible holder as ``EWOULDBLOCK``, which is
# ``EAGAIN`` on Linux. Every other error - an unsupported mount, an exhausted
# lock table, a bad descriptor - leaves the question unanswered.
_HELD_ERRNOS = frozenset({errno.EWOULDBLOCK, errno.EAGAIN})


def default_registry_path() -> Path:
    """Return the registry location beside the persisted cleanup state.

    Returns
    -------
    pathlib.Path
        A per-user directory outside the default scan roots.
    """
    return default_state_path().parent / REGISTRY_DIR_NAME


@dataclasses.dataclass(slots=True)
class Lease:
    """One acquired lease and the descriptor that keeps it alive.

    Attributes
    ----------
    descriptor : int
        Open file descriptor holding the ``flock``.
    unit : pathlib.Path
        Managed unit the lease covers.
    """

    descriptor: int
    unit: Path
    _released: bool = dataclasses.field(default=False)

    def release(self) -> None:
        """Close this holder's descriptor, releasing its lock when last closed.

        The descriptor belongs only to this acquisition, so closing it cannot
        release a shared lock another process legitimately holds.
        """
        if self._released:
            return
        self._released = True
        os.close(self.descriptor)

    def __enter__(self) -> Lease:
        """Return this already-acquired lease.

        Returns
        -------
        Lease
            This lease.
        """
        return self

    def __exit__(self, *_exc_info: object) -> None:
        """Release the lease however the guarded block ends."""
        self.release()


def _digest(unit: Path) -> str:
    """Return the stable digest naming one managed unit.

    Returns
    -------
    str
        Hex-encoded SHA-256 of the canonical unit path bytes.
    """
    return hashlib.sha256(os.fsencode(str(unit))).hexdigest()


class LeaseRegistry:
    """Acquire shared or exclusive leases for managed reclamation units.

    Attributes
    ----------
    directory : pathlib.Path
        Private registry directory holding the marker, lock files, and their
        unit sidecars.
    """

    def __init__(self, directory: Path | None = None) -> None:
        """Bind the registry directory, defaulting beside the cleanup state.

        Parameters
        ----------
        directory : pathlib.Path | None, default=None
            Registry directory. ``None`` selects :func:`default_registry_path`.
        """
        self.directory = directory or default_registry_path()

    def probe(self, path: Path) -> LeaseStatus:
        """Momentarily take the exclusive lease and release it.

        Parameters
        ----------
        path : pathlib.Path
            Candidate or build directory whose managed unit is examined.

        Returns
        -------
        LeaseStatus
            ``ACQUIRED`` when the probe obtained and released the lease,
            ``BUSY`` when another holder has it, and ``UNKNOWN`` when the
            question could not be answered.
        """
        status, lease = self.try_exclusive(path)
        if lease is not None:
            lease.release()
        return status

    def try_exclusive(self, path: Path) -> tuple[LeaseStatus, Lease | None]:
        """Take the exclusive lease for ``path`` without waiting.

        Parameters
        ----------
        path : pathlib.Path
            Candidate directory whose managed unit is claimed.

        Returns
        -------
        tuple[LeaseStatus, Lease | None]
            The status, and the held lease when it was acquired.
        """
        return self._acquire(path, fcntl.LOCK_EX, wait=False)

    def acquire_shared(
        self, path: Path, *, wait: bool = True
    ) -> tuple[LeaseStatus, Lease | None]:
        """Take the shared lease for ``path``.

        Parameters
        ----------
        path : pathlib.Path
            Build directory whose managed unit is leased.
        wait : bool, default=True
            Whether to block until an exclusive holder releases the unit. A
            managed build waits before touching its tree; a non-blocking
            caller treats a busy unit as a refusal to start.

        Returns
        -------
        tuple[LeaseStatus, Lease | None]
            The status, and the held lease when it was acquired.
        """
        return self._acquire(path, fcntl.LOCK_SH, wait=wait)

    def _acquire(
        self, path: Path, operation: int, *, wait: bool
    ) -> tuple[LeaseStatus, Lease | None]:
        """Map ``path`` to its unit and acquire one lease.

        Returns
        -------
        tuple[LeaseStatus, Lease | None]
            The status, and the held lease when it was acquired.
        """
        try:
            unit = reclaim_unit(path)
        except CleanupError:
            return LeaseStatus.UNKNOWN, None
        if not self._is_usable():
            return LeaseStatus.UNKNOWN, None
        descriptor = self._open_lock(unit)
        if descriptor is None:
            return LeaseStatus.UNKNOWN, None
        status = _flock(descriptor, operation, wait=wait)
        if status is not LeaseStatus.ACQUIRED:
            os.close(descriptor)
            return status, None
        return LeaseStatus.ACQUIRED, Lease(descriptor, unit)

    def _is_usable(self) -> bool:
        """Return whether the registry is private, owned, and versioned.

        Returns
        -------
        bool
            Whether the registry can hold leases for this account.
        """
        if not prepare_private_directory(self.directory):
            return False
        return self._has_compatible_marker()

    def _has_compatible_marker(self) -> bool:
        """Return whether the registry carries the expected version marker.

        Returns
        -------
        bool
            Whether the marker matches this version exactly.
        """
        marker = self.directory / MARKER_NAME
        try:
            return marker.read_text(encoding="utf-8") == MARKER_CONTENT
        except FileNotFoundError:
            return _create_marker(marker)
        except OSError, UnicodeError:
            return False

    def _open_lock(self, unit: Path) -> int | None:
        """Open and validate the persistent lock file for ``unit``.

        Returns
        -------
        int | None
            A validated descriptor, or ``None`` when the entry is unsafe.
        """
        path = self.directory / f"{_digest(unit)}{LOCK_SUFFIX}"
        try:
            descriptor = os.open(
                path,
                os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,
            )
        except OSError:
            return None
        try:
            status = os.fstat(descriptor)
            if not stat.S_ISREG(status.st_mode) or status.st_uid != os.geteuid():
                os.close(descriptor)
                return None
            os.fchmod(descriptor, 0o600)
        except OSError:
            os.close(descriptor)
            return None
        self._publish_unit(unit)
        return descriptor

    def _publish_unit(self, unit: Path) -> None:
        """Record the unit path beside its digest, once and never round-robin.

        The sidecar is advisory: failing to write it cannot make the lease
        unsafe, so the failure is ignored and the lock file alone governs.
        """
        sidecar = self.directory / f"{_digest(unit)}{UNIT_SUFFIX}"
        try:
            descriptor = os.open(
                sidecar,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,
            )
        except OSError:
            return
        try:
            with contextlib.suppress(OSError):
                os.write(descriptor, os.fsencode(str(unit)) + b"\n")
        finally:
            os.close(descriptor)


def _create_marker(marker: Path) -> bool:
    """Create the version marker once, accepting a concurrent creator.

    Returns
    -------
    bool
        Whether the marker now has this version's content.
    """
    try:
        descriptor = os.open(
            marker,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
        )
    except FileExistsError:
        try:
            return marker.read_text(encoding="utf-8") == MARKER_CONTENT
        except OSError, UnicodeError:
            return False
    except OSError:
        return False
    try:
        os.write(descriptor, MARKER_CONTENT.encode())
    except OSError:
        return False
    else:
        return True
    finally:
        os.close(descriptor)


def _flock(descriptor: int, operation: int, *, wait: bool) -> LeaseStatus:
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
