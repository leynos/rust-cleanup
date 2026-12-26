"""Run one managed workload under shared build-tree leases.

A gate launcher wraps the work that may write Cargo output - the admission
wait, the compilation, and supervised tools - in one invocation::

    rust-cleanup-lease -- make lint

The launcher resolves Cargo's target and build directories before it starts
anything, takes the shared lease for every managed unit in deterministic
order, and only then replaces itself with the workload. The lease descriptors
are made inheritable first, so the kernel keeps the lease until the last
process holding one of them exits, and signalling the launcher signals the
workload itself. Closing every copy releases the lease immediately, with no
PID, timestamp, or heartbeat inference.
The numbers are also published in ``RUST_CLEANUP_LEASE_FDS`` so a supervisor
that closes descriptors by default can pass them on.

A workload whose lease identity or registry cannot be established is refused
before it starts, because running unleased would let the cleaner delete the
tree it is about to use. A refusal exits 2, which a workload can also exit, so
``--refusal-fd`` lets a wrapper receive one bounded line naming the class.
A wrapper that must not stop a build passes ``--unleased-on-refusal``
instead; see :mod:`rust_cleanup.lease_unleased`.
"""

import contextlib
import dataclasses
import datetime as dt
import os
import sys
import typing as typ
from pathlib import Path

from rust_cleanup import lease_custody
from rust_cleanup.lease_arguments import build_parser, command_words
from rust_cleanup.lease_handoff import (
    handoff_environment,
    inherited_descriptors,
    listed_descriptors,
)
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_lock_targets import Workload
from rust_cleanup.lease_policy import lease_units_for
from rust_cleanup.lease_refusal import (
    RefusalChannel,
    RefusalClass,
    names_a_lease,
    refuse_lease_collision,
    report_lease_collision,
)
from rust_cleanup.lease_registry import Lease, LeaseRegistry
from rust_cleanup.lease_revalidation import environment_changed
from rust_cleanup.lease_streams import fill_standard_descriptors, write_units
from rust_cleanup.lease_unleased import UnleasedStart, start_unleased
from rust_cleanup.lease_workload import start_workload
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

EXIT_REFUSED = 2

# Named so the call site reads as a policy choice rather than a bare flag.
_NOT_INHERITED = False


def _utc_now() -> dt.datetime:
    """Return the current time in UTC.

    Returns
    -------
    datetime.datetime
        An aware timestamp.
    """
    return dt.datetime.now(dt.UTC)


def _acquire_all(
    registry: LeaseRegistry,
    units: cabc.Sequence[Path],
    *,
    wait: bool,
    marker: int | None = None,
) -> tuple[LeaseStatus, list[Lease], bool]:
    """Acquire every unit's shared lease in order, releasing partial success.

    A partial acquisition is released before its outcome is reported, so its
    descriptor identities are gone by then. The marker is therefore checked
    against each newly acquired lease while it is still open, and a collision
    releases everything and reports ``ACQUIRED`` with no lease, so the caller
    refuses without writing into a lock file.

    Parameters
    ----------
    registry : LeaseRegistry
        Registry the leases are taken from.
    units : collections.abc.Sequence[pathlib.Path]
        Managed units in acquisition order.
    wait : bool
        Whether to wait for an exclusive holder instead of refusing.
    marker : int | None, default=None
        Refusal-marker descriptor to check against each acquired lease.

    Returns
    -------
    tuple[LeaseStatus, list[Lease], bool]
        The outcome, the held leases, and whether the marker named a lease. A
        failed or colliding outcome holds none.
    """
    held: list[Lease] = []
    try:
        for unit in units:
            status, lease = registry.acquire_shared(unit, wait=wait)
            if status is not LeaseStatus.ACQUIRED or lease is None:
                _release(held)
                return status, [], False
            if names_a_lease(marker, lease.descriptors):
                lease.release()
                _release(held)
                return LeaseStatus.ACQUIRED, [], True
            held.append(lease)
    except BaseException:
        _release(held)
        raise
    return LeaseStatus.ACQUIRED, held, False


def _release(held: cabc.Sequence[Lease]) -> None:
    """Release every lease in reverse acquisition order."""
    for lease in reversed(held):
        lease.release()


def _run(
    execution: _Execution,
    leases: cabc.Sequence[Lease],
    lock_directory: Path,
) -> int:
    """Become the execution's workload with the lease descriptors inherited.

    Parameters
    ----------
    execution : _Execution
        The resolved invocation whose command, environment, and refusal
        channel the workload runs with.
    leases : collections.abc.Sequence[Lease]
        Held leases whose descriptors are passed to the child.
    lock_directory : pathlib.Path
        Registry directory an inherited descriptor must belong to.

    Returns
    -------
    int
        A refusal or start-failure status. A started workload does not return.
    """
    own = inherited_descriptors(leases)
    if own is None:
        return _refuse(
            execution,
            RefusalClass.DESCRIPTOR_HANDOFF,
            "cannot pass the build-tree lease to the workload",
            held=leases,
        )
    if execution.strict:
        _withhold(execution.channel.descriptor)
        peer = lease_custody.offer(execution.environment, lock_directory, own)
        if peer is None:
            return execution.channel.report(
                RefusalClass.DESCRIPTOR_HANDOFF,
                "cannot establish lease custody",
                EXIT_REFUSED,
            )
        with peer:
            child = dict(execution.environment)
            child[lease_custody.OFFER] = "v1:" + ",".join(map(str, own))
            child[lease_custody.CONTROL] = f"v1:{peer.fileno()}"
            return start_workload(execution.command, child)
    environment = handoff_environment(execution.environment, lock_directory, own)
    if environment is None:
        return _refuse(
            execution,
            RefusalClass.DESCRIPTOR_HANDOFF,
            "cannot pass an inherited build-tree lease to the workload",
            held=leases,
        )
    _withhold(execution.channel.descriptor)
    return start_workload(execution.command, environment)


def _withhold(descriptor: int | None) -> None:
    """Keep the marker descriptor out of a workload about to be exec'd.

    A descriptor the caller opened is inheritable, so without this it would
    pass to the workload, which could then forge a refusal.
    """
    if descriptor is not None:
        # A descriptor that is already gone cannot be inherited either.
        with contextlib.suppress(OSError):
            os.set_inheritable(descriptor, _NOT_INHERITED)


def _refuse(
    execution: _Execution,
    refusal: RefusalClass,
    message: str,
    *,
    held: cabc.Sequence[Lease] = (),
) -> int:
    """Refuse the start, or run it unleased when the caller asked for that.

    A refusal releases the leases before it reports, so waiting for a caller
    that never reads its marker pipe cannot hold them; a duplicate release from
    the caller's ``finally`` is harmless. An unleased start keeps them until
    exec, and takes its own locks first.

    Returns
    -------
    int
        The refusal status. A workload started unleased does not return.
    """
    journal = execution.unleased_journal
    if journal is None or not execution.command:
        _release(held)
        # Typed so that static analysis can follow the call to the channel.
        channel: RefusalChannel = execution.channel
        return channel.report(refusal, message, EXIT_REFUSED)
    registry = execution.registry or LeaseRegistry()
    start = UnleasedStart(
        journal,
        Workload(execution.command, execution.environment, execution.cwd),
        registry.directory,
        execution.wait,
        execution.now,
    )
    return start_unleased(start, refusal, message, refused_status=EXIT_REFUSED)


def _describe(status: LeaseStatus) -> tuple[RefusalClass, str]:
    """Return the refusal class and a bounded explanation of a refused acquisition.

    Returns
    -------
    tuple[RefusalClass, str]
        The refusal class a caller can act on, and human-readable text.
    """
    if status is LeaseStatus.BUSY:
        return (
            RefusalClass.BUSY,
            "refusing to start: another holder owns a managed build tree",
        )
    registry = "refusing to start: the build-tree lease registry is unavailable"
    return (RefusalClass.REGISTRY_UNAVAILABLE, f"{registry} or unsupported")


def main(
    argv: cabc.Sequence[str] | None = None,
    *,
    lease_registry: LeaseRegistry | None = None,
) -> int:
    """Run one workload under shared leases and return its status.

    Parameters
    ----------
    argv : collections.abc.Sequence[str] | None, default=None
        Command-line arguments; ``None`` reads :data:`sys.argv`.
    lease_registry : LeaseRegistry | None, default=None
        Registry to acquire from. ``None`` selects the default user registry.

    Returns
    -------
    int
        A refusal or start-failure status. A started workload replaces this
        process, so its status is the process's own.
    """
    fill_standard_descriptors()
    args = build_parser().parse_args(argv)
    command = command_words(args.command)
    channel = RefusalChannel(args.refusal_fd)
    cwd = Path.cwd()
    environment = dict(os.environ)
    collision = refuse_lease_collision(
        channel.descriptor, listed_descriptors(environment), EXIT_REFUSED
    )
    if collision is not None:
        return collision
    strict = args.lease_handoff is not None
    unsafe_fallback = strict and args.unleased_on_refusal is not None
    if unsafe_fallback or lease_custody.incompatible(environment, strict=strict):
        # An inherited number could alias the refusal marker itself.
        return RefusalChannel().report(
            RefusalClass.DESCRIPTOR_HANDOFF, "incompatible lease handoff", EXIT_REFUSED
        )
    execution = _Execution(
        strict=strict,
        command=command,
        units=(),
        cwd=cwd,
        environment=environment,
        registry=lease_registry,
        channel=channel,
        wait=not args.no_wait,
        # Printing units starts nothing, so there is nothing to run unleased.
        unleased_journal=None if args.print_units else args.unleased_on_refusal,
    )
    try:
        units = lease_units_for(cwd, command, environment)
    except LeaseIdentityError as error:
        return _refuse(execution, RefusalClass.UNRESOLVED, str(error))
    if args.print_units:
        # There is no stream to write to when descriptor 1 was closed.
        if sys.stdout:
            write_units(units, sys.stdout.buffer)
        return 0
    if not command:
        return _refuse(
            execution, RefusalClass.UNRESOLVED, "no workload command was given"
        )
    return _execute(dataclasses.replace(execution, units=units))


@dataclasses.dataclass(frozen=True, slots=True)
class _Execution:
    """The resolved invocation one launcher execution runs.

    Attributes
    ----------
    command : collections.abc.Sequence[str]
        Workload command words.
    units : collections.abc.Sequence[pathlib.Path]
        Managed units to lease in order.
    cwd : pathlib.Path
        Working directory the workload starts in.
    environment : collections.abc.Mapping[str, str]
        Environment snapshot Cargo's output directories were resolved from.
    registry : LeaseRegistry | None
        Injected registry, or ``None`` for the default user registry.
    channel : RefusalChannel
        Descriptor the caller asked a refusal to be named on.
    wait : bool
        Whether to wait for an exclusive holder instead of refusing.
    unleased_journal : pathlib.Path | None
        Journal for a refusal the workload runs past, or ``None`` to refuse.
    now : collections.abc.Callable[[], datetime.datetime]
        Clock the journal is stamped with.
    """

    command: cabc.Sequence[str]
    units: cabc.Sequence[Path]
    cwd: Path
    environment: cabc.Mapping[str, str]
    registry: LeaseRegistry | None
    channel: RefusalChannel
    strict: bool = False
    wait: bool = True
    unleased_journal: Path | None = None
    now: cabc.Callable[[], dt.datetime] = _utc_now


def _execute(execution: _Execution) -> int:
    """Acquire every unit, re-check the environment, and run the workload.

    Returns
    -------
    int
        A refusal or start-failure status. A started workload does not return.
    """
    registry = execution.registry or LeaseRegistry()
    status, leases, collided = _acquire_all(
        registry,
        execution.units,
        wait=execution.wait,
        marker=execution.channel.descriptor,
    )
    if collided:
        return report_lease_collision(EXIT_REFUSED)
    if status is not LeaseStatus.ACQUIRED:
        refusal_class, message = _describe(status)
        if status is LeaseStatus.BUSY:
            # A held tree is never started unleased.
            return execution.channel.report(refusal_class, message, EXIT_REFUSED)
        return _refuse(execution, refusal_class, message)
    try:
        refusal = environment_changed(
            execution.cwd,
            execution.command,
            execution.units,
            execution.environment,
        )
        if refusal is not None:
            return _refuse(
                execution,
                RefusalClass.ENVIRONMENT_CHANGED,
                refusal.message,
                held=leases,
            )
        return _run(execution, leases, registry.directory)
    finally:
        _release(leases)
