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
import fcntl
import os
import stat
import time
import typing as typ

from rust_cleanup.errors import CleanupError
from rust_cleanup.lease_handle import Lease
from rust_cleanup.lease_identity import canonical_path, reclaim_unit
from rust_cleanup.lease_inspection import (
    inspect_lock,
    lock_table_identities,
    readable_registry,
)
from rust_cleanup.lease_lock import close_all as _close_all
from rust_cleanup.lease_lock import flock_descriptor as _flock
from rust_cleanup.lease_lock import inside as _inside
from rust_cleanup.lease_marker import (
    MARKER_CONTENT,
    MARKER_NAME,
    create_marker_at,
    read_marker_at,
)
from rust_cleanup.lease_sidecar import digest, publish_unit
from rust_cleanup.private_directory import open_private_directory
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.state import default_state_path

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

REGISTRY_DIR_NAME = "leases"
LOCK_SUFFIX = ".lock"

__all__ = [
    "LOCK_SUFFIX",
    "MARKER_CONTENT",
    "MARKER_NAME",
    "REGISTRY_DIR_NAME",
    "Lease",
    "LeaseRegistry",
    "default_registry_path",
]


def default_registry_path() -> Path:
    """Return the registry location beside the persisted cleanup state.

    Returns
    -------
    pathlib.Path
        A per-user directory outside the default scan roots.
    """
    return default_state_path().parent / REGISTRY_DIR_NAME


class LeaseRegistry:
    """Acquire shared or exclusive leases for managed reclamation units.

    Attributes
    ----------
    directory : pathlib.Path
        Private registry directory holding the marker, lock files, and their
        unit sidecars.
    """

    def __init__(
        self,
        directory: Path | None = None,
        *,
        monotonic: cabc.Callable[[], float] | None = None,
        on_unpublished: cabc.Callable[[str, str], None] | None = None,
    ) -> None:
        """Bind the registry directory, defaulting beside the cleanup state.

        Parameters
        ----------
        directory : pathlib.Path | None, default=None
            Registry directory. ``None`` selects :func:`default_registry_path`.
        monotonic : collections.abc.Callable[[], float] | None, default=None
            Clock for the planning-pass lock-table cache. ``None`` selects
            :func:`time.monotonic`.
        on_unpublished : collections.abc.Callable[[str, str], None] | None
            Told of a unit sidecar that could not be published. ``None`` says
            nothing, as a build's launcher must.
        """
        self.directory = directory or default_registry_path()
        self._monotonic = monotonic or time.monotonic
        self._on_unpublished = on_unpublished
        self._lock_table_cache: tuple[float, frozenset[str] | None] | None = None
        self._inspection_active = False

    def inspect(self, path: Path) -> LeaseStatus:
        """Report the lease state without creating or locking anything.

        Planning is a query. This method therefore never creates the registry,
        marker, lock file, or unit sidecar, and never takes a ``flock``. It
        reads the kernel's lock table for the existing lock file instead. A
        missing registry cannot conceal a held lock, because a lock requires
        the lock file; an existing but unusable registry is unknown.

        Parameters
        ----------
        path : pathlib.Path
            Candidate or build directory whose managed unit is examined.

        Returns
        -------
        LeaseStatus
            ``ACQUIRED`` when no holder exists, ``BUSY`` when any shared or
            exclusive holder holds the unit, and ``UNKNOWN`` when the question
            cannot be answered without writing.
        """
        located = self._locate(path)
        if located is None:
            return LeaseStatus.UNKNOWN
        unit, _candidate, _registry = located
        if not os.path.lexists(self.directory):
            return LeaseStatus.ACQUIRED
        if not readable_registry(self.directory):
            return LeaseStatus.UNKNOWN
        return inspect_lock(
            self.directory / f"{digest(unit)}{LOCK_SUFFIX}",
            self._lock_table(),
        )

    def _invalidate_lock_table(self) -> None:
        """Discard the cached lock-table snapshot after a local change."""
        self._lock_table_cache = None

    @contextlib.contextmanager
    def inspection_pass(self) -> cabc.Generator[None]:
        """Scope one planning pass that may reuse a lock-table snapshot.

        Yields
        ------
        None
            While the cached snapshot is available to ``inspect``.
        """
        self._inspection_active = True
        self._lock_table_cache = None
        try:
            yield
        finally:
            self._inspection_active = False
            self._lock_table_cache = None

    def _lock_table(self) -> frozenset[str] | None:
        """Return the lock-table snapshot for this planning pass.

        Repeated lookups within the same second reuse one read, so a pass
        over many candidates parses the table once rather than per candidate.

        Returns
        -------
        frozenset[str] | None
            The holder identities, or ``None`` when unreadable.
        """
        if not self._inspection_active:
            return lock_table_identities()
        now = self._monotonic()
        cache = self._lock_table_cache
        if cache is not None and now - cache[0] < 1.0:
            return cache[1]
        identities = lock_table_identities()
        self._lock_table_cache = (now, identities)
        return identities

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
        located = self._locate(path)
        if located is None:
            return LeaseStatus.UNKNOWN, None
        unit, candidate, registry = located
        if operation == fcntl.LOCK_EX and _inside(registry, candidate):
            # Deleting this candidate would remove the registry, letting a new
            # inode replace the lock while this descriptor is still held. Only
            # an exclusive (deletion) acquisition refuses for this reason; a
            # build legitimately leases ancestors such as the filesystem root.
            return LeaseStatus.UNKNOWN, None
        targets = (
            (unit,)
            if operation == fcntl.LOCK_EX
            else tuple(dict.fromkeys((unit, candidate)))
        )
        directory_fd = self._prepare_registry()
        if directory_fd is None:
            return LeaseStatus.UNKNOWN, None
        try:
            status, descriptors = self._lock_targets(
                targets, operation, wait=wait, directory_fd=directory_fd
            )
        finally:
            with contextlib.suppress(OSError):
                os.close(directory_fd)
        if status is not LeaseStatus.ACQUIRED or not descriptors:
            return status, None
        return LeaseStatus.ACQUIRED, Lease(
            descriptors[0],
            unit,
            self._invalidate_lock_table,
            extra_descriptors=tuple(descriptors[1:]),
        )

    def _lock_targets(
        self,
        targets: tuple[Path, ...],
        operation: int,
        *,
        wait: bool,
        directory_fd: int,
    ) -> tuple[LeaseStatus, list[int]]:
        """Lock every target, releasing a partial acquisition on failure.

        Returns
        -------
        tuple[LeaseStatus, list[int]]
            The status and the held descriptors.
        """
        descriptors: list[int] = []
        for target in targets:
            descriptor = self._open_lock(target, directory_fd)
            if descriptor is None:
                _close_all(descriptors)
                return LeaseStatus.UNKNOWN, []
            try:
                publish_unit(
                    self.directory,
                    target,
                    directory_fd=directory_fd,
                    on_failure=self._on_unpublished,
                )
                status = _flock(descriptor, operation, wait=wait)
                # Check after locking so a concurrent custodian cannot arm
                # between the link count sample and exclusive acquisition.
                if operation == fcntl.LOCK_EX and os.fstat(descriptor).st_nlink > 1:
                    status = LeaseStatus.BUSY
            except BaseException:
                os.close(descriptor)
                _close_all(descriptors)
                raise
            if status is not LeaseStatus.ACQUIRED:
                os.close(descriptor)
                _close_all(descriptors)
                return status, []
            descriptors.append(descriptor)
        return LeaseStatus.ACQUIRED, descriptors

    def _locate(self, path: Path) -> tuple[Path, Path, Path] | None:
        """Return the unit, candidate, and registry paths.

        Returns
        -------
        tuple[pathlib.Path, pathlib.Path, pathlib.Path] | None
            The managed unit, canonical candidate, and canonical registry, or
            ``None`` when the identity cannot be resolved.
        """
        try:
            unit = reclaim_unit(path)
            candidate = canonical_path(path)
            registry = canonical_path(self.directory)
        except CleanupError:
            return None
        return unit, candidate, registry

    def _prepare_registry(self) -> int | None:
        """Create, tighten, and open the private registry.

        The command path may create the directory and marker; the planning
        query never calls this method. Every entry that follows is created
        relative to the returned descriptor, so a pathname swap cannot move
        the registry between validation and use.

        Returns
        -------
        int | None
            An open registry descriptor, or ``None`` when it is unusable.
        """
        descriptor = open_private_directory(self.directory)
        if descriptor is None:
            return None
        if not self._ensure_marker(descriptor):
            os.close(descriptor)
            return None
        return descriptor

    @staticmethod
    def _ensure_marker(directory_fd: int) -> bool:
        """Return whether the version marker matches, creating it if absent.

        Returns
        -------
        bool
            Whether the marker matches this version exactly.
        """
        content = read_marker_at(directory_fd)
        if content == MARKER_CONTENT:
            return True
        if content is not None:
            return False
        return create_marker_at(directory_fd)

    @staticmethod
    def _open_lock(unit: Path, directory_fd: int) -> int | None:
        """Open and validate the persistent lock, tightening its mode.

        Returns
        -------
        int | None
            A validated descriptor, or ``None`` when the entry is unsafe.
        """
        name = f"{digest(unit)}{LOCK_SUFFIX}"
        try:
            descriptor = os.open(
                name,
                os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,
                dir_fd=directory_fd,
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
        return descriptor
