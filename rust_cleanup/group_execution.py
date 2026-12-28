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
from rust_cleanup.artefact_reporting import ArtefactReport, project
from rust_cleanup.artefact_vocabulary import GroupState
from rust_cleanup.group_attempt import AttemptPorts
from rust_cleanup.group_batch import UnitBatch, run_batch
from rust_cleanup.pressure import Mode
from rust_cleanup.usage import refresh_usage

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.artefact_preview import ArtefactPreview, FixedSelection
    from rust_cleanup.plans import FilesystemPlan
    from rust_cleanup.pressure import FilesystemIdentity
    from rust_cleanup.reclamation import Reclaimer


class GroupExecution:
    """Execute the fixed positions, retaining one terminal record per group."""

    def __init__(self, fixed: FixedSelection, reclaimer: Reclaimer) -> None:
        """Index the selected positions by their original filesystem."""
        self._fixed = fixed
        self._outside_mode = 0
        self._reclaimer = reclaimer
        self.records: list[GroupDisposition] = []
        self._groups: collections.defaultdict[
            FilesystemIdentity, list[GroupDisposition]
        ] = collections.defaultdict(list)
        for record in fixed.preview.planned:
            target = fixed.targets[record.group.target]
            self._groups[target.filesystem].append(record)

    def reclaim(self, plan: FilesystemPlan) -> None:
        """Attempt retained groups once after whole-target reclamation.

        For example, a later veto on a whole operation cannot add a group
        to the frozen positions.
        """
        positions = self._groups.pop(plan.diagnostics.identity, ())
        if plan.diagnostics.selected_mode is not Mode.NORMAL:
            self._outside_mode += len(positions)
            return
        start = len(self.records)
        try:
            self._dispatch(plan, positions)
        except BaseException:
            # Both guards have unwound. Even a broken warning sink must leave
            # the original exception in charge of receipt and state unwinding.
            with contextlib.suppress(BaseException):
                counts = GroupCounts.from_dispositions(self.records[start:])
                self._reclaimer.warn(
                    "Warning: artefact cleanup interrupted on this filesystem. "
                    f"Recorded groups: {counts.completed} completed, "
                    f"{counts.failed} failed, {counts.preserved} preserved. "
                    f"Member paths removed: {counts.completed_member_paths}."
                )
            raise

    def _dispatch(
        self, plan: FilesystemPlan, positions: cabc.Sequence[GroupDisposition]
    ) -> None:
        """Attempt the selected positions, recording each delivered result once."""
        owner = self._reclaimer

        def record(result: GroupDisposition) -> None:
            """Record progress even if an interruption then escapes."""
            self.records.append(result)
            if result.state in {GroupState.COMPLETED, GroupState.FAILED}:
                refresh_usage(plan, owner.usage_getter, warn=owner.warn)

        ports = AttemptPorts(
            owner.deletion_checks(),
            self._fixed.invocation,
            record,
            clock=owner.monotonic,
        )
        for unit, group in itertools.groupby(
            positions, key=lambda item: self._fixed.units[item.group.target]
        ):
            batch = UnitBatch(
                plan.diagnostics.identity, unit, tuple(group), self._fixed.targets
            )
            run_batch(
                batch, owner.lease_guard, ports, should_stop=lambda: plan.usage_failed
            )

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
                self._fixed.preview, records, outside_mode=self._outside_mode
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
