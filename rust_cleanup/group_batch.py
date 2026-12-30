"""Dispatch a fixed, bounded unit under one outer lease (design §11.6).

The caller freezes selection and applies whole-target vetoes. Each position
consumes a slot even on refusal. The attempt owns its inner profile guard.
A profile stop preserves later positions for that profile. A target stop also
preserves sibling profiles and survives a later successful mapping. Other
targets on the unit remain subject to their own checks and the shared limits.
"""

import dataclasses
import typing as typ

from rust_cleanup.artefact_contracts import BATCH_MAX_GROUPS, BATCH_MAX_HOLD_SECONDS
from rust_cleanup.artefact_vocabulary import GroupState
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_attempt import Stops, attempt_group, preserve_primary
from rust_cleanup.lease_identity import LeaseIdentityError, reclaim_unit
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.group_attempt import Attempt, AttemptPorts
    from rust_cleanup.pressure import FilesystemIdentity
    from rust_cleanup.reclaim import (
        FileIdentity,
        LeaseGuard,
        TargetCandidate,
        TreeLease,
    )


type AttemptOperation = cabc.Callable[
    [GroupDisposition, FileIdentity, AttemptPorts], Attempt
]


@dataclasses.dataclass(frozen=True, slots=True)
class UnitBatch:
    """One reclaim unit's fixed positions and original retained targets."""

    filesystem: FilesystemIdentity
    unit: Path
    records: tuple[GroupDisposition, ...]
    targets: cabc.Mapping[Path, TargetCandidate]


class _Options(typ.TypedDict, total=False):
    """The live unit resolver and the filesystem's stop signal."""

    resolve: cabc.Callable[[Path], Path]
    should_stop: cabc.Callable[[], bool]
    attempt: AttemptOperation


def _preserve(record: GroupDisposition, reason: Reason, ports: AttemptPorts) -> None:
    """Account for a fixed position that never reached the attempt."""
    ports.record(dataclasses.replace(record, state=GroupState.PRESERVED, reason=reason))


@dataclasses.dataclass(slots=True)
class _Stops:
    """Remember refusals even when another target's groups intervene."""

    attempt: AttemptOperation
    targets: dict[Path, Reason] = dataclasses.field(default_factory=dict)
    profiles: dict[tuple[Path, PurePosixPath], Reason] = dataclasses.field(
        default_factory=dict
    )

    def dispatch(
        self,
        record: GroupDisposition,
        identity: FileIdentity | Reason,
        ports: AttemptPorts,
    ) -> None:
        """Use the scope of the attempt, never infer one from its reason."""
        target = record.group.target
        key = target, record.group.profile
        # A fresh mapping failure vetoes sibling profiles even when this
        # position already had a narrower stop. Retain the first target cause.
        if isinstance(identity, Reason):
            _preserve(record, self.targets.setdefault(target, identity), ports)
            return
        if reason := self.targets.get(target, self.profiles.get(key)):
            _preserve(record, reason, ports)
            return
        result = self.attempt(record, identity, ports)
        reason = result.record.reason or Reason.REVALIDATION_CHANGED
        if result.stops is Stops.TARGET:
            self.targets[target] = reason
        elif result.stops is Stops.PROFILE:
            self.profiles[key] = reason


def _identity(
    batch: UnitBatch, target: Path, resolve: cabc.Callable[[Path], Path]
) -> FileIdentity | Reason:
    """Bind a position to its original candidate and the live reclaim unit.

    Returns
    -------
    FileIdentity | Reason
        The identity the attempt must verify, or why to stop this target.
    """
    candidate = batch.targets.get(target)
    if candidate is None or candidate.identity is None:
        return Reason.REVALIDATION_CHANGED
    if (candidate.path, candidate.filesystem) != (target, batch.filesystem):
        return Reason.REVALIDATION_CHANGED
    if candidate.identity.device != batch.filesystem.device:
        return Reason.MEMBER_OTHER_DEVICE
    try:
        unit = resolve(target)
    except LeaseIdentityError, OSError:
        return Reason.LEASE_UNKNOWN
    return candidate.identity if unit == batch.unit else Reason.LEASE_UNKNOWN


def _refusal(status: LeaseStatus, lease: TreeLease | None, unit: Path) -> Reason | None:
    """Check what the registry actually locked, even if the path now agrees.

    Returns
    -------
    PreservationReason | None
        An unbound handle cannot authorize a partial removal.
    """
    if status is LeaseStatus.BUSY:
        return Reason.LEASE_HELD
    if status is not LeaseStatus.ACQUIRED or getattr(lease, "unit", None) != unit:
        return Reason.LEASE_UNKNOWN
    return None


def _held(
    batch: UnitBatch, ports: AttemptPorts, options: _Options, started: float
) -> tuple[int, Reason] | None:
    """Check the limits only between attempts and never refill a skipped slot.

    Returns
    -------
    tuple[int, PreservationReason] | None
        Where to start preserving the unattempted suffix, if any.
    """
    resolve = options.get("resolve", reclaim_unit)
    should_stop = options.get("should_stop", bool)
    stopped = _Stops(options.get("attempt", attempt_group))
    for index, record in enumerate(batch.records):
        if index >= BATCH_MAX_GROUPS:
            return index, Reason.BATCH_GROUP_CAP
        if should_stop():
            return index, Reason.INVENTORY_UNAVAILABLE
        if ports.clock() - started >= BATCH_MAX_HOLD_SECONDS:
            return index, Reason.BATCH_HOLD_TIME
        identity = _identity(batch, record.group.target, resolve)
        if ports.clock() - started >= BATCH_MAX_HOLD_SECONDS:
            return index, Reason.BATCH_HOLD_TIME
        stopped.dispatch(record, identity, ports)
    return None


def _claim(
    batch: UnitBatch, guard: LeaseGuard, ports: AttemptPorts, options: _Options
) -> tuple[int, Reason] | None:
    """Release even a mismatched lease before reporting the remaining positions.

    Returns
    -------
    tuple[int, PreservationReason] | None
        The first unattempted position and its reason, if any.
    """
    if options.get("should_stop", bool)():
        return 0, Reason.INVENTORY_UNAVAILABLE
    primary = None
    status, lease = guard.try_exclusive(batch.unit)
    try:
        started = ports.clock()
        reason = _refusal(status, lease, batch.unit)
        return (0, reason) if reason else _held(batch, ports, options, started)
    except BaseException as error:
        primary = error
        raise
    finally:
        if lease is not None:
            with preserve_primary(primary, "Group lease release"):
                lease.release()


def run_batch(
    batch: UnitBatch,
    guard: LeaseGuard,
    ports: AttemptPorts,
    **options: typ.Unpack[_Options],
) -> None:
    """Run one unit at most once, releasing it before recording any suffix.

    Parameters
    ----------
    batch : UnitBatch
        Fixed positions in one filesystem plan.
    guard : LeaseGuard
        The whole-target lease port.
    ports : AttemptPorts
        Supplies the invocation, clock and single sink for all dispositions.
    **options : _Options
        Override ``resolve`` to look up a live unit, or pass ``should_stop``
        to withhold the rest of this unit after losing filesystem usage.
        The caller can wrap an individual ``attempt`` to measure its effects
        before the next position and before the outer lease is released.

    Examples
    --------
    ``run_batch(batch, guard, ports)`` records every position as preserved
    when a writer holds the unit, without taking a profile lock.
    """
    if not batch.records:
        return
    suffix = _claim(batch, guard, ports, options)
    if suffix is not None:
        index, reason = suffix
        for record in batch.records[index:]:
            _preserve(record, reason, ports)
