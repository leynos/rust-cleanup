"""Filesystem measurement and identity adapters, and the deletion ports.

These adapters answer how full a filesystem is, which mounted filesystem backs
a path, and what a path's identity is. Keeping them out of
:mod:`rust_cleanup.pressure` leaves that module a pure policy table, and lets
the sweep inject fakes in tests without touching a real mount.

Deletion itself is not here: this module only declares the ports a sweep deletes
through. :mod:`rust_cleanup.removal` implements them, using
:mod:`rust_cleanup.durability` for the moves, syncs and discards, and
:mod:`rust_cleanup.freeing` when a full disk leaves no room to move anything.

The measurement adapters report an unmeasurable or unidentifiable path by
raising :class:`OSError`. Callers treat that as "unknown", which preserves
candidates instead of deleting them under a filesystem the sweep cannot see.
:func:`resolve_target` performs that translation for the discovery half of a
sweep, so canonicalizing a target and identifying its mount stay one adapter
step rather than leaking into the planner.
"""

import dataclasses
import shutil
import stat
import typing as typ

from rust_cleanup.pressure import FilesystemIdentity
from rust_cleanup.reclaim import FileIdentity

if typ.TYPE_CHECKING:
    from pathlib import Path


@dataclasses.dataclass(frozen=True, slots=True)
class ResolvedTarget:
    """One discovered target with its canonical path and backing filesystem.

    Attributes
    ----------
    path : pathlib.Path
        Canonical path of the discovered target directory.
    filesystem : FilesystemIdentity
        Mounted filesystem that backs ``path``.
    identity : FileIdentity | None
        Device and inode observed when the target was resolved. The reclaimer
        compares it again before deletion and preserves a replacement.
    """

    path: Path
    filesystem: FilesystemIdentity
    identity: FileIdentity | None = None


class LeftoverDeleter(typ.Protocol):
    """Delete what one stopped removal left held.

    The sweep calls it only under the target's exclusive lease, after its
    identity and mount checks. Failures are raised as
    :class:`~rust_cleanup.errors.CleanupError` or :class:`OSError`.
    """

    def __call__(self, holding: Path, /, *, take_target: bool) -> bool:
        """Delete the holding directory ``holding``.

        Parameters
        ----------
        holding : Path
            Holding directory with a complete marker.
        take_target : bool
            Whether an emptied target goes too; never true for a scan root.

        Returns
        -------
        bool
            Whether the target was removed.
        """
        ...


class DirectoryDeleter(typ.Protocol):
    """Remove one target directory tree.

    Implementations raise :class:`~rust_cleanup.errors.CleanupError` when the
    directory cannot be removed, which the sweep counts as a failed deletion
    and leaves to the next run.
    """

    def __call__(self, directory: Path, /) -> bool:
        """Delete ``directory`` and report that it was removed.

        Parameters
        ----------
        directory : Path
            Target directory to remove.

        Returns
        -------
        bool
            ``True`` when the directory was removed.

        Raises
        ------
        CleanupError
            If the directory cannot be removed.
        """


class UsageGetter(typ.Protocol):
    """Query the used capacity of the filesystem that backs a path.

    Implementations raise ``OSError`` when the filesystem cannot be measured,
    including when it reports a zero total capacity. The sweep treats that as
    an unmeasurable filesystem: it preserves every candidate on it and stops
    further reclamation.
    """

    def __call__(self, path: Path, /) -> float:
        """Return used capacity as a percentage for ``path``'s filesystem.

        Parameters
        ----------
        path : Path
            Path on the filesystem whose used capacity is measured.

        Returns
        -------
        float
            The filesystem's used capacity percentage.

        Raises
        ------
        OSError
            If the underlying usage query cannot measure the filesystem, or
            the filesystem reports a zero total capacity.
        """


class IdentityGetter(typ.Protocol):
    """Discover the mounted filesystem that backs a path.

    Implementations raise ``OSError`` when the path cannot be resolved or
    stat-ed. The sweep then preserves the candidate rather than guessing which
    filesystem it belongs to.
    """

    def __call__(self, path: Path, /) -> FilesystemIdentity:
        """Return canonical mount point and device identity for ``path``.

        Parameters
        ----------
        path : Path
            Path whose backing mount is identified.

        Returns
        -------
        FilesystemIdentity
            The filesystem's canonical mount point and device identity.

        Raises
        ------
        OSError
            If the path cannot be resolved or stat-ed.
        """


def usage_percent(path: Path) -> float:
    """Return used capacity as a percentage for ``path``'s filesystem.

    An unmeasurable filesystem raises ``OSError``, either from the underlying
    usage query or because the filesystem reports a zero total. Some
    pseudo-filesystems and container mounts report a zero total, and a
    percentage of that capacity would otherwise divide by zero rather than
    take the conservative unmeasured path.

    Parameters
    ----------
    path : Path
        Path on the filesystem whose used capacity is measured.

    Returns
    -------
    float
        The filesystem's used capacity percentage.

    Raises
    ------
    OSError
        If the underlying usage query cannot measure the filesystem, or the
        filesystem reports a zero total capacity.
    """
    usage = shutil.disk_usage(path)
    if usage.total == 0:
        msg = "filesystem reports zero total capacity"
        raise OSError(msg)
    return usage.used * 100 / usage.total


def filesystem_identity(path: Path) -> FilesystemIdentity:
    """Return canonical mount point and device identity for ``path``.

    An unidentifiable path propagates the ``OSError`` raised while resolving
    or stat-ing it.

    Parameters
    ----------
    path : Path
        Path whose backing mount is identified.

    Returns
    -------
    FilesystemIdentity
        The filesystem's canonical mount point and device identity.
    """
    current = path.resolve()
    device = current.stat().st_dev
    while current.parent != current and current.parent.stat().st_dev == device:
        current = current.parent
    return FilesystemIdentity(mount_point=current, device=device)


UNRESOLVED_MISSING = "missing"
UNRESOLVED_INSPECTION = "inspection-failed"


@dataclasses.dataclass(frozen=True, slots=True)
class TargetResolution:
    """Outcome of resolving and identifying one discovered target.

    Attributes
    ----------
    target : ResolvedTarget | None
        The canonical target, or ``None`` when it could not be offered.
    reason : str | None
        ``None`` for a resolved target, otherwise the fixed reason it was
        preserved: :data:`UNRESOLVED_MISSING` for a path that no longer exists,
        or :data:`UNRESOLVED_INSPECTION` for an I/O or identity failure.
    """

    target: ResolvedTarget | None
    reason: str | None


def path_identity(path: Path) -> FileIdentity | None:
    """Return the live device and inode identity of a directory.

    The entry is inspected without following a symbolic link, so a candidate
    replaced by a link is reported as having no directory identity rather than
    as the identity of whatever the link names.

    Parameters
    ----------
    path : pathlib.Path
        Directory whose identity is read.

    Returns
    -------
    FileIdentity | None
        The identity, or ``None`` when the entry is missing, is not a
        directory, or cannot be inspected.
    """
    try:
        status = path.stat(follow_symlinks=False)
    except OSError:
        return None
    if not stat.S_ISDIR(status.st_mode):
        return None
    return FileIdentity(status.st_dev, status.st_ino)


def resolve_target(target: Path, identity_getter: IdentityGetter) -> TargetResolution:
    """Return the canonical path and backing filesystem for ``target``.

    Canonicalization and mount identification are one adapter step, so the
    planner never resolves a path or interprets an adapter's ``OSError``
    itself. The canonical path is resolved once and identified as-is, so the
    path that is stored cannot diverge from the path that was identified. The
    directory's device and inode are captured at the same moment, so a later
    replacement of the path is detectable. A target that cannot be offered is
    reported with the fixed reason it was preserved, which keeps a vanished
    path distinct from an inspection failure.

    Parameters
    ----------
    target : Path
        Discovered target directory to identify.
    identity_getter : IdentityGetter
        Adapter that identifies the mounted filesystem backing a path.

    Returns
    -------
    TargetResolution
        The canonical path with its filesystem, or the reason it could not be
        offered.
    """
    try:
        canonical = target.resolve(strict=True)
    except FileNotFoundError:
        return TargetResolution(None, UNRESOLVED_MISSING)
    except OSError:
        return TargetResolution(None, UNRESOLVED_INSPECTION)
    identity = path_identity(canonical)
    if identity is None:
        return TargetResolution(None, UNRESOLVED_INSPECTION)
    try:
        filesystem = identity_getter(canonical)
    except OSError:
        return TargetResolution(None, UNRESOLVED_INSPECTION)
    if path_identity(canonical) != identity or filesystem.device != identity.device:
        # A mount or replacement appeared between the two observations. The
        # recorded inode and mount would then describe different objects, so
        # the target is preserved rather than planned under a stale policy.
        return TargetResolution(None, UNRESOLVED_INSPECTION)
    return TargetResolution(ResolvedTarget(canonical, filesystem, identity), None)
