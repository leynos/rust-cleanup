"""Contracts for the combined target and artefact cleanup of design section 11.

Fixed tokens are in :mod:`rust_cleanup.artefact_vocabulary`. The command uses
only :class:`TargetInventory` and the reason it carries, for a target's
activity. Nothing here reads a filesystem, takes a lock, or deletes.
"""

import collections
import dataclasses
import itertools
import typing as typ

from rust_cleanup.artefact_vocabulary import (
    FileType,
    GroupLayout,
    GroupState,
    PreservationReason,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from rust_cleanup.pressure import FilesystemIdentity

SECONDS_PER_DAY = 86_400
# Bounds of one batch of groups under one build-tree lease.
BATCH_MAX_GROUPS = 512
BATCH_MAX_HOLD_SECONDS = 5.0


@dataclasses.dataclass(frozen=True, slots=True)
class ArtefactPolicy:
    """The artefact strategy's settings; ages are whole days in every mode."""

    enabled: bool = True
    stale_after_days: int = 2

    def __post_init__(self) -> None:
        """Reject a limit that is not a positive whole number of days.

        Raises
        ------
        ValueError
            If the limit is not a positive integer.
        """
        days = self.stale_after_days
        if type(days) is not int or days <= 0:
            msg = f"invalid artefact age {days!r}; use a positive number of whole days"
            raise ValueError(msg)


DEFAULT_ARTEFACT_POLICY = ArtefactPolicy()


def path_order(path: str) -> str:
    """Give the key that orders relative paths component by component.

    Parameters
    ----------
    path : str
        A POSIX relative path.

    Returns
    -------
    str
        The path with ``/`` replaced by NUL, which sorts before any character
        a name can hold.

    Examples
    --------
    >>> sorted(["a-b", "a/c", "a"], key=path_order)
    ['a', 'a/c', 'a-b']
    """
    return path.replace("/", "\0")


@dataclasses.dataclass(frozen=True, slots=True)
class Member:
    """One file or directory of a target, as one ``lstat`` saw it.

    Everything but ``atime_ns`` is its identity, to be compared again before it
    is removed. The access time is evidence of use, which a read moves.
    ``nlink`` counts the names of the inode; 0, the default, is not known, and
    keeps a group as a second name would.
    """

    relative_path: str
    file_type: FileType
    device: int
    inode: int
    size: int
    mtime_ns: int
    ctime_ns: int
    atime_ns: int = 0
    nlink: int = 0

    def __post_init__(self) -> None:
        """Refuse a path that leaves the target, as :meth:`check_path` does."""
        self.check_path(self.relative_path)

    @staticmethod
    def check_path(path: str) -> None:
        """Refuse a path that does not stay below where it starts.

        Parameters
        ----------
        path : str
            A POSIX relative path. A name that is not UTF-8 may hold surrogate
            escapes, as Python decodes it.

        Raises
        ------
        ValueError
            If it is empty or absolute, holds a NUL, or has a part that is
            empty, ``.``, or ``..``.

        Examples
        --------
        >>> Member.check_path("debug/deps/libp.rlib")
        """
        if "\0" in path or any(part in {"", ".", ".."} for part in path.split("/")):
            msg = f"not a confined relative path: {path!r}"
            raise ValueError(msg)


@dataclasses.dataclass(frozen=True, slots=True)
class UseEvidence:
    """The observed times that date a group, as ADR 001 rules.

    ``fingerprint_times`` pairs each fingerprint child's access and modification
    times. A directory that groups share is no evidence about one of them, so
    it has no place in ``own_directory_mtimes``.
    """

    fingerprint_times: tuple[tuple[float, float], ...] = ()
    own_directory_mtimes: tuple[float, ...] = ()

    @property
    def last_used(self) -> float | None:
        """The latest time, or ``None`` without a fingerprint child."""
        if not self.fingerprint_times:
            return None
        children = itertools.chain.from_iterable(self.fingerprint_times)
        return max(*children, *self.own_directory_mtimes)


@dataclasses.dataclass(frozen=True, slots=True)
class ArtefactGroup:
    """One profile-local fingerprint group and the evidence to revalidate it.

    ``roots`` are the group's top-level members, relative to the target, in
    path order. Their descendants belong to it too: ``digest``, ``entries``,
    ``logical_bytes``, and ``links`` cover them all, as
    :func:`rust_cleanup.artefact_manifest.manifest_of` gives them.
    """

    target: Path
    profile: PurePosixPath
    hash: str
    layout: GroupLayout
    last_used: float
    roots: tuple[str, ...] = ()
    digest: bytes = b""
    entries: int = 0
    logical_bytes: int = 0
    links: tuple[tuple[str, ...], ...] = ()

    def __post_init__(self) -> None:
        """Refuse top-level paths that are unsafe, repeated, or out of order.

        Raises
        ------
        ValueError
            If a path is not confined, or the paths do not strictly increase.
        """
        for root in self.roots:
            Member.check_path(root)
        for before, after in itertools.pairwise(map(path_order, self.roots)):
            if before >= after:
                msg = "a group names each top-level member once, in path order"
                raise ValueError(msg)


def order_key(
    group: ArtefactGroup,
) -> tuple[float, Path, PurePosixPath, str, str]:
    """Give the key of the planning order: oldest first, then where it is.

    Parameters
    ----------
    group : ArtefactGroup
        A candidate group.

    Returns
    -------
    tuple[float, pathlib.Path, pathlib.PurePosixPath, str, str]
        Last use, target, profile, and hash; the layout settles a tie. Paths
        compare component by component.
    """
    return (group.last_used, group.target, group.profile, group.hash, group.layout)


@dataclasses.dataclass(frozen=True, slots=True)
class PreservedEntry:
    """A profile or entry that yields no group, and why."""

    # A pure path is a value: nothing asks the filesystem about it.
    relative_path: PurePosixPath
    reason: PreservationReason


@dataclasses.dataclass(frozen=True, slots=True)
class TargetInventory:
    """One target's whole activity and whatever partial evidence it supplied.

    ``newest_mtime`` is ``None`` when activity could not be established and
    negative infinity for an empty target. ``groups`` holds candidates only:
    ``preserved_groups`` counts by reason only those that age selects and
    something keeps, their records dropped: a recent group is kept too, and is
    not counted. ``preserved`` lists some of the entries that yield no group, and
    ``preserved_entries`` counts all of them by reason.
    ``unusable_mounts`` names each mount whose access times kept a group, for a
    person to act on; it must not reach structured events.
    """

    target: Path
    newest_mtime: float | None
    groups: tuple[ArtefactGroup, ...] = ()
    preserved: tuple[PreservedEntry, ...] = ()
    unavailable: PreservationReason | None = None
    preserved_groups: tuple[tuple[PreservationReason, int], ...] = ()
    unusable_mounts: tuple[tuple[Path, PreservationReason], ...] = ()
    preserved_entries: tuple[tuple[PreservationReason, int], ...] = ()

    def __post_init__(self) -> None:
        """Refuse candidates from an inventory that says it has no evidence.

        Raises
        ------
        ValueError
            If groups accompany a reason for unavailable evidence.
        """
        if self.unavailable is not None and self.groups:
            msg = "unavailable partial evidence cannot supply groups"
            raise ValueError(msg)


@dataclasses.dataclass(frozen=True, slots=True)
class WholeTargetOperation:
    """Deletion of one whole target directory."""

    target: Path


@dataclasses.dataclass(frozen=True, slots=True)
class OperationPlan:
    """One filesystem's operations, each sequence in execution order.

    The planner supplies canonical paths; only their names are compared here. A
    group under a whole target is refused, but avoiding repeated groups and
    nested whole targets is also the planner's duty.
    """

    filesystem: FilesystemIdentity
    whole: tuple[WholeTargetOperation, ...] = ()
    groups: tuple[ArtefactGroup, ...] = ()

    def __post_init__(self) -> None:
        """Refuse a group at or below a whole-target operation.

        Raises
        ------
        ValueError
            If a group would duplicate part of a whole-target deletion.
        """
        for group in self.groups:
            if any(group.target.is_relative_to(item.target) for item in self.whole):
                msg = "a group cannot lie inside a whole-target operation"
                raise ValueError(msg)


@dataclasses.dataclass(frozen=True, slots=True)
class GroupDisposition:
    """The single record of one group in a preview or a run.

    ``estimated_bytes`` is a logical size, never a measure of space freed.
    """

    group: ArtefactGroup
    state: GroupState
    reason: PreservationReason | None = None
    completed_members: tuple[PurePosixPath, ...] = ()
    estimated_bytes: int = 0

    def __post_init__(self) -> None:
        """Refuse a record whose state, reason, and members contradict.

        Raises
        ------
        ValueError
            If a reason or removed member is missing or misplaced.
        """
        preserved = self.state is GroupState.PRESERVED
        unattempted = preserved or self.state is GroupState.PLANNED
        misplaced_members = unattempted and bool(self.completed_members)
        # A failed record may say why; a preserved one must.
        unexplained = preserved and self.reason is None
        attempted_well = self.state in {GroupState.PLANNED, GroupState.COMPLETED}
        misplaced_reason = attempted_well and self.reason is not None
        misplaced = misplaced_reason or misplaced_members
        if unexplained or misplaced:
            msg = f"contradictory disposition for a {self.state} group"
            raise ValueError(msg)


@dataclasses.dataclass(frozen=True, slots=True)
class GroupCounts:
    """Counters derived from dispositions, separate from target counters.

    A target is affected when a group is planned or completed, or when a failed
    attempt removed members.
    """

    planned: int
    completed: int
    failed: int
    preserved: int
    completed_member_paths: int
    affected_retained_targets: int

    @classmethod
    def from_dispositions(cls, records: cabc.Iterable[GroupDisposition]) -> GroupCounts:
        """Count one record per group.

        Returns
        -------
        GroupCounts
            The derived counters.

        Raises
        ------
        ValueError
            If two records name one group.
        """
        records = tuple(records)
        named = {
            (r.group.target, r.group.profile, r.group.layout, r.group.hash)
            for r in records
        }
        if len(named) != len(records):
            msg = "a group has more than one disposition"
            raise ValueError(msg)
        states = collections.Counter(record.state for record in records)
        return cls(
            planned=states[GroupState.PLANNED],
            completed=states[GroupState.COMPLETED],
            failed=states[GroupState.FAILED],
            preserved=states[GroupState.PRESERVED],
            completed_member_paths=sum(len(r.completed_members) for r in records),
            affected_retained_targets=len({
                r.group.target
                for r in records
                if r.completed_members
                or r.state in {GroupState.PLANNED, GroupState.COMPLETED}
            }),
        )


def is_artefact_eligible(
    use: UseEvidence, now: float, policy: ArtefactPolicy
) -> bool | None:
    """Apply the age rule: an age equal to the limit is eligible.

    Parameters
    ----------
    use : UseEvidence
        The group's observed times in seconds.
    now : float
        The invocation's captured time in seconds.
    policy : ArtefactPolicy
        The settings that supply the limit.

    Returns
    -------
    bool | None
        ``None`` when the age is unknown, which a caller preserves. A future time
        counts as age zero.
    """
    if use.last_used is None:
        return None
    return max(0.0, now - use.last_used) >= policy.stale_after_days * SECONDS_PER_DAY
