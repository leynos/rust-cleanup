"""Run one managed workload under shared build-tree leases.

A gate launcher wraps the work that may write Cargo output - the admission
wait, the compilation, and any supervised test or tool that still reads the
artefacts - in a single invocation of this command::

    rust-cleanup-lease -- make lint

The launcher resolves Cargo's target and build directories before it starts
anything, takes the shared lease for every managed unit in deterministic
order, and only then runs the workload. The lease descriptors are made
inheritable and passed to the child, so the kernel keeps the lease until the
last process holding one of them exits. Killing the launcher therefore does
not release protection while a supervised child still runs; closing every
copy releases it immediately, with no PID, timestamp, or heartbeat inference.
The descriptor numbers are also published in ``RUST_CLEANUP_LEASE_FDS`` so a
supervisor that closes descriptors by default can pass them on explicitly.

A workload whose lease identity or registry cannot be established is refused
before it starts. Running without a lease would let the cleaner delete the
tree this workload is about to use, so a managed invocation never degrades to
an unleased one by itself.
"""

import argparse
import dataclasses
import errno
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - executing the operator's workload is the purpose.
import sys
import typing as typ
from pathlib import Path

from rust_cleanup.cargo_dirs import build_lease_units
from rust_cleanup.lease_handoff import (
    child_environment,
    inherit_descriptors,
    inherited_descriptors,
    inherited_lease_descriptors,
)
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_registry import Lease, LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

EXIT_REFUSED = 2
EXIT_NOT_EXECUTABLE = 126
EXIT_NOT_FOUND = 127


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
    registry: LeaseRegistry, units: cabc.Sequence[Path], *, wait: bool
) -> tuple[LeaseStatus, list[Lease]]:
    """Acquire every unit's shared lease in order, releasing partial success.

    Parameters
    ----------
    registry : LeaseRegistry
        Registry the leases are taken from.
    units : collections.abc.Sequence[pathlib.Path]
        Managed units in acquisition order.
    wait : bool
        Whether to wait for an exclusive holder instead of refusing.

    Returns
    -------
    tuple[LeaseStatus, list[Lease]]
        The outcome and the held leases. A failed outcome holds none.
    """
    held: list[Lease] = []
    try:
        for unit in units:
            status, lease = registry.acquire_shared(unit, wait=wait)
            if status is not LeaseStatus.ACQUIRED or lease is None:
                for acquired in reversed(held):
                    acquired.release()
                return status, []
            held.append(lease)
    except BaseException:
        for acquired in reversed(held):
            acquired.release()
        raise
    return LeaseStatus.ACQUIRED, held


def _describe(status: LeaseStatus) -> str:
    """Return a bounded explanation of a refused acquisition.

    Returns
    -------
    str
        Human-readable refusal text.
    """
    if status is LeaseStatus.BUSY:
        return "another holder owns a managed build tree"
    return "the build-tree lease registry is unavailable or unsupported"


def _working_directory_changed(cwd: Path) -> bool:
    """Report whether the process working directory no longer names ``cwd``.

    Returns
    -------
    bool
        Whether the directory moved, vanished, or cannot be read.
    """
    try:
        return Path.cwd() != cwd
    except OSError:
        return True


def _outputs_changed(
    cwd: Path,
    command: cabc.Sequence[str],
    units: cabc.Sequence[Path],
    environment: cabc.Mapping[str, str],
) -> bool:
    """Report whether Cargo's output directories changed after the wait.

    The launcher may wait behind a cleaner's exclusive lease. Configuration can
    change during that wait, so the lease set is resolved again immediately
    before the workload starts; a different set cannot be covered by the leases
    already held. The remaining instruction-to-exec gap is unavoidable, but a
    stale set across an unbounded wait is not.

    Returns
    -------
    bool
        Whether the start must be refused.
    """
    try:
        current = build_lease_units(cwd, command, environment)
    except LeaseIdentityError as error:
        print(f"rust-cleanup-lease: {error}", file=sys.stderr)
        return True
    if current == tuple(units):
        return False
    print(
        "rust-cleanup-lease: refusing to start: Cargo's output directories "
        "changed after the lease was acquired",
        file=sys.stderr,
    )
    return True


def _environment_changed(
    cwd: Path,
    command: cabc.Sequence[str],
    units: cabc.Sequence[Path],
    environment: cabc.Mapping[str, str],
) -> bool:
    """Report whether the leased environment no longer matches the workload.

    Returns
    -------
    bool
        Whether the start must be refused.
    """
    if _working_directory_changed(cwd):
        print(
            "rust-cleanup-lease: refusing to start: the working directory "
            "changed after the lease was acquired",
            file=sys.stderr,
        )
        return True
    return _outputs_changed(cwd, command, units, environment)


def _wait_for(process: subprocess.Popen) -> int:
    """Wait for the workload, surviving terminal interrupts it also receives.

    Returns
    -------
    int
        The workload's raw wait status.
    """
    while True:
        try:
            return process.wait()
        except KeyboardInterrupt:
            # The terminal delivered the signal to the child too. Wait for it
            # rather than abandoning a workload that still holds the lease.
            continue


def _run(
    command: cabc.Sequence[str],
    leases: cabc.Sequence[Lease],
    environment: cabc.Mapping[str, str],
    lock_directory: Path,
) -> int:
    """Run ``command`` with the lease descriptors inherited by every child.

    Parameters
    ----------
    command : collections.abc.Sequence[str]
        Workload command words.
    leases : collections.abc.Sequence[Lease]
        Held leases whose descriptors are passed to the child.
    environment : collections.abc.Mapping[str, str]
        The launcher's environment snapshot.
    lock_directory : pathlib.Path
        Registry directory an inherited descriptor must belong to.

    Returns
    -------
    int
        The workload's exit status, or a shell-style error status.

    Raises
    ------
    OSError
        If starting the workload fails for a reason other than a known
        shell-style status.
    """
    own = inherited_descriptors(leases)
    if own is None:
        return EXIT_REFUSED
    inherited = inherited_lease_descriptors(environment, lock_directory)
    inherit_descriptors(inherited)
    descriptors = tuple(dict.fromkeys((*inherited, *own)))
    environment_for_child = child_environment(environment, descriptors)
    try:
        with subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - operator's argv, no shell.
            list(command), env=environment_for_child, pass_fds=descriptors
        ) as process:
            status = _wait_for(process)
    except FileNotFoundError:
        print(f"rust-cleanup-lease: command not found: {command[0]}", file=sys.stderr)
        return EXIT_NOT_FOUND
    except PermissionError:
        print(
            f"rust-cleanup-lease: command is not executable: {command[0]}",
            file=sys.stderr,
        )
        return EXIT_NOT_EXECUTABLE
    except OSError as error:
        if error.errno == errno.ENOEXEC:
            print(
                f"rust-cleanup-lease: command has an unrecognized executable "
                f"format: {command[0]}",
                file=sys.stderr,
            )
            return EXIT_NOT_EXECUTABLE
        raise
    return status if status >= 0 else 128 - status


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
        The workload's status, or a refusal status before anything ran.
    """
    args = build_parser().parse_args(argv)
    command = _command_words(args.command)
    cwd = Path.cwd()
    environment = dict(os.environ)
    try:
        units = build_lease_units(cwd, command, environment)
    except LeaseIdentityError as error:
        print(f"rust-cleanup-lease: {error}", file=sys.stderr)
        return EXIT_REFUSED
    if args.print_units:
        for unit in units:
            print(unit)
        return 0
    if not command:
        print("rust-cleanup-lease: no workload command was given", file=sys.stderr)
        return EXIT_REFUSED
    execution = _Execution(
        command=command,
        units=units,
        cwd=cwd,
        environment=environment,
        registry=lease_registry,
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
    """

    command: cabc.Sequence[str]
    units: cabc.Sequence[Path]
    cwd: Path
    environment: cabc.Mapping[str, str]
    registry: LeaseRegistry | None


def _execute(execution: _Execution, *, wait: bool) -> int:
    """Acquire every unit, re-check the environment, and run the workload.

    Returns
    -------
    int
        The workload's status, or a refusal status before anything ran.
    """
    registry = execution.registry or LeaseRegistry()
    status, leases = _acquire_all(registry, execution.units, wait=wait)
    if status is not LeaseStatus.ACQUIRED:
        print(
            f"rust-cleanup-lease: refusing to start: {_describe(status)}",
            file=sys.stderr,
        )
        return EXIT_REFUSED
    try:
        if _environment_changed(
            execution.cwd,
            execution.command,
            execution.units,
            execution.environment,
        ):
            return EXIT_REFUSED
        return _run(
            execution.command, leases, execution.environment, registry.directory
        )
    finally:
        for lease in leases:
            lease.release()
