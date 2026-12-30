"""Attempt one planned group: check everything again, then remove it.

One attempt ends in one record, ``completed``, ``preserved`` with a reason, or
``failed`` with a reason and the members removed, and says what the outcome
stops: nothing, the profile, or the whole target. It unlinks nothing itself:
the remover it is given does, from a listing made under the profile guard.
Design §§11.4 to 11.6 describe the checks. Only the guarded group path may invoke it.

The order is fixed. The target's identity, scope, evidence and mount, and the
access-time class of the profile's mount, are asked before the guard, so that
no build waits for them. Under it come a fresh process inspection, the running
programs of the target, the second listing, the time spent, and the removal.
The programs of the whole target are asked about because a build for a triple
runs its build script from ``debug`` while it writes ``<triple>/debug``.
A target exchanged between the first questions and the guard is left to the
second listing, which compares every member's device and inode.

A group can be ``preserved`` with ``removal-failed`` on ordinary refusal before
anything went. An exception after remover entry instead gives ``failed`` even
with no confirmed members. Locks that cannot be read are not known to be held,
so they count as changed. A remover that could not read something is refused like any
other: the second listing tells the group's trouble from the profile's, so that
a group with more directories than the process may open does not keep its
profile from ever being cleaned.
"""

import contextlib
import dataclasses
import enum
import time
import typing as typ

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup import atime_mounts
from rust_cleanup.artefact_vocabulary import GroupState, PreservationReason
from rust_cleanup.diagnostics import PROTECT_MOUNT_POINT
from rust_cleanup.group_relisting import revalidate
from rust_cleanup.group_removal import remove_group
from rust_cleanup.profile_guard import profile_guard
from rust_cleanup.reclaim import BuildStatus, ScopeStatus
from rust_cleanup.running_programs import runs_within

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from rust_cleanup.artefact_contracts import ArtefactGroup
    from rust_cleanup.artefact_inventory import Invocation
    from rust_cleanup.deletion_checks import DeletionChecks
    from rust_cleanup.group_relisting import CheckedGroup
    from rust_cleanup.profile_guard import GuardOutcome, HeldProfile
    from rust_cleanup.reclaim import FileIdentity


class Stops(enum.Enum):
    """What an attempt's outcome ends for the groups not yet attempted."""

    NOTHING = enum.auto()
    PROFILE = enum.auto()
    TARGET = enum.auto()


@dataclasses.dataclass(frozen=True, slots=True)
class Attempt:
    """What became of one group.

    Attributes
    ----------
    record : GroupDisposition
        The group's one record.
    stops : Stops
        What else is not to be attempted.
    """

    record: contracts.GroupDisposition
    stops: Stops


@dataclasses.dataclass(frozen=True, slots=True)
class AttemptPorts:
    """What an attempt asks and does.

    Attributes
    ----------
    checks : DeletionChecks
        The whole-target ports: identity, scope, evidence, mount and build
        detector. Its lock probe and activity reader are not used.
    invocation : Invocation
        The time and age limit the group was selected by.
    remove : collections.abc.Callable
        Removes a checked group, naming each entry in the list given before it
        goes, and gives a reason to have stopped, or ``None``.
    record : collections.abc.Callable
        Takes the record of every attempt, once.
    clock : collections.abc.Callable
        Seconds, for the time spent under the guard.
    guard : collections.abc.Callable
        Holds a profile's locks for a ``with`` block.
    revalidate : collections.abc.Callable
        Lists a planned group again under the guard.
    running : collections.abc.Callable
        Says whether a program runs from a directory.
    classifier : collections.abc.Callable
        Makes a mount classifier that has looked nothing up.
    """

    checks: DeletionChecks
    invocation: Invocation
    record: cabc.Callable[[contracts.GroupDisposition], object]
    remove: cabc.Callable[
        [CheckedGroup, list[PurePosixPath]], PreservationReason | None
    ] = remove_group
    clock: cabc.Callable[[], float] = time.monotonic
    guard: cabc.Callable[
        [Path, PurePosixPath], contextlib.AbstractContextManager[GuardOutcome]
    ] = profile_guard
    revalidate: cabc.Callable[
        [HeldProfile, ArtefactGroup, Invocation], CheckedGroup | PreservationReason
    ] = revalidate
    running: cabc.Callable[[Path], bool] = runs_within
    classifier: cabc.Callable[[], atime_mounts.MountClassifier] = (
        atime_mounts.MountClassifier
    )


class _Kept(typ.NamedTuple):
    """Why a group is kept under its guard, and what that stops."""

    reason: PreservationReason
    stops: Stops


def _locks_held(held: HeldProfile) -> bool:
    """Say whether the locks are certainly still the profile's.

    Returns
    -------
    bool
        ``False`` also when they cannot be read.
    """
    try:
        return held.current()
    except OSError:
        return False


def _left(
    planned: contracts.GroupDisposition,
    reason: PreservationReason | None,
    completed: list[PurePosixPath],
) -> contracts.GroupDisposition:
    """Record an attempt from why it ended and what it removed.

    Returns
    -------
    GroupDisposition
        ``completed`` without a reason, ``failed`` with one after a removal,
        else ``preserved``.
    """
    if reason is None:
        state = GroupState.COMPLETED
    else:
        state = GroupState.FAILED if completed else GroupState.PRESERVED
    return contracts.GroupDisposition(
        planned.group, state, reason, tuple(completed), planned.estimated_bytes
    )


def _target_reason(
    group: ArtefactGroup, identity: FileIdentity, ports: AttemptPorts
) -> PreservationReason | None:
    """Ask the whole-target questions that still apply to a kept target.

    Returns
    -------
    PreservationReason | None
        Why nothing in the target may be touched, or ``None``.
    """
    target, checks = group.target, ports.checks
    if (
        checks.path_identity(target) != identity
        or checks.scope_resolver(target, checks.roots) is not ScopeStatus.IN_SCOPE
    ):
        return PreservationReason.REVALIDATION_CHANGED
    if checks.evidence(target) is not None:
        return PreservationReason.REVALIDATION_CHANGED
    mount = checks.mount_check(target)
    if mount is None:
        # A remount can invalidate the access-time evidence since planning.
        return ports.classifier().classify(target / group.profile).preservation_reason
    if mount == PROTECT_MOUNT_POINT:
        return PreservationReason.MEMBER_OTHER_DEVICE
    return PreservationReason.INVENTORY_UNAVAILABLE


def _checked(
    planned: contracts.GroupDisposition, held: HeldProfile, ports: AttemptPorts
) -> CheckedGroup | _Kept:
    """Ask everything that must be asked while the guard is held.

    Returns
    -------
    CheckedGroup | _Kept
        The group as listed now, or why it is kept and what that stops.
    """
    group = planned.group
    started = ports.clock()
    # A Cargo whose lock files were removed holds no lock the guard can see.
    if ports.checks.detector_factory().detect(group.target) is not BuildStatus.FREE:
        return _Kept(PreservationReason.ACTIVE_BUILD, Stops.TARGET)
    # Nor need its program lie in the profile: a build script is the host's.
    if ports.running(group.target):
        return _Kept(PreservationReason.ACTIVE_BUILD, Stops.TARGET)
    checked = ports.revalidate(held, group, ports.invocation)
    if isinstance(checked, PreservationReason):
        # A mount or changed locks are the profile's trouble, not the group's.
        mounted = checked is PreservationReason.MEMBER_OTHER_DEVICE
        stops = Stops.PROFILE if mounted or not _locks_held(held) else Stops.NOTHING
        return _Kept(checked, stops)
    if ports.clock() - started > contracts.BATCH_MAX_HOLD_SECONDS:
        return _Kept(PreservationReason.BATCH_HOLD_TIME, Stops.PROFILE)
    return checked


@dataclasses.dataclass(slots=True)
class _Progress:
    """Keep remover entry visible through guard release, even after a pop."""

    completed: list[PurePosixPath] = dataclasses.field(default_factory=list)
    entered_remover: bool = False


def _attempted(
    planned: contracts.GroupDisposition,
    identity: FileIdentity,
    ports: AttemptPorts,
    progress: _Progress,
) -> Attempt:
    """Run the checks in order and, if all pass, the removal.

    Returns
    -------
    Attempt
        The record and what it stops.
    """
    group = planned.group
    completed = progress.completed
    reason = _target_reason(group, identity, ports)
    if reason is not None:
        return Attempt(_left(planned, reason, completed), Stops.TARGET)
    with _guarded(ports.guard(group.target, group.profile)) as outcome:
        if outcome.held is None:
            return Attempt(_left(planned, outcome.reason, completed), Stops.PROFILE)
        checked = _checked(planned, outcome.held, ports)
        if isinstance(checked, _Kept):
            return Attempt(_left(planned, checked.reason, completed), checked.stops)
        progress.entered_remover = True
        reason = ports.remove(checked, completed)
        # Refused with nothing gone, the locks held and the group still listing
        # as checked: the trouble is the group's own, and the next may go.
        alone = reason is None or (not completed and _locks_held(outcome.held))
        if alone and reason is not None:
            again = ports.revalidate(outcome.held, group, ports.invocation)
            alone = not isinstance(again, PreservationReason)
    stops = Stops.NOTHING if alone else Stops.PROFILE
    return Attempt(_left(planned, reason, completed), stops)


@contextlib.contextmanager
def preserve_primary(
    primary: BaseException | None, operation: str
) -> cabc.Generator[None]:
    """Keep the initiating exception visible across secondary cleanup.

    For example, a release failure alone propagates. During cancellation
    only its type and operation are added to the original exception.

    Yields
    ------
    None
        One cleanup or reporting action.
    """
    try:
        yield
    except BaseException as secondary:
        if primary is None:
            raise
        primary.add_note(f"{operation} also failed ({type(secondary).__name__})")


@contextlib.contextmanager
def _guarded(
    guard: contextlib.AbstractContextManager[GuardOutcome],
) -> cabc.Generator[GuardOutcome]:
    """Preserve a failed operation even when the profile exit also fails.

    For example, a release error after an interrupted unlink must not turn
    the cancellation into an ordinary removal error.

    Yields
    ------
    GuardOutcome
        The original acquisition result.
    """
    with contextlib.ExitStack() as exits:
        outcome = exits.enter_context(guard)
        try:
            yield outcome
        except BaseException as primary:
            # Deliver the actual exception to the guard. ExitStack consumes
            # its callbacks even on failure, so the outer exit cannot retry.
            with preserve_primary(primary, "Profile guard release"):
                exits.__exit__(type(primary), primary, primary.__traceback__)
            raise


def attempt_group(
    planned: contracts.GroupDisposition, identity: FileIdentity, ports: AttemptPorts
) -> Attempt:
    """Attempt one planned group and record what became of it.

    The caller must hold the unit's lease and have applied the whole-target veto.
    One record is made however an attempt ends, save that a second interrupt
    while the first is recorded, or one between the last check and the record,
    leaves none.

    Parameters
    ----------
    planned : contracts.GroupDisposition
        The group and its estimate.
    identity : FileIdentity
        The target directory's identity when it was planned.
    ports : AttemptPorts
        What is asked and done.

    Returns
    -------
    Attempt
        The record, also handed to ``ports.record``, and what it stops.

    Raises
    ------
    ValueError
        If the group's state is not ``planned``; nothing is asked or recorded.
    BaseException
        Whatever a port raised, an interrupt included, once the record is made.
    """  # ruff: ignore[extraneous-docstring-exception] - the ports raise it.
    if planned.state is not GroupState.PLANNED:
        msg = f"only a planned group is attempted, not a {planned.state} one"
        raise ValueError(msg)
    progress = _Progress()
    try:
        attempt = _attempted(planned, identity, ports, progress)
    except BaseException as error:
        # The original parent handles have closed. A fresh lookup cannot tell
        # whether the final unlink ran or the parent simply moved.
        if progress.completed:
            progress.completed.pop()
        reason = PreservationReason.REMOVAL_FAILED
        if isinstance(error, KeyboardInterrupt):
            reason = PreservationReason.CANCELLED
        state = GroupState.FAILED if progress.entered_remover else GroupState.PRESERVED
        with preserve_primary(error, "Group recording"):
            ports.record(
                contracts.GroupDisposition(
                    planned.group,
                    state,
                    reason,
                    tuple(progress.completed),
                    planned.estimated_bytes,
                )
            )
        raise
    ports.record(attempt.record)
    return attempt
