"""Dispatch retained groups only after their filesystem's whole operations.

The selection has already applied the unit veto and the run-wide budget.
Partition its fixed positions once, retaining the planner's execution order.
This module owns no traversal, lease protocol or filesystem adapter.
"""

import collections
import dataclasses
import itertools
import typing as typ

from rust_cleanup import group_batch
from rust_cleanup.group_attempt import AttemptPorts, preserve_primary
from rust_cleanup.group_batch import UnitBatch, run_batch
from rust_cleanup.pressure import Mode
from rust_cleanup.usage import refresh_usage

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import PurePosixPath

    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.artefact_inventory import Invocation
    from rust_cleanup.artefact_preview import ArtefactPreview, FixedSelection
    from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
    from rust_cleanup.deletion_checks import DeletionChecks
    from rust_cleanup.diagnostics import FilesystemDiagnostics
    from rust_cleanup.filesystem import UsageGetter
    from rust_cleanup.group_attempt import Attempt
    from rust_cleanup.group_relisting import CheckedGroup
    from rust_cleanup.plans import FilesystemPlan
    from rust_cleanup.pressure import FilesystemIdentity
    from rust_cleanup.reclaim import FileIdentity, LeaseGuard
    from rust_cleanup.timing import Monotonic


@dataclasses.dataclass(slots=True)
class _MeasuredAttempts:
    """Measure actual remover entries before another position can start."""

    plan: FilesystemPlan
    getter: UsageGetter
    warn: cabc.Callable[[str], None]
    available: bool

    def should_stop(self) -> bool:
        """Withhold further attempts after the first unavailable reading.

        Returns
        -------
        bool
            True for a failed whole or group measurement.
        """
        return not self.available

    def attempt(
        self, record: GroupDisposition, identity: FileIdentity, ports: AttemptPorts
    ) -> Attempt:
        """Measure even an interrupted removal, after releasing its profile.

        Returns
        -------
        Attempt
            The original disposition and stop scope.
        """
        entered = False

        def remove(
            checked: CheckedGroup, completed: list[PurePosixPath]
        ) -> Reason | None:
            """Distinguish an entered remover from a preflight refusal.

            Returns
            -------
            Reason | None
                The reason returned by the original remover.
            """
            nonlocal entered
            remover = ports.remove
            entered = True
            return remover(checked, completed)

        primary = None
        try:
            return group_batch.attempt_group(
                record, identity, dataclasses.replace(ports, remove=remove)
            )
        except BaseException as error:
            primary = error
            raise
        finally:
            if entered:
                with preserve_primary(primary, "Group recording"):
                    self.available = refresh_usage(
                        self.plan, self.getter, warn=self.warn, after_group=True
                    )


@dataclasses.dataclass(frozen=True, slots=True)
class ProcessedTargets:
    """Return whole diagnostics with a preview or actual terminal records."""

    diagnostics: list[FilesystemDiagnostics]
    preview: ArtefactPreview | None = None
    records: tuple[GroupDisposition, ...] = ()


@dataclasses.dataclass(frozen=True, slots=True)
class GroupPorts:
    """Narrow sweep dependencies shared by all retained positions."""

    usage_getter: UsageGetter
    lease_guard: LeaseGuard
    deletion_checks: cabc.Callable[[], DeletionChecks]
    monotonic: Monotonic
    warn: cabc.Callable[[str], None]

    def bind(
        self, invocation: Invocation, record: cabc.Callable[[GroupDisposition], object]
    ) -> AttemptPorts:
        """Bind live deletion checks to the frozen invocation.

        Returns
        -------
        AttemptPorts
            Guarded operations using the sweep clock and the supplied sink.
        """
        return AttemptPorts(
            self.deletion_checks(), invocation, record, clock=self.monotonic
        )


class GroupExecution:
    """Execute the fixed positions, retaining one terminal record per group."""

    def __init__(self, fixed: FixedSelection, ports: GroupPorts) -> None:
        """Index the selected positions by their original filesystem."""
        self._fixed = fixed
        self._ports = ports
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
        owner = self._ports

        warnings: list[str] = []
        measured = _MeasuredAttempts(
            plan, owner.usage_getter, warnings.append, available=not plan.usage_failed
        )
        ports = owner.bind(self._fixed.invocation, self.records.append)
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
                    attempt=measured.attempt,
                    should_stop=measured.should_stop,
                )
        except BaseException as primary:
            with preserve_primary(primary, "Usage warning"):
                for warning in warnings:
                    owner.warn(warning)
            raise
        for warning in warnings:
            owner.warn(warning)
