"""Assemble a target's inventory, keeping records only for what may be removed.

A *candidate* is a group that age selects and that nothing else preserves. Every
other group that age selects is counted by reason, and its listing dropped, so
that memory grows with candidates and not with the files of every target. A run
holds the candidates of all its targets at once, so :class:`GroupBudget` bounds
them across the run, keeping the oldest.

Nothing here removes anything; in the command, only a dry run's preview calls it.
"""

import collections
import dataclasses
import heapq
import sys
import typing as typ
from pathlib import PurePosixPath

from rust_cleanup.artefact_contracts import (
    ArtefactGroup,
    ArtefactPolicy,
    TargetInventory,
    is_artefact_eligible,
    order_key,
)
from rust_cleanup.artefact_kinds import unit_reason
from rust_cleanup.artefact_layout import find_groups
from rust_cleanup.artefact_manifest import manifest_of
from rust_cleanup.artefact_vocabulary import (
    CERTIFIED_LOCKS,
    FileType,
    MountClass,
    PreservationReason,
    lock_file_shortfall,
    preserves,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.artefact_contracts import Member
    from rust_cleanup.artefact_manifest import Listing

# Constants and not settings: at most this many candidates in a run, and at
# most this many bytes of them.
MAX_RUN_GROUPS = 100_000
MAX_RUN_GROUP_BYTES = 90_000_000
# Entries that yield no group, listed for one target; all are counted.
MAX_TARGET_PRESERVED = 64
# Estimates measured on CPython, not exact sizes. What a record is charged
# besides what varies (431 to 711 bytes with it, for names of ordinary length).
_RECORD_BYTES = 400
# What each distinct profile of a run is charged, besides four times its name:
# the path object keeps the name whole, folded, and in parts, and is counted. It
# also stands for what a target with candidates retains once, whatever it has.
_PROFILE_BYTES = 1200


class MountLookup(typ.Protocol):
    """What the assembler asks about a fingerprint directory's mount."""

    def locate(self, directory: Path) -> tuple[MountClass, Path | None]:
        """Class the mount holding ``directory``, and say where it is mounted.

        It reads the filesystem, and may answer from a cache.
        """


class WalkResult(typ.Protocol):
    """What the assembler reads of the walk of a target."""

    @property
    def device(self) -> int | None:
        """The target's device, or ``None`` when nothing was walked."""

    @property
    def members(self) -> cabc.Sequence[Member]:
        """The entries that grouping may use."""

    @property
    def partial(self) -> bool:
        """Whether anything could not be read."""


class Invocation(typ.NamedTuple):
    """What one invocation judges every target by."""

    now: float
    policy: ArtefactPolicy
    mounts: MountLookup


class _Judge:
    """One target's verdicts, with what they counted."""

    def __init__(
        self, target: Path, listing: WalkResult, invocation: Invocation
    ) -> None:
        """Judge the groups of ``target``."""
        self.target = target
        self.listing = listing
        self.invocation = invocation
        self.counts: collections.Counter[PreservationReason] = collections.Counter()
        self.mounts: dict[tuple[Path, PreservationReason], None] = {}
        self._profiles: dict[str, tuple[PurePosixPath, PreservationReason | None]] = {}

    def _profile(self, name: str) -> tuple[PurePosixPath, PreservationReason | None]:
        """Look at a profile's lock files, once.

        Returns
        -------
        tuple[PurePosixPath, PreservationReason | None]
            The profile, shared by its groups, and why its locks rule it out.
        """
        if name not in self._profiles:
            locks = frozenset(
                lock
                for member in self.listing.members
                if member.file_type is FileType.FILE
                for parent, _, lock in [member.relative_path.rpartition("/")]
                if parent == name
            )
            shortfall = lock_file_shortfall(locks, CERTIFIED_LOCKS)
            self._profiles[name] = PurePosixPath(name), shortfall
        return self._profiles[name]

    def _mount_reason(self, group: Listing) -> PreservationReason | None:
        """Say why the mount of a fingerprint directory keeps a group.

        Returns
        -------
        PreservationReason | None
            The mount's reason, noted with the mount for a person to act on.
        """
        for directory in group.fingerprints:
            found, point = self.invocation.mounts.locate(self.target / directory)
            if preserves(found.atime_class):
                reason = typ.cast("PreservationReason", found.reason)
                self.mounts[point or self.target, reason] = None
                return reason
        return None

    def candidate(self, group: Listing) -> ArtefactGroup | None:
        """Keep a record of one group if it may be removed.

        A group that age leaves is not counted. One that age selects is counted
        under the first of: its profile's lock files, its own files
        (:func:`~rust_cleanup.artefact_kinds.unit_reason`), then its mounts.

        Returns
        -------
        ArtefactGroup | None
            The record, or ``None`` for a recent group, or one that is kept and
            counted by its reason.
        """
        manifest = manifest_of(group)
        now, policy = self.invocation.now, self.invocation.policy
        last_used = manifest.use.last_used
        if last_used is None or not is_artefact_eligible(manifest.use, now, policy):
            return None
        profile, shortfall = self._profile(group.profile)
        reason = shortfall or unit_reason(group) or self._mount_reason(group)
        if reason is not None:
            self.counts[reason] += 1
            return None
        return ArtefactGroup(
            self.target,
            profile,
            group.hash,
            group.layout,
            last_used,
            group.roots,
            manifest.digest,
            manifest.entries,
            manifest.logical_bytes,
            manifest.links,
        )


def _unavailable(
    inventory: TargetInventory, listing: WalkResult, *, renewed: bool
) -> PreservationReason | None:
    """Say why a target's evidence supplies no group at all.

    Returns
    -------
    PreservationReason | None
        An incomplete walk, or access times renewed by a normal read.
    """
    # ``device`` stays unset when nothing was walked, as with an activity adapter.
    if listing.partial or None in {listing.device, inventory.newest_mtime}:
        return PreservationReason.INVENTORY_UNAVAILABLE
    if renewed:
        return PreservationReason.ATIME_EVIDENCE_READ_REFUSED
    return None


def assemble(
    inventory: TargetInventory,
    listing: WalkResult,
    invocation: Invocation,
    *,
    renewed: bool,
) -> TargetInventory:
    """Add a target's candidates to its activity, touching no run budget.

    Parameters
    ----------
    inventory : TargetInventory
        What ``inventory_target`` gave for the target. Its mark of unavailable
        evidence, there for want of groups, is replaced by what this finds.
    listing : WalkResult
        The collector that the same walk filled.
    invocation : Invocation
        The captured time, the artefact policy, and the mount classifier.
    renewed : bool
        Whether a fingerprint record of this target had to be read normally,
        which moved an access time, so that the times are no evidence.

    Returns
    -------
    TargetInventory
        The inventory with its candidates and what was kept, or marked
        unavailable. With the policy disabled it has no candidates, is marked
        unavailable, and no group or mount is looked at.
    """
    if not invocation.policy.enabled:
        why = inventory.unavailable or PreservationReason.INVENTORY_UNAVAILABLE
        return dataclasses.replace(inventory, unavailable=why, groups=())
    if reason := _unavailable(inventory, listing, renewed=renewed):
        return dataclasses.replace(inventory, unavailable=reason)
    found = find_groups(listing.device, listing.members, partial=listing.partial)
    judge = _Judge(inventory.target, listing, invocation)
    groups = tuple(filter(None, map(judge.candidate, found.listings)))
    return dataclasses.replace(
        inventory,
        unavailable=None,
        groups=groups,
        preserved=found.preserved[:MAX_TARGET_PRESERVED],
        preserved_entries=tuple(
            sorted(collections.Counter(e.reason for e in found.preserved).items())
        ),
        preserved_groups=tuple(sorted(judge.counts.items())),
        unusable_mounts=tuple(judge.mounts),
    )


class _Offered(typ.NamedTuple):
    """One candidate in the budget, ordered newest last."""

    age_key: tuple[float, Path, PurePosixPath, str, str]
    target: int
    position: int
    group: ArtefactGroup


def _charge(group: ArtefactGroup) -> int:
    """Charge a record the bytes it is taken to retain, its profile apart.

    Returns
    -------
    int
        A fixed part, the size of each path it holds, and of the tuples that
        hold its roots, its link groups and their names.
    """
    linked = (path for names in group.links for path in names)
    held = sum(map(sys.getsizeof, (*group.roots, *linked)))
    tuples = sum(map(sys.getsizeof, (group.roots, group.links, *group.links)))
    return _RECORD_BYTES + held + tuples


def _profile_charge(profile: PurePosixPath) -> int:
    """Charge a profile, which its groups share, what it is taken to retain.

    Returns
    -------
    int
        A fixed part and four times the size of its name.
    """
    return _PROFILE_BYTES + 4 * sys.getsizeof(str(profile))


class GroupBudget:
    """Bound one run's candidates, keeping the oldest whichever target has them.

    A budget serves one run: offer each assembled inventory, then take them all
    back from :meth:`finish`, once. A target that is to be removed whole needs no
    offer. The bytes it counts are an estimate measured on CPython. What it
    keeps is the longest run of the oldest offered that both limits allow, in
    whatever order they were offered. It bounds what it is offered, and nothing
    else: not what a walk or an assembly holds before an offer.

    Attributes
    ----------
    dropped : int
        How many candidates have been left out so far.

    Examples
    --------
    >>> GroupBudget().finish()
    ()
    """

    def __init__(
        self, max_groups: int = MAX_RUN_GROUPS, max_bytes: int = MAX_RUN_GROUP_BYTES
    ) -> None:
        """Start an empty run with its two limits."""
        self._max_groups = max_groups
        self._max_bytes = max_bytes
        self._bytes = 0
        self._offered: list[TargetInventory] = []
        self._kept: list[_Offered] = []
        # How many kept candidates share each profile, charged once.
        self._profiles: collections.Counter[tuple[int, PurePosixPath]] = (
            collections.Counter()
        )
        self._left_out: collections.Counter[int] = collections.Counter()
        # The oldest candidate left out: nothing as new as it is taken again.
        self._cutoff: tuple[float, Path, PurePosixPath, str, str] | None = None

    @property
    def dropped(self) -> int:
        """How many candidates have been left out so far."""
        return self._left_out.total()

    def offer(self, inventory: TargetInventory) -> None:
        """Take one target's candidates, dropping the newest over a limit.

        Parameters
        ----------
        inventory : TargetInventory
            As :func:`assemble` gave it.
        """
        index = len(self._offered)
        self._offered.append(dataclasses.replace(inventory, groups=()))
        for position, group in enumerate(inventory.groups):
            key = order_key(group)
            if self._cutoff is not None and key >= self._cutoff:
                self._left_out[index] += 1
                continue
            heapq.heappush_max(self._kept, _Offered(key, index, position, group))
            self._bytes += _charge(group)
            if not self._profiles[index, group.profile]:
                self._bytes += _profile_charge(group.profile)
            self._profiles[index, group.profile] += 1
            self._trim()

    def _trim(self) -> None:
        """Drop the newest candidates until both limits hold."""
        while len(self._kept) > self._max_groups or self._bytes > self._max_bytes:
            newest = heapq.heappop_max(self._kept)
            self._bytes -= _charge(newest.group)
            shared = newest.target, newest.group.profile
            self._profiles[shared] -= 1
            if not self._profiles[shared]:
                del self._profiles[shared]
                self._bytes -= _profile_charge(newest.group.profile)
            self._left_out[newest.target] += 1
            self._cutoff = newest.age_key

    def finish(self) -> tuple[TargetInventory, ...]:
        """Give each offered inventory the candidates that the run keeps.

        Returns
        -------
        tuple[TargetInventory, ...]
            In the order offered; what was left out is counted against its
            target under ``run-group-cap``.
        """
        groups: list[list[ArtefactGroup]] = [[] for _ in self._offered]
        for kept in sorted(self._kept, key=lambda item: item.position):
            groups[kept.target].append(kept.group)
        results = []
        for index, inventory in enumerate(self._offered):
            counts = collections.Counter(dict(inventory.preserved_groups))
            if self._left_out[index]:
                counts[PreservationReason.RUN_GROUP_CAP] += self._left_out[index]
            results.append(
                dataclasses.replace(
                    inventory,
                    groups=tuple(groups[index]),
                    preserved_groups=tuple(sorted(counts.items())),
                )
            )
        self._kept, self._offered, self._bytes = [], [], 0
        self._profiles.clear()
        return tuple(results)
