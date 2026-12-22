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
"""

import argparse
import contextlib
import dataclasses
import os
import typing as typ
from pathlib import Path

from rust_cleanup.cargo_dirs import build_lease_units
from rust_cleanup.lease_handoff import (
    child_environment,
    inherit_descriptors,
    inherited_descriptors,
    inherited_lease_descriptors,
    listed_descriptors,
)
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_refusal import (
    RefusalChannel,
    RefusalClass,
    descriptor_argument,
    names_a_lease,
    refuse_lease_collision,
    report_lease_collision,
)
from rust_cleanup.lease_registry import Lease, LeaseRegistry
from rust_cleanup.lease_revalidation import environment_changed
from rust_cleanup.lease_workload import start_workload
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

EXIT_REFUSED = 2

# Named so the call site reads as a policy choice rather than a bare flag.
_NOT_INHERITED = False


def build_parser() -> argparse.ArgumentParser:
    """Build the lease launcher's command-line parser.

    Returns
    -------
    argparse.ArgumentParser
        The configured parser.
    """
    parser = argparse.ArgumentParser(
        prog="rust-cleanup-lease",
        description=(
            "Hold shared Cargo build-tree leases while running a managed workload."
        ),
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="refuse instead of waiting when another holder owns the tree",
    )
    parser.add_argument(
        "--print-units",
        action="store_true",
        help="print the resolved managed units and exit without running",
    )
    parser.add_argument(
        "--refusal-fd",
        type=descriptor_argument,
        metavar="FD",
        help=(
            "write one bounded refusal marker line to this writable descriptor "
            "when the launcher refuses"
        ),
    )
    parser.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        metavar="COMMAND",
        help="workload to run under the leases, usually after --",
    )
    return parser


def _command_words(remainder: cabc.Sequence[str]) -> list[str]:
    """Return the wrapped command without an argparse remainder separator.

    Returns
    -------
    list[str]
        The command words.
    """
    words = list(remainder)
    if words and words[0] == "--":
        return words[1:]
    return words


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
        return _refuse_handoff(
            execution, leases, "cannot pass the build-tree lease to the workload"
        )
    inherited = inherited_lease_descriptors(execution.environment, lock_directory)
    if not inherit_descriptors(inherited):
        return _refuse_handoff(
            execution,
            leases,
            "cannot pass an inherited build-tree lease to the workload",
        )
    descriptors = tuple(dict.fromkeys((*inherited, *own)))
    environment_for_child = child_environment(execution.environment, descriptors)
    _withhold(execution.channel.descriptor)
    return start_workload(execution.command, environment_for_child)


def _withhold(descriptor: int | None) -> None:
    """Keep the marker descriptor out of a workload about to be exec'd.

    A descriptor the caller opened is inheritable, so without this it would
    pass to the workload, which could then forge a refusal.
    """
    if descriptor is not None:
        # A descriptor that is already gone cannot be inherited either.
        with contextlib.suppress(OSError):
            os.set_inheritable(descriptor, _NOT_INHERITED)


def _refuse_handoff(
    execution: _Execution, leases: cabc.Sequence[Lease], message: str
) -> int:
    """Release the leases, then report a descriptor hand-off refusal.

    Releasing first means waiting for a caller that never reads its marker
    pipe cannot hold the leases. A duplicate release from the caller's
    ``finally`` is harmless.

    Returns
    -------
    int
        The refusal status.
    """
    _release(leases)
    return execution.channel.report(
        RefusalClass.DESCRIPTOR_HANDOFF, message, EXIT_REFUSED
    )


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
    args = build_parser().parse_args(argv)
    command = _command_words(args.command)
    channel = RefusalChannel(args.refusal_fd)
    cwd = Path.cwd()
    environment = dict(os.environ)
    collision = refuse_lease_collision(
        channel.descriptor, listed_descriptors(environment), EXIT_REFUSED
    )
    if collision is not None:
        return collision
    try:
        units = build_lease_units(cwd, command, environment)
    except LeaseIdentityError as error:
        return channel.report(RefusalClass.UNRESOLVED, str(error), EXIT_REFUSED)
    if args.print_units:
        for unit in units:
            print(unit)
        return 0
    if not command:
        return channel.report(
            RefusalClass.UNRESOLVED,
            "no workload command was given",
            EXIT_REFUSED,
        )
    execution = _Execution(
        command=command,
        units=units,
        cwd=cwd,
        environment=environment,
        registry=lease_registry,
        channel=channel,
    )
    return _execute(execution, wait=not args.no_wait)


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
    """

    command: cabc.Sequence[str]
    units: cabc.Sequence[Path]
    cwd: Path
    environment: cabc.Mapping[str, str]
    registry: LeaseRegistry | None
    channel: RefusalChannel


def _execute(execution: _Execution, *, wait: bool) -> int:
    """Acquire every unit, re-check the environment, and run the workload.

    Returns
    -------
    int
        The workload's status, or a refusal status before anything ran.
    """
    registry = execution.registry or LeaseRegistry()
    status, leases, collided = _acquire_all(
        registry, execution.units, wait=wait, marker=execution.channel.descriptor
    )
    if collided:
        return report_lease_collision(EXIT_REFUSED)
    if status is not LeaseStatus.ACQUIRED:
        refusal, message = _describe(status)
        return execution.channel.report(refusal, message, EXIT_REFUSED)
    try:
        refusal = environment_changed(
            execution.cwd,
            execution.command,
            execution.units,
            execution.environment,
        )
        if refusal is not None:
            # Release before reporting: a marker write into an unread pipe
            # must not hold the leases open while it waits for a reader.
            _release(leases)
            return execution.channel.report(
                RefusalClass.ENVIRONMENT_CHANGED,
                refusal.message,
                EXIT_REFUSED,
            )
        return _run(execution, leases, registry.directory)
    finally:
        _release(leases)
