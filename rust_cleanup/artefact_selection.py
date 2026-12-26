"""Choose which old groups a preview would plan, and count the rest.

This is the order, the veto, and the per-unit cap of design section 11.5, over
the candidates each target's inventory supplies. Nothing here reads a
filesystem, takes a lock, or deletes. The run-wide budget belongs to the
inventory: what :meth:`UnitCandidates.settle` returns is offered to it, and
:func:`unit_batched` orders what it keeps.
"""

import collections
import dataclasses
import heapq
import typing as typ

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup.artefact_vocabulary import GroupState, PreservationReason

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath


def order_key(
    group: contracts.ArtefactGroup,
) -> tuple[float, Path, PurePosixPath, str, str]:
    """Give the key of the planning order: oldest first, then where it is.

    Parameters
    ----------
    group : rust_cleanup.artefact_contracts.ArtefactGroup
        A candidate group.

    Returns
    -------
    tuple[float, pathlib.Path, pathlib.PurePosixPath, str, str]
        Last use, target, profile, and hash; the layout settles a tie. Paths
        compare component by component.
    """
    return (group.last_used, group.target, group.profile, group.hash, group.layout)


@dataclasses.dataclass(frozen=True, slots=True)
class SettledUnit:
    """One reclaim unit's candidates once its state is known.

    Attributes
    ----------
    candidates : tuple[rust_cleanup.artefact_contracts.ArtefactGroup, ...]
        Groups that may be planned, in planning order.
    preserved : collections.abc.Mapping[PreservationReason, int]
        How many of the unit's groups are kept, by reason.
    """

    candidates: tuple[contracts.ArtefactGroup, ...]
    preserved: cabc.Mapping[PreservationReason, int]


class UnitCandidates:
    """The oldest groups of one reclaim unit, filled one target at a time.

    A unit can plan only so many groups under one lease, so no more records
    than that are held; the others are only counted.
    """

    def __init__(self, limit: int = contracts.BATCH_MAX_GROUPS) -> None:
        """Start an empty unit that holds at most ``limit`` groups."""
        self._limit = limit
        self._held: list[contracts.ArtefactGroup] = []
        self._over_limit = 0
        self._marked: collections.Counter[PreservationReason] = collections.Counter()

    def add(self, inventory: contracts.TargetInventory) -> None:
        """Take one kept target's candidates and the counts it marked.

        Parameters
        ----------
        inventory : rust_cleanup.artefact_contracts.TargetInventory
            The target's inventory. Groups it preserved, such as those short of
            a build lock, are counted and use no place in the unit.

        Examples
        --------
        >>> from pathlib import Path
        >>> UnitCandidates().add(contracts.TargetInventory(Path("/t"), 0.0))
        """
        self._marked.update(dict(inventory.preserved_groups))
        groups = [*self._held, *inventory.groups]
        self._over_limit += max(0, len(groups) - self._limit)
        self._held = heapq.nsmallest(self._limit, groups, key=order_key)

    def settle(self, veto: PreservationReason | None) -> SettledUnit:
        """Apply the unit's state to everything it was given.

        Parameters
        ----------
        veto : PreservationReason | None
            Why the whole unit is withheld, or ``None`` for a free unit. It
            covers the groups held and those over the limit; a group the
            inventory had already marked keeps that reason.

        Returns
        -------
        SettledUnit
            What may be planned and what is kept.

        Examples
        --------
        >>> UnitCandidates().settle(None).candidates
        ()
        """
        preserved = collections.Counter(self._marked)
        if veto is None:
            preserved[PreservationReason.BATCH_GROUP_CAP] += self._over_limit
            return SettledUnit(tuple(self._held), dict(+preserved))
        preserved[veto] += len(self._held) + self._over_limit
        return SettledUnit((), dict(+preserved))


def unit_batched(
    groups: cabc.Iterable[contracts.ArtefactGroup],
    unit_of: cabc.Mapping[Path, Path],
) -> tuple[contracts.ArtefactGroup, ...]:
    """Put groups in planning order without splitting a reclaim unit.

    Units come in the order of their first group, and each unit's groups follow
    in planning order, so a younger group can precede an older one of a later
    unit.

    Parameters
    ----------
    groups : collections.abc.Iterable[rust_cleanup.artefact_contracts.ArtefactGroup]
        The groups to plan.
    unit_of : collections.abc.Mapping[pathlib.Path, pathlib.Path]
        The reclaim unit of each target.

    Returns
    -------
    tuple[rust_cleanup.artefact_contracts.ArtefactGroup, ...]
        The groups in unit-batched order.

    Examples
    --------
    >>> unit_batched((), {})
    ()
    """
    units: dict[Path, list[contracts.ArtefactGroup]] = {}
    for group in sorted(groups, key=order_key):
        units.setdefault(unit_of[group.target], []).append(group)
    return tuple(group for batch in units.values() for group in batch)


def planned(
    groups: cabc.Iterable[contracts.ArtefactGroup],
) -> tuple[contracts.GroupDisposition, ...]:
    """Record each group as planned, with its logical size as the estimate.

    Parameters
    ----------
    groups : collections.abc.Iterable[rust_cleanup.artefact_contracts.ArtefactGroup]
        The groups in planning order.

    Returns
    -------
    tuple[rust_cleanup.artefact_contracts.GroupDisposition, ...]
        One record a group, in the same order.

    Examples
    --------
    >>> planned(())
    ()
    """
    return tuple(
        contracts.GroupDisposition(
            group, GroupState.PLANNED, estimated_bytes=group.logical_bytes
        )
        for group in groups
    )
