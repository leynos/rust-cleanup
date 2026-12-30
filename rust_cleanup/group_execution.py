"""Dispatch retained groups only after their filesystem's whole operations.

The selection has already applied the unit veto and the run-wide budget.
Partition its fixed positions once, retaining the planner's execution order.
This module owns no traversal, lease protocol or filesystem adapter.
"""

import collections
import itertools
import typing as typ

from rust_cleanup.group_attempt import AttemptPorts, preserve_primary
from rust_cleanup.group_batch import UnitBatch, run_batch
from rust_cleanup.group_removal import remove_group
from rust_cleanup.pressure import Mode
from rust_cleanup.usage import refresh_usage

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import PurePosixPath

    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.artefact_preview import FixedSelection
    from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
    from rust_cleanup.group_relisting import CheckedGroup
    from rust_cleanup.plans import FilesystemPlan
    from rust_cleanup.pressure import FilesystemIdentity
    from rust_cleanup.reclamation import Reclaimer


class GroupExecution:
    """Execute the fixed positions, retaining one terminal record per group."""

    def __init__(self, fixed: FixedSelection, reclaimer: Reclaimer) -> None:
        """Index the selected positions by their original filesystem."""
        self._fixed = fixed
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
        if plan.diagnostics.selected_mode is not Mode.NORMAL:
            return
        positions = self._groups.pop(plan.diagnostics.identity, ())
        self._dispatch(plan, positions)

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
                    should_stop=lambda: plan.usage_failed,
                )
        except BaseException as primary:
            with preserve_primary(primary, "Usage warning"):
                for warning in warnings:
                    owner.warn(warning)
            raise
        for warning in warnings:
            owner.warn(warning)
