"""Reclamation helpers for ordered, revalidated target deletion.

These helpers keep the safety decisions local: which candidate is safe to
remove, which order is deterministic, and whether a candidate is still stale at
the moment of deletion.

Re-reading activity and removing a directory are operating-system operations,
so both arrive as injected ports rather than as imports: the sweep wires
:func:`rust_cleanup.discovery.newest_mtime` and
:func:`rust_cleanup.filesystem.delete_directory` for real runs, and tests wire
fakes without patching module attributes.
"""

import dataclasses
import enum
import typing as typ

from rust_cleanup.diagnostics import (
    PROTECT_RECENT,
    PROTECT_REVALIDATION_CHANGED,
    PROTECT_UNKNOWN_ACTIVITY,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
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
    """

    path: Path
    filesystem: FilesystemIdentity
    last_activity: float | None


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
