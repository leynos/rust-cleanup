"""Plan whole targets and retained groups in one read-only pass.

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

from rust_cleanup import filesystem, plans, pressure, reclaim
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
    PROTECT_UNKNOWN_ACTIVITY,
)
from rust_cleanup.lease_identity import LeaseIdentityError, reclaim_unit
from rust_cleanup.planning import CandidateSnapshot, Planner, record_verdicts

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.run import CleanupRun

# What a candidate's verdict says of its whole unit, strongest first.
_UNIT_STATES = {
    None: PreservationReason.WHOLE_TARGET_IN_UNIT,
    PROTECT_LEASE_HELD: PreservationReason.LEASE_HELD,
    PROTECT_LEASE_UNKNOWN: PreservationReason.LEASE_UNKNOWN,
    PROTECT_ACTIVE_BUILD: PreservationReason.ACTIVE_BUILD,
    PROTECT_CARGO_LOCK: PreservationReason.ACTIVE_BUILD,
    # Unknown activity is judged before builds, so it may hide one.
    PROTECT_UNKNOWN_ACTIVITY: PreservationReason.INVENTORY_UNAVAILABLE,
}


@dataclasses.dataclass(frozen=True, slots=True)
class ArtefactPreview:
    """What a dry run found of old artefact groups. Nothing was removed.

    Attributes
    ----------
    planned : tuple[GroupDisposition, ...]
        Groups the combined sweep can attempt, filesystem by filesystem in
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
    judged_at : float
        The time the run judged ages with. Keyword-only.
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
    judged_at: float = dataclasses.field(kw_only=True)


@dataclasses.dataclass(slots=True)
class _Unit:
    """What is known of one reclaim unit while its targets are judged."""

    waiting: int = 0
    found: UnitCandidates = dataclasses.field(default_factory=UnitCandidates)
    states: set[str | None] = dataclasses.field(default_factory=set)


def _veto(states: set[str | None]) -> PreservationReason | None:
    """Say why a unit is withheld, given what was said of each of its targets.

    Returns
    -------
    PreservationReason | None
        The strongest reason, or ``None`` for a free unit.
    """
    return next((why for state, why in _UNIT_STATES.items() if state in states), None)


@dataclasses.dataclass(frozen=True, slots=True)
class FixedSelection:
    """The whole plans and final group choices for one invocation.

    Attributes
    ----------
    filesystems : tuple[plans.FilesystemPlan, ...]
        Whole operations in execution order, with their live diagnostics.
    preview : ArtefactPreview
        The frozen group choices, after every filesystem used the budget.
    targets : collections.abc.Mapping
        The original candidate for each retained group target.
    units : collections.abc.Mapping
        The reclaim unit observed when each group target was planned.
    invocation : Invocation
        Shared age and mount evidence for this pass.
    """

    filesystems: tuple[plans.FilesystemPlan, ...]
    preview: ArtefactPreview
    targets: cabc.Mapping[Path, reclaim.TargetCandidate]
    units: cabc.Mapping[Path, Path]
    invocation: Invocation


class PreviewPlanner:
    """A planner that also records what old groups the combined sweep can attempt."""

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
            planner.now, planner.config.artefacts, run.mounts or MountClassifier()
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

    def freeze(
        self, snapshot: CandidateSnapshot, unidentified: cabc.Sized
    ) -> FixedSelection:
        """Finish all planning before a later filesystem can displace a group.

        Returns
        -------
        FixedSelection
            For example, with a one-group budget only the oldest group across
            all filesystems remains available for execution.
        """
        grouped = snapshot.grouped
        filesystems = tuple(
            self.plan(identity, grouped[identity])
            for identity in sorted(grouped, key=plans.filesystem_sort_key)
        )
        preview = self.result(unidentified)
        selected = {record.group.target for record in preview.planned}
        targets = {
            item.path: item
            for candidates in grouped.values()
            for item in candidates
            if item.path in selected
        }
        units = {path: self._units[path] for path in selected}
        return FixedSelection(filesystems, preview, targets, units, self._invocation)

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
        if plan.usage_failed:
            return self._unmeasured(plan, candidates)
        units: collections.defaultdict[Path, _Unit] = collections.defaultdict(_Unit)
        for candidate in candidates:
            unit = candidate.path
            # One that cannot be named has a lease that cannot be inspected.
            with contextlib.suppress(LeaseIdentityError):
                unit = reclaim_unit(candidate.path)
            self._units[candidate.path] = unit
            units[unit].waiting += 1
        self._filesystems.append([candidate.path for candidate in candidates])
        renewed = {path.resolve(strict=False) for path in self._normal_reads}
        judged = []
        # In candidate order, as ``Planner`` judges, so warnings keep theirs.
        with self._planner.lease_probe.inspection_pass():
            for snapshot in candidates:
                unit = units[self._units[snapshot.path]]
                judged.append(self._examine(plan, snapshot, renewed, unit))
                unit.waiting -= 1
                if not unit.waiting:
                    # Dropped with its records; only open units hold any.
                    del units[self._units[snapshot.path]]
                    self._offer(unit.found.settle(_veto(unit.states)))
        return record_verdicts(plan, judged)

    def _unmeasured(
        self, plan: plans.FilesystemPlan, candidates: list[reclaim.TargetCandidate]
    ) -> plans.FilesystemPlan:
        """Walk each target before recording it; where usage is unknown, plan none.

        Returns
        -------
        plans.FilesystemPlan
            The plan that keeps every candidate, each with its activity.
        """
        walked = [
            dataclasses.replace(
                item,
                last_activity=self._planner.inventory_getter(item.path).newest_mtime,
            )
            for item in candidates
        ]
        self._unexamined[PreservationReason.INVENTORY_UNAVAILABLE] += len(walked)
        return plans.unmeasurable_plan(
            plan.diagnostics.identity,
            plan.diagnostics.previous_mode,
            walked,
            self._planner.config,
        )

    def _examine(
        self,
        plan: plans.FilesystemPlan,
        snapshot: reclaim.TargetCandidate,
        renewed: set[Path],
        unit: _Unit,
    ) -> tuple[reclaim.TargetCandidate, str | None]:
        """Walk and judge one target, collecting its groups if it is kept.

        Returns
        -------
        tuple[reclaim.TargetCandidate, str | None]
            The candidate with its activity, and what the whole-target rules
            said of it.
        """
        listing = ArtefactCollector(snapshot.path)
        # One walk, or the caller's adapter, which fills no listing.
        inventory = (
            self._planner.inventory_getter(snapshot.path)
            if self._adapted
            else inventory_target(snapshot.path, listing)
        )
        candidate = dataclasses.replace(snapshot, last_activity=inventory.newest_mtime)
        verdict = self._planner.judge(candidate, plan.cutoff_time)
        unit.states.add(verdict)
        if verdict is not None:
            self._assemble(
                inventory, listing, unit.found, renewed=candidate.path in renewed
            )
        return candidate, verdict

    def _assemble(
        self,
        inventory: TargetInventory,
        listing: ArtefactCollector,
        found: UnitCandidates,
        *,
        renewed: bool,
    ) -> None:
        """Group one kept target, or count it as not examined."""
        assembled = assemble(inventory, listing, self._invocation, renewed=renewed)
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

    def result(self, unidentified: cabc.Sized) -> ArtefactPreview:
        """Give the preview of everything planned, ending the run's budget.

        Parameters
        ----------
        unidentified : collections.abc.Sized
            The targets left out because their file system could not be
            identified; they are counted as not examined.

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
            # One of unknown file system was never walked, so not examined.
            dict(
                self._unexamined
                + collections.Counter({
                    PreservationReason.INVENTORY_UNAVAILABLE: len(unidentified)
                })
            ),
            sum(record.estimated_bytes for record in records),
            tuple(self._mounts),
            judged_at=self._invocation.now,
        )
