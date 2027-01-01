"""Run managed workloads under process-lifetime shared leases.

Resolve Cargo output units and acquire them in order before replacing the
launcher with the workload. Legacy descriptors remain inheritable. A trusted
strict v1 adapter waits for custody acknowledgement before starting writers.
Refusals exit 2 and name their class on ``--refusal-fd``. The fallback belongs to
:mod:`rust_cleanup.lease_unleased` and is unavailable to strict custody.
"""

import dataclasses
import os
import sys
import typing as typ
from pathlib import Path

from rust_cleanup import (
    custody_protocol,
    lease_strict_start,
)
from rust_cleanup.lease_arguments import build_parser, command_words
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_launch_dependencies import LaunchDependencies
from rust_cleanup.lease_launch_execution import _execute
from rust_cleanup.lease_launch_refusal import _refuse
from rust_cleanup.lease_launch_state import Execution
from rust_cleanup.lease_policy import lease_units_for
from rust_cleanup.lease_preflight import PreflightFailure, inspect_preflight
from rust_cleanup.lease_refusal import (
    RefusalChannel,
    RefusalClass,
    names_a_lease,
    report_lease_collision,
)
from rust_cleanup.lease_streams import fill_standard_descriptors, write_units

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.lease_registry import LeaseRegistry


EXIT_REFUSED = 2


def _resolve_and_run(execution: Execution, *, print_units: bool) -> int:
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
    dependencies: LaunchDependencies | None = None,
) -> int:
    """Run one workload under shared leases and return its status.

    Parameters
    ----------
    argv : collections.abc.Sequence[str] | None, default=None
        Command-line arguments; ``None`` reads :data:`sys.argv`.
    lease_registry : LeaseRegistry | None, default=None
        Registry to acquire from. ``None`` selects the default user registry.
    environment : collections.abc.Mapping[str, str] | None, default=None
        Inherited environment to classify and pass on. ``None`` reads
        :data:`os.environ`. Its ``XDG_STATE_HOME`` and ``HOME`` also place the
        default registry.
    dependencies : LaunchDependencies | None, default=None
        Custody process and workload effects. ``None`` selects the real ones.

    Returns
    -------
    int
        A refusal or start-failure status. A started workload replaces this
        process, so its status is the process's own.
    """
    fill_standard_descriptors()
    dependencies = dependencies or LaunchDependencies()
    args = build_parser().parse_args(argv)
    command = command_words(args.command)
    channel = RefusalChannel(args.refusal_fd)
    cwd = Path.cwd()
    environment = dict(os.environ if environment is None else environment)
    kind = custody_protocol.offer_kind(environment)
    strict = args.lease_handoff is not None
    refusal = inspect_preflight(
        kind,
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
    execution = Execution(
        workload=dependencies.workload,
        report=dependencies.process.report,
        offer_kind=kind,
        strict=strict,
        command=command,
        units=(),
        cwd=cwd,
        environment=environment,
        registry=lease_registry,
        custodian_start=lease_strict_start.bind_starter(dependencies.process),
        channel=channel,
        wait=not args.no_wait,
        # Printing units starts nothing, so there is nothing to run unleased.
        unleased_journal=None if args.print_units else args.unleased_on_refusal,
    )
    return _resolve_and_run(execution, print_units=args.print_units)
