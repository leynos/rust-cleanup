"""Dispatch retained groups only after their filesystem's whole operations.

The selection has already applied the unit veto and the run-wide budget.
Partition its fixed positions once, retaining the planner's execution order.
This module owns no traversal, lease protocol or filesystem adapter.
"""

import collections
import contextlib
import itertools
import typing as typ

from rust_cleanup.artefact_contracts import GroupCounts
from rust_cleanup.artefact_reporting import (
    ArtefactReport,
    deletion_fields,
    group_stage,
    project,
)
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_attempt import AttemptPorts, preserve_primary
from rust_cleanup.group_batch import UnitBatch, run_batch
from rust_cleanup.group_removal import remove_group
from rust_cleanup.plans import is_recovered
from rust_cleanup.usage import refresh_usage

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import PurePosixPath

    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.artefact_preview import (
        ArtefactPreview,
        FixedSelection,
    )
    from rust_cleanup.group_relisting import CheckedGroup
    from rust_cleanup.plans import FilesystemPlan
    from rust_cleanup.pressure import FilesystemIdentity
    from rust_cleanup.reclamation import Reclaimer
    from rust_cleanup.sweep_telemetry import SweepTrace


def _stop_reason(plan: FilesystemPlan) -> Reason | None:
    """Check the shared budget before leasing or resolving.

    Returns
    -------
    Reason | None
        A failed reading stops the filesystem even after earlier progress.
    """
    if plan.usage_failed:
        return Reason.USAGE_UNAVAILABLE
    return Reason.RECOVERY_WATERMARK if is_recovered(plan) else None


class GroupExecution:
    """Execute the fixed positions, retaining one terminal record per group."""

    def __init__(
        self, fixed: FixedSelection, reclaimer: Reclaimer, trace: SweepTrace
    ) -> None:
        """Index the selected positions by their original filesystem."""
        self._fixed = fixed
        self._trace = trace
        self._reclaimer = reclaimer
        self.records: list[GroupDisposition] = []
        self._groups: collections.defaultdict[
            FilesystemIdentity, list[GroupDisposition]
        ] = collections.defaultdict(list)
        for record in fixed.preview.planned:
            target = fixed.targets[record.group.target]
            self._groups[target.filesystem].append(record)

        self.outside_mode = 0

    def reclaim_groups(self, plan: FilesystemPlan) -> None:
        """Attempt retained groups once after whole-target reclamation.

        For example, a later veto on a whole operation cannot add a group
        to the frozen positions.
        """
        positions = self._groups.pop(plan.diagnostics.identity, ())
        if not positions:
            return
        mode = plan.diagnostics.selected_mode.value
        start = len(self.records)
        try:
            with group_stage(self._trace, "artefact_deletion", mode=mode) as fields:
                self._run_stage(plan, positions, fields)
        except BaseException:
            # A finish sink can interrupt even after every disposition arrived.
            # Do not retry delivery or replace the original interruption.
            with contextlib.suppress(BaseException):
                counts = GroupCounts.from_dispositions(self.records[start:])
                self._reclaimer.warn(
                    "Warning: artefact cleanup interrupted on this filesystem. "
                    f"Recorded groups: {counts.completed} completed, "
                    f"{counts.failed} failed, {counts.preserved} preserved. "
                    f"Member paths removed: {counts.completed_member_paths}."
                )
            raise

    def _run_stage(
        self,
        plan: FilesystemPlan,
        positions: cabc.Sequence[GroupDisposition],
        fields: dict[str, object],
    ) -> None:
        """Publish only this filesystem's delivered records, even on failure."""
        start = len(self.records)

        withheld = _stop_reason(plan)

        def summarize() -> None:
            """Attach the known prefix without counting an unobserved tail."""
            counts = GroupCounts.from_dispositions(self.records[start:])
            fields.update(deletion_fields(counts, lost_usage=plan.usage_failed))
            if withheld:
                fields["outcome"] = "failed" if plan.usage_failed else "skipped"

        try:
            self._dispatch(plan, positions)
            self._verify_stage(start, positions)
        except BaseException:
            with contextlib.suppress(BaseException):
                summarize()
            raise
        summarize()

    def _verify_stage(
        self, start: int, positions: cabc.Sequence[GroupDisposition]
    ) -> None:
        """Keep only the matched prefix for an interrupted stage warning.

        For example, a record from an excluded filesystem cannot replace a
        missing record even if the total count stays unchanged.

        Raises
        ------
        ValueError
            When a returned batch lost, added or substituted a position.
        """
        # The aggregate projection knows how many positions were excluded,
        # but only this partition knows which ones belonged to the stage.
        for offset, slot in enumerate(positions, start):
            if offset >= len(self.records) or self.records[offset].group != slot.group:
                del self.records[offset:]
                msg = "terminal position differs from the executable plan"
                raise ValueError(msg)
        if len(self.records) > start + len(positions):
            del self.records[start + len(positions) :]
            msg = "extra terminal position outside the executable plan"
            raise ValueError(msg)

    def _dispatch(
        self, plan: FilesystemPlan, positions: cabc.Sequence[GroupDisposition]
    ) -> None:
        """Attempt the selected positions, recording each delivered result once."""
        owner = self._reclaimer

        entered = False
        warnings: list[str] = []

        def remove(
            checked: CheckedGroup, completed: list[PurePosixPath]
        ) -> Reason | None:
            """Remember entry even when the first unlink fails.

            Returns
            -------
            Reason | None
                The original remover's stop reason, if any.
            """
            nonlocal entered
            entered = True
            return remove_group(checked, completed)

        def record(result: GroupDisposition) -> None:
            """Consume entry once, even if later positions copy this reason."""
            nonlocal entered
            self.records.append(result)
            if entered:
                entered = False
                refresh_usage(
                    plan, owner.usage_getter, warn=warnings.append, after_group=True
                )

        ports = AttemptPorts(
            owner.deletion_checks(),
            self._fixed.invocation,
            record,
            remove=remove,
            clock=owner.monotonic,
        )
        try:
            for unit, group in itertools.groupby(
                positions, key=lambda item: self._fixed.units[item.group.target]
            ):
                batch = UnitBatch(
                    plan.diagnostics.identity, unit, tuple(group), self._fixed.targets
                )
                run_batch(
                    batch,
                    owner.lease_guard,
                    ports,
                    stop_reason=lambda: _stop_reason(plan),
                )
        except BaseException as primary:
            with preserve_primary(primary, "Usage warning"):
                for warning in warnings:
                    owner.warn(warning)
            raise
        for warning in warnings:
            owner.warn(warning)

    def terminal_projection(self) -> GroupResults:
        """Return the terminal stream and totals after every filesystem.

        Returns
        -------
        GroupResults
            Even an empty stream retains refusals from planning.
        """
        records = tuple(self.records)
        return GroupResults(
            group_records=records,
            artefact_report=project(
                self._fixed.preview, records, outside_mode=self.outside_mode
            ),
        )


class GroupResults(typ.TypedDict, total=False):
    """Keyword fields that extend the existing whole-target outcome."""

    artefacts: ArtefactPreview
    group_records: tuple[GroupDisposition, ...]
    artefact_report: ArtefactReport


def group_results(
    preview: ArtefactPreview | None, execution: GroupExecution | None
) -> GroupResults:
    """Choose the dry or terminal view of the same frozen selection.

    Returns
    -------
    GroupResults
        For example, a disabled sweep supplies no group fields.
    """
    if preview is not None:
        return GroupResults(artefacts=preview, artefact_report=project(preview))
    return execution.terminal_projection() if execution is not None else GroupResults()


def freeze_groups(
    freeze: cabc.Callable[[], FixedSelection],
    trace: SweepTrace,
    reclaimer: Reclaimer,
) -> tuple[FixedSelection, GroupExecution | None]:
    """Plan once, leaving the dry-run event stream unchanged.

    Returns
    -------
    tuple
        The frozen selection and, for a real sweep, its indexed dispatch.
        For example, an empty real selection still records inventory.
    """
    if trace.dry_run:
        return freeze(), None
    with group_stage(trace, "artefact_inventory") as fields:
        fixed = freeze()
        execution = GroupExecution(fixed, reclaimer, trace)
        preview = fixed.preview
        fields.update(
            groups_planned=len(preview.planned) - execution.outside_mode,
            groups_preserved=sum(preview.preserved.values()),
            entries_skipped=preview.skipped_entries,
            targets_unexamined=sum(preview.unexamined.values()),
            groups_outside_mode=execution.outside_mode,
        )
        if preview.unexamined:
            fields["outcome"] = "incomplete"
    return fixed, execution


def execute_groups(execution: GroupExecution | None, plan: FilesystemPlan) -> None:
    """Run a real group stage after whole operations on the same plan.

    A disabled or dry sweep has no execution and emits no deletion events.
    """
    if execution is not None:
        execution.reclaim_groups(plan)
