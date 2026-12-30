"""Reclamation helpers for ordered, revalidated target deletion.

These helpers keep the safety decisions local: which candidate is safe to
remove, which order is deterministic, and whether a candidate is still stale at
the moment of deletion.

Re-reading activity and removing a directory are operating-system operations,
so both arrive as injected ports rather than as imports: the sweep wires
:func:`rust_cleanup.discovery.newest_mtime` and
:func:`rust_cleanup.removal.delete_directory` for real runs, and tests wire
fakes without patching module attributes.
"""

import dataclasses
import enum
import typing as typ

from rust_cleanup.diagnostics import (
    PROTECT_LEASE_CUSTODY_PENDING,
    PROTECT_LEASE_HELD,
    PROTECT_LEASE_UNKNOWN,
    PROTECT_RECENT,
    PROTECT_REVALIDATION_CHANGED,
    PROTECT_UNKNOWN_ACTIVITY,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import contextlib
    from pathlib import Path

    from rust_cleanup.pressure import FilesystemIdentity


class ScopeStatus(enum.Enum):
    """Live scope classification for a planned candidate.

    Attributes
    ----------
    IN_SCOPE
        The path is still the planned directory inside an effective root.
    LINK
        The directory was replaced by a symbolic link.
    UNRESOLVABLE
        The path could not be resolved, for example through a loop or a
        disappearing directory.
    OUTSIDE_ROOTS
        The canonical path no longer lies inside any effective root.
    """

    IN_SCOPE = enum.auto()
    LINK = enum.auto()
    UNRESOLVABLE = enum.auto()
    OUTSIDE_ROOTS = enum.auto()


class BuildStatus(enum.Enum):
    """Live-build ownership observed for one target.

    Attributes
    ----------
    ACTIVE
        A process in the snapshot owns the target.
    UNCERTAIN
        The snapshot or the target could not be inspected, so ownership cannot
        be ruled out.
    FREE
        No snapshot process was observed to own the target.
    """

    ACTIVE = enum.auto()
    UNCERTAIN = enum.auto()
    FREE = enum.auto()


class LeaseStatus(enum.Enum):
    """Outcome of asking a managed tree's lease.

    Attributes
    ----------
    ACQUIRED
        This caller now holds the lease. An acquisition result and a
        read-only inspection result share this value: for an inspection it
        means no holder exists, so the unit is free to acquire.
    BUSY
        Another holder has the lease, so the tree is in use.
    FENCED
        A persistent custody link keeps the tree protected after a holder's
        kernel lock is no longer visible.
    UNKNOWN
        The identity, registry, or kernel lock capability could not be
        established, so the tree must be preserved.
    """

    ACQUIRED = enum.auto()
    BUSY = enum.auto()
    FENCED = enum.auto()
    UNKNOWN = enum.auto()


def lease_protection_reason(status: LeaseStatus) -> str:
    """Classify a refused or missing lease, e.g. FENCED preserves custody.

    Callers establish successful acquisition separately. An ACQUIRED status
    without its required holder therefore retains the UNKNOWN protection.

    Returns
    -------
    str
        The stable protection reason for receipts and diagnostics.
    """
    return {
        LeaseStatus.BUSY: PROTECT_LEASE_HELD,
        LeaseStatus.FENCED: PROTECT_LEASE_CUSTODY_PENDING,
    }.get(status, PROTECT_LEASE_UNKNOWN)


class TreeLease(typ.Protocol):
    """An acquired process-lifetime lease on one managed tree."""

    def release(self) -> None:
        """Release this holder's descriptor without disturbing other holders."""


class LeaseInspector(typ.Protocol):
    """Read-only lease view used by planning."""

    def inspect(self, path: Path) -> LeaseStatus:
        """Report a managed unit's lease state without writing or locking.

        Parameters
        ----------
        path : Path
            Candidate or build directory whose managed unit is examined.

        Returns
        -------
        LeaseStatus
            Whether the unit is free, busy, or unanswerable without writing.
        """

    def inspection_pass(self) -> contextlib.AbstractContextManager[None]:
        """Scope one planning pass whose cached state cannot outlive it."""


class LeaseGuard(LeaseInspector, typ.Protocol):
    """Command-side port that can take an exclusive lease."""

    def try_exclusive(self, path: Path) -> tuple[LeaseStatus, TreeLease | None]:
        """Take the exclusive lease without waiting.

        Parameters
        ----------
        path : Path
            Candidate directory whose managed unit is claimed.

        Returns
        -------
        tuple[LeaseStatus, TreeLease | None]
            The status, and the held lease when it was acquired. The caller
            must release it.
        """


class FileIdentityGetter(typ.Protocol):
    """Read the live device and inode identity of a candidate directory."""

    def __call__(self, path: Path, /) -> FileIdentity | None:
        """Return the live identity, or ``None`` when it cannot be read.

        Parameters
        ----------
        path : Path
            Candidate directory whose identity is read without following a
            symbolic link.

        Returns
        -------
        FileIdentity | None
            The live identity, or ``None`` when the entry is gone, is not a
            directory, or cannot be inspected.
        """


class FileIdentity(typ.NamedTuple):
    """Device and inode pair identifying one directory entry.

    Attributes
    ----------
    device : int
        Device number the entry resides on.
    inode : int
        Inode number of the directory.
    """

    device: int
    inode: int


class ActiveBuildDetector(typ.Protocol):
    """Answers whether deleting a target could disrupt a live build."""

    def detect(self, target_path: Path) -> BuildStatus:
        """Return the observed ownership for ``target_path``.

        Parameters
        ----------
        target_path : Path
            Target directory checked for build ownership.

        Returns
        -------
        BuildStatus
            Active, uncertain, or free. A caller deletes only on ``FREE``.
        """


class EvidenceChecker(typ.Protocol):
    """Port reporting whether discovery would still accept a candidate."""

    def __call__(self, path: Path, /) -> str | None:
        """Return discovery's decline token for ``path``, or ``None``.

        Implementations report an uninspectable candidate as a non-``None``
        token rather than raising, so the caller receives only domain values.

        Parameters
        ----------
        path : Path
            Candidate directory about to be deleted.

        Returns
        -------
        str | None
            ``None`` when the directory is still accepted, otherwise the fixed
            omission token that now declines it.
        """


class MountCheck(typ.Protocol):
    """Port reporting whether a mount requires a directory to be kept."""

    def __call__(self, directory: Path, /) -> str | None:
        """Return the fixed reason to keep ``directory``, or ``None``.

        Parameters
        ----------
        directory : Path
            Directory about to be accepted or deleted.

        Returns
        -------
        str | None
            ``None`` only when nothing is mounted at or below the directory.
        """


class ScopeResolver(typ.Protocol):
    """Port classifying a candidate against the live filesystem and roots."""

    def __call__(self, path: Path, roots: cabc.Sequence[Path]) -> ScopeStatus:
        """Return the live scope classification for ``path``.

        Parameters
        ----------
        path : Path
            Candidate path recorded by discovery.
        roots : collections.abc.Sequence[Path]
            Canonical effective roots.

        Returns
        -------
        ScopeStatus
            Whether the candidate is still the planned directory in scope, and
            if not, which live fact displaced it.
        """


class ActivityGetter(typ.Protocol):
    """Re-read the newest artefact mtime of a target directory.

    Implementations return ``None`` when activity cannot be established
    safely; callers then treat the target as not stale rather than guessing.
    """

    def __call__(self, directory: Path, /) -> float | None:
        """Return the newest non-marker mtime, or ``None`` when unknown.

        Parameters
        ----------
        directory : Path
            Target directory whose activity is re-read.

        Returns
        -------
        float | None
            Newest artefact mtime, or ``None`` when inspection is unsafe.
        """


@dataclasses.dataclass(frozen=True, slots=True)
class TargetCandidate:
    """A cache-marked target and its activity snapshot.

    Attributes
    ----------
    path : Path
        Canonical path of the discovered target directory.
    filesystem : FilesystemIdentity
        Mounted filesystem that backs the candidate.
    last_activity : float | None
        Newest non-marker mtime, or ``None`` when inspection was unsafe.
    identity : FileIdentity | None
        Device and inode captured when the candidate was resolved, or ``None``
        for a candidate supplied without one. The reclaimer re-reads the live
        identity before deletion and preserves a replacement.
    """

    path: Path
    filesystem: FilesystemIdentity
    last_activity: float | None
    identity: FileIdentity | None = None


def candidate_order(candidate: TargetCandidate) -> tuple[float, str]:
    """Return deterministic oldest-first ordering for an eligible candidate.

    Parameters
    ----------
    candidate : TargetCandidate
        Candidate whose activity determines the sort position.

    Returns
    -------
    tuple[float, str]
        Activity time and canonical path for a deterministic sort.
    """
    activity = candidate.last_activity
    return (float("inf") if activity is None else activity), str(candidate.path)


def is_eligible(candidate: TargetCandidate, cutoff_time: float) -> bool:
    """Return whether a discovery snapshot predates the effective cutoff.

    Parameters
    ----------
    candidate : TargetCandidate
        Discovery snapshot whose activity is compared.
    cutoff_time : float
        Wall-clock time the candidate's newest activity must precede.

    Returns
    -------
    bool
        Whether discovery established inactivity before the cutoff.
    """
    return candidate.last_activity is not None and candidate.last_activity < cutoff_time


def revalidation_failure(
    candidate: TargetCandidate,
    cutoff_time: float,
    activity_getter: ActivityGetter,
) -> str | None:
    """Return why a candidate must be preserved, or ``None`` to delete it.

    The distinction matters to an operator: a build that started between
    discovery and deletion is a race, while output that merely grew old beyond
    the cutoff is routine retention. Both preserve the candidate.

    Parameters
    ----------
    candidate : TargetCandidate
        Discovery snapshot whose activity must be reconfirmed.
    cutoff_time : float
        Inactivity cutoff the candidate must still predate.
    activity_getter : ActivityGetter
        Port that re-reads the target's newest artefact mtime.

    Returns
    -------
    str | None
        A fixed protection reason, or ``None`` when deletion may proceed.
    """
    activity = activity_getter(candidate.path)
    if activity is None:
        return PROTECT_UNKNOWN_ACTIVITY
    if activity != candidate.last_activity:
        return PROTECT_REVALIDATION_CHANGED
    if activity >= cutoff_time:
        return PROTECT_RECENT
    return None
