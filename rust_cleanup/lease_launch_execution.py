"""Acquire, revalidate and release invocation leases around the selected start.

Strict startup and legacy inheritance own their handoff operations. This command
retains ownership of the acquired leases until either start or refusal ends.
"""

import functools as ft
import typing as typ

from rust_cleanup import (
    lease_batch,
    lease_strict_start,
)
from rust_cleanup.lease_handoff import (
    prepare_inherited_descriptors,
    prepare_strict_descriptors,
)
from rust_cleanup.lease_launch_refusal import _describe, _refuse
from rust_cleanup.lease_legacy_start import _run_legacy
from rust_cleanup.lease_refusal import (
    RefusalClass,
    names_a_lease,
    report_lease_collision,
)
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.lease_revalidation import environment_changed
from rust_cleanup.lease_workload import start_workload
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.lease_launch_state import Execution
    from rust_cleanup.lease_registry import Lease

EXIT_REFUSED = 2


def _run(
    execution: Execution,
    leases: cabc.Sequence[Lease],
    lock_directory: Path,
) -> int:
    """Become the workload or return its refusal status.

    Returns
    -------
    int
        Refusal or workload status.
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
    if execution.strict:
        refuse = ft.partial(
            _refuse, execution, RefusalClass.DESCRIPTOR_HANDOFF, held=leases
        )
        ports = lease_strict_start.StartPorts(
            ft.partial(execution.custodian_start, execution.offer_kind),
            refuse,
            execution.report,
            execution.workload or start_workload,
        )
        workload = lease_strict_start.StrictWorkload(
            execution.command, execution.environment, execution.channel.descriptor
        )
        return lease_strict_start.run_strict(ports, workload, own, lock_directory)
    return _run_legacy(execution, own, leases, lock_directory)


def _execute(execution: Execution) -> int:
    """Acquire every unit, re-check the environment, and run the workload.

    Returns
    -------
    int
        A refusal or start-failure status. A started workload does not return.
    """
    registry = execution.registry or LeaseRegistry()
    marker = execution.channel.descriptor
    acquisition = lease_batch.acquire_all(
        registry,
        execution.units,
        wait=execution.wait,
        # A marker that aliases an owned lock file must never be written to.
        rejects=lambda lease: names_a_lease(marker, lease.descriptors),
    )
    if isinstance(acquisition, lease_batch.RejectedLease):
        return report_lease_collision(EXIT_REFUSED)
    status, leases = acquisition.status, acquisition.leases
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
