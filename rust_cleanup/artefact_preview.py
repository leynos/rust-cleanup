"""Plan, in a dry run only, which old artefact groups a later release could remove.

:class:`PreviewPlanner` stands in for :class:`rust_cleanup.planning.Planner`. It
plans the same whole targets, and adds one walk's worth of grouping: each target
is walked once, judged by the whole-target rules, and only if it is kept is its
group inventory assembled. One reclaim unit is taken at a time, and its
candidates are offered to the run's budget once its state is known.

Nothing here takes a lock or removes anything.
"""

import collections
import contextlib
import dataclasses
import itertools
import typing as typ

from rust_cleanup.activity import inventory_target
from rust_cleanup.artefact_collect import ArtefactCollector
from rust_cleanup.artefact_contracts import GroupDisposition, TargetInventory
from rust_cleanup.artefact_inventory import GroupBudget, Invocation, assemble
from rust_cleanup.artefact_selection import (
    SettledUnit,
    UnitCandidates,
    planned,
    unit_batched,
)
from rust_cleanup.artefact_vocabulary import PreservationReason
from rust_cleanup.atime_mounts import MountClassifier
from rust_cleanup.diagnostics import (
    PROTECT_ACTIVE_BUILD,
    PROTECT_CARGO_LOCK,
    PROTECT_LEASE_HELD,
    PROTECT_LEASE_UNKNOWN,
)
from rust_cleanup.lease_identity import LeaseIdentityError, reclaim_unit
from rust_cleanup.planning import CandidateSnapshot, Planner, record_verdicts

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup import filesystem, plans, pressure, reclaim
    from rust_cleanup.run import CleanupRun

    # Each candidate with what the whole-target rules said of it.
    type _Judged = dict[Path, tuple[reclaim.TargetCandidate, str | None]]

# What a candidate's verdict says of its whole unit, strongest first.
_UNIT_STATES = {
    None: PreservationReason.WHOLE_TARGET_IN_UNIT,
    PROTECT_LEASE_HELD: PreservationReason.LEASE_HELD,
    PROTECT_LEASE_UNKNOWN: PreservationReason.LEASE_UNKNOWN,
    PROTECT_ACTIVE_BUILD: PreservationReason.ACTIVE_BUILD,
    PROTECT_CARGO_LOCK: PreservationReason.ACTIVE_BUILD,
}


@dataclasses.dataclass(frozen=True, slots=True)
class ArtefactPreview:
    """What a dry run found of old artefact groups. Nothing was removed.

    Attributes
    ----------
    planned : tuple[GroupDisposition, ...]
        Groups a later release could remove, filesystem by filesystem in
        unit-batched order.
    preserved : collections.abc.Mapping[PreservationReason, int]
        How many old groups would be kept, by reason.
    skipped_entries : int
        Entries of kept targets that are not recognized as groups.
    unexamined : collections.abc.Mapping[PreservationReason, int]
        Targets whose groups are not counted, by reason.
    estimated_bytes : int
        Logical size of the planned groups, not a measure of space freed.
    disabled_mounts : tuple[tuple[pathlib.Path, PreservationReason], ...]
        Mounts whose access times kept a group; for standard output only.
    """

    planned: tuple[GroupDisposition, ...] = ()
    preserved: cabc.Mapping[PreservationReason, int] = dataclasses.field(
        default_factory=dict
    )
    skipped_entries: int = 0
    unexamined: cabc.Mapping[PreservationReason, int] = dataclasses.field(
        default_factory=dict
    )
    estimated_bytes: int = 0
    disabled_mounts: tuple[tuple[Path, PreservationReason], ...] = ()


def _unit_of(target: Path) -> Path:
    """Name the reclaim unit of a target, or the target where it has none.

    Returns
    -------
    pathlib.Path
        A unit that cannot be named is also one whose lease cannot be
        inspected, so its verdict withholds it.
    """
    try:
        return reclaim_unit(target)
    except LeaseIdentityError:
        return target


class PreviewPlanner:
    """A planner that also records what old groups a later release could remove."""

    def __init__(
        self,
        planner: Planner,
        run: CleanupRun,
        normal_reads: cabc.Sequence[Path],
    ) -> None:
        """Preview over ``planner``.

        ``normal_reads`` names, as discovery spelt them, the targets whose
        fingerprint records had to be read normally; it may still grow.
        """
        self._planner = planner
        self._adapted = run.activity_getter is not None
        self._normal_reads = normal_reads
        self._invocation = Invocation(
            planner.now, planner.config.artefacts, MountClassifier()
        )
        self._budget = GroupBudget()
        self._preserved: collections.Counter[PreservationReason] = collections.Counter()
        self._unexamined: collections.Counter[PreservationReason] = (
            collections.Counter()
        )
        self._skipped = 0
        self._mounts: dict[tuple[Path, PreservationReason], None] = {}
        self._units: dict[Path, Path] = {}
        self._filesystems: list[list[Path]] = []

    def snapshot(self, targets: list[filesystem.ResolvedTarget]) -> CandidateSnapshot:
        """Group resolved targets by filesystem, walking none of them yet.

        Returns
        -------
        CandidateSnapshot
            Candidates whose activity :meth:`plan` establishes.
        """
        # ``plan`` walks each target, so the snapshot holds no activity yet.
        unwalked = dataclasses.replace(
            self._planner,
            inventory_getter=lambda target: TargetInventory(target, None),
        )
        return unwalked.snapshot(targets)

    def plan(
        self,
        identity: pressure.FilesystemIdentity,
        candidates: list[reclaim.TargetCandidate],
    ) -> plans.FilesystemPlan:
        """Plan the whole targets as ``Planner`` does, and collect the groups.

        Returns
        -------
        plans.FilesystemPlan
            The plan of whole targets alone.
        """
        plan = self._planner.open_plan(identity, candidates)
        units: dict[Path, list[reclaim.TargetCandidate]] = {}
        for candidate in candidates:
            unit = self._units[candidate.path] = _unit_of(candidate.path)
            units.setdefault(unit, []).append(candidate)
        self._filesystems.append([candidate.path for candidate in candidates])
        renewed = {path.resolve(strict=False) for path in self._normal_reads}
        verdicts: _Judged = {}
        passing = (
            contextlib.nullcontext()
            if plan.usage_failed
            else self._planner.lease_probe.inspection_pass()
        )
        with passing:
            for members in units.values():
                self._examine_unit(plan, members, renewed, verdicts)
        if plan.usage_failed:
            return plan
        return record_verdicts(plan, [verdicts[item.path] for item in candidates])

    def _examine_unit(
        self,
        plan: plans.FilesystemPlan,
        members: list[reclaim.TargetCandidate],
        renewed: set[Path],
        verdicts: _Judged,
    ) -> None:
        """Walk and judge one unit's targets, then offer what it may plan."""
        found = UnitCandidates()
        states: set[str | None] = set()
        for snapshot in members:
            listing = ArtefactCollector(snapshot.path)
            inventory = self._take(listing)
            candidate = dataclasses.replace(
                snapshot, last_activity=inventory.newest_mtime
            )
            if plan.usage_failed:
                # Nothing is removed where usage is unknown, so nothing is planned.
                self._unexamined[PreservationReason.INVENTORY_UNAVAILABLE] += 1
                continue
            verdict = self._planner.judge(candidate, plan.cutoff_time)
            verdicts[candidate.path] = candidate, verdict
            states.add(verdict)
            if verdict is not None:
                listing.renewed = candidate.path in renewed
                self._assemble(inventory, listing, found)
        veto = next(
            (why for state, why in _UNIT_STATES.items() if state in states), None
        )
        self._offer(found.settle(veto))

    def _take(self, listing: ArtefactCollector) -> TargetInventory:
        """Walk the listing's target once, or ask the caller's adapter.

        Returns
        -------
        TargetInventory
            Its activity. An adapter fills no listing.
        """
        if self._adapted:
            return self._planner.inventory_getter(listing.target)
        return inventory_target(listing.target, listing)

    def _assemble(
        self,
        inventory: TargetInventory,
        listing: ArtefactCollector,
        found: UnitCandidates,
    ) -> None:
        """Group one kept target, or count it as not examined."""
        assembled = assemble(inventory, listing, self._invocation)
        if assembled.unavailable is not None:
            self._unexamined[assembled.unavailable] += 1
            return
        self._skipped += sum(count for _, count in assembled.preserved_entries)
        self._mounts.update(dict.fromkeys(assembled.unusable_mounts))
        found.add(assembled)

    def _offer(self, settled: SettledUnit) -> None:
        """Count what a unit keeps, and offer its candidates target by target."""
        self._preserved.update(settled.preserved)
        ordered = sorted(settled.candidates, key=lambda group: group.target)
        for target, groups in itertools.groupby(ordered, lambda group: group.target):
            self._budget.offer(TargetInventory(target, 0.0, tuple(groups)))

    def result(self) -> ArtefactPreview:
        """Give the preview of everything planned, ending the run's budget.

        Returns
        -------
        ArtefactPreview
            Each planned group, and the counts of what would be kept.
        """
        preserved = collections.Counter(self._preserved)
        kept = {}
        for inventory in self._budget.finish():
            preserved.update(dict(inventory.preserved_groups))
            kept[inventory.target] = inventory.groups
        records = tuple(
            record
            for targets in self._filesystems
            for record in planned(
                unit_batched(
                    [group for target in targets for group in kept.get(target, ())],
                    self._units,
                )
            )
        )
        return ArtefactPreview(
            records,
            dict(+preserved),
            self._skipped,
            dict(self._unexamined),
            sum(record.estimated_bytes for record in records),
            tuple(self._mounts),
        )
