"""Run managed workloads under process-lifetime shared leases.

Resolve Cargo output units and acquire them in order before replacing the
launcher with the workload. Legacy descriptors remain inheritable. A trusted
strict v1 adapter waits for custody acknowledgement before starting writers.
Refusals exit 2 and name their class on ``--refusal-fd``. The fallback belongs to
:mod:`rust_cleanup.lease_unleased` and is unavailable to strict custody.
"""

import contextlib
import dataclasses
import datetime as dt
import functools
import os
import sys
import typing as typ
from pathlib import Path

from rust_cleanup import custody_protocol, lease_batch, lease_custody
from rust_cleanup.custody_process import PROCESS, CustodyProcess
from rust_cleanup.lease_arguments import build_parser, command_words
from rust_cleanup.lease_handoff import (
    handoff_environment,
    prepare_inherited_descriptors,
    prepare_strict_descriptors,
)
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_lock_targets import Workload
from rust_cleanup.lease_policy import lease_units_for
from rust_cleanup.lease_preflight import PreflightFailure, inspect_preflight
from rust_cleanup.lease_refusal import (
    RefusalChannel,
    RefusalClass,
    names_a_lease,
    report_lease_collision,
)
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.lease_revalidation import environment_changed
from rust_cleanup.lease_streams import fill_standard_descriptors, write_units
from rust_cleanup.lease_unleased import UnleasedStart, start_unleased
from rust_cleanup.lease_workload import start_workload
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.custody_diagnostics import CustodyCategory
    from rust_cleanup.lease_registry import Lease

type CustodianStarter = cabc.Callable[
    [cabc.Mapping[str, str], Path, tuple[int, ...]], lease_custody.CustodianStart
]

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


def _run(
    execution: _Execution,
    leases: cabc.Sequence[Lease],
    lock_directory: Path,
) -> int:
    """Become the execution's workload with the lease descriptors inherited.

    Returns
    -------
    int
        A refusal or start-failure status. A started workload does not return.
    """
    own = (
        prepare_strict_descriptors(leases)
        if execution.strict
        else prepare_inherited_descriptors(leases)
    )
    if own is None:
        return _refuse(
            execution,
            RefusalClass.DESCRIPTOR_HANDOFF,
            "cannot pass the build-tree lease to the workload",
            held=leases,
        )
    runner = _run_strict if execution.strict else _run_legacy
    return runner(execution, own, leases, lock_directory)


def _run_strict(
    execution: _Execution,
    own: tuple[int, ...],
    leases: cabc.Sequence[Lease],
    lock_directory: Path,
) -> int:
    """Start custody and execute the admitted workload.

    Returns
    -------
    int
        The refusal or workload-start status.
    """
    _withhold(execution.channel.descriptor)
    started = execution.custodian_start(execution.environment, lock_directory, own)
    peer = started.channel
    if peer is None:
        status = _refuse(
            execution,
            RefusalClass.DESCRIPTOR_HANDOFF,
            f"cannot establish lease custody: {started.failure or 'unavailable'}",
            held=leases,
        )
        # Release leases and write the refusal marker before syslog can stall.
        with contextlib.suppress(OSError):
            execution.report(started.failure or "unavailable")
        return status
    with peer:
        child = custody_protocol.child_environment(
            execution.environment, own, peer.fileno()
        )
        return start_workload(execution.command, child)


def _run_legacy(
    execution: _Execution,
    own: tuple[int, ...],
    leases: cabc.Sequence[Lease],
    lock_directory: Path,
) -> int:
    """Prepare legacy inheritance and execute the workload.

    Returns
    -------
    int
        The refusal or workload-start status.
    """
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
        lease_batch.release_all(held)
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


def _resolve_and_run(execution: _Execution, *, print_units: bool) -> int:
    """Resolve output units and either print them or start the invocation.

    Returns
    -------
    int
        The workload, refusal or unit-listing exit status.

    Examples
    --------
    With ``print_units=True``, the resolved paths are printed and the workload
    is not started. Otherwise, an empty workload is refused before acquisition.
    """
    try:
        units = lease_units_for(execution.cwd, execution.command, execution.environment)
    except LeaseIdentityError as error:
        return _refuse(execution, RefusalClass.UNRESOLVED, str(error))
    if print_units:
        # There is no stream to write to when descriptor 1 was closed.
        if sys.stdout:
            write_units(units, sys.stdout.buffer)
        return 0
    if not execution.command:
        return _refuse(
            execution,
            RefusalClass.UNRESOLVED,
            "no workload command was given",
        )
    return _execute(dataclasses.replace(execution, units=units))


def main(
    argv: cabc.Sequence[str] | None = None,
    *,
    lease_registry: LeaseRegistry | None = None,
    environment: cabc.Mapping[str, str] | None = None,
    process: CustodyProcess = PROCESS,
) -> int:
    """Run one workload under shared leases and return its status.

    Parameters
    ----------
    argv : collections.abc.Sequence[str] | None, default=None
        Command-line arguments; ``None`` reads :data:`sys.argv`.
    lease_registry : LeaseRegistry | None, default=None
        Registry to acquire from. ``None`` selects the default user registry.
    environment : collections.abc.Mapping[str, str] | None
        Explicit invocation environment, or a snapshot of ``os.environ``.
    process : CustodyProcess
        Custodian operations and the shared bounded diagnostic reporter.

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
    environment = dict(os.environ if environment is None else environment)
    strict = args.lease_handoff is not None
    refusal = inspect_preflight(
        custody_protocol.offer_kind(environment),
        marker_collision=names_a_lease(
            channel.descriptor, custody_protocol.marker_conflicts(environment)
        ),
        strict=strict,
        fallback=args.unleased_on_refusal is not None,
    )
    if refusal is PreflightFailure.MARKER_COLLISION:
        return report_lease_collision(EXIT_REFUSED)
    if refusal is PreflightFailure.INCOMPATIBLE:
        return channel.report(
            RefusalClass.DESCRIPTOR_HANDOFF, "incompatible lease handoff", EXIT_REFUSED
        )
    execution = _Execution(
        report=process.report,
        strict=strict,
        command=command,
        units=(),
        cwd=cwd,
        environment=environment,
        registry=lease_registry,
        custodian_start=functools.partial(
            lease_custody.start_custodian, process=process
        ),
        channel=channel,
        wait=not args.no_wait,
        # Printing units starts nothing, so there is nothing to run unleased.
        unleased_journal=None if args.print_units else args.unleased_on_refusal,
    )
    return _resolve_and_run(execution, print_units=args.print_units)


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
    custodian_start : CustodianStarter
        Command that starts strict custody after preparation.
    report : Callable[[str], None]
        Reporter for custody refusal after releasing all leases.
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
    custodian_start: CustodianStarter = lease_custody.start_custodian
    report: cabc.Callable[[CustodyCategory], None] = PROCESS.report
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
    acquisition = lease_batch.acquire_all(
        registry,
        execution.units,
        wait=execution.wait,
        marker=execution.channel.descriptor,
    )
    if acquisition.outcome is lease_batch.AcquisitionOutcome.MARKER_COLLISION:
        return report_lease_collision(EXIT_REFUSED)
    status, leases = LeaseStatus(acquisition.outcome.value), acquisition.leases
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
        lease_batch.release_all(leases)
