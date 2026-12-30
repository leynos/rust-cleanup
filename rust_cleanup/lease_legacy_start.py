"""Prepare inherited lease descriptors and execute the legacy workload.

Acquisition supplies held leases. Failed handoff uses the shared refusal
command so its release and fallback ordering stays consistent with strict mode.
"""

import typing as typ

from rust_cleanup import (
    lease_strict_start,
)
from rust_cleanup.lease_handoff import (
    handoff_environment,
)
from rust_cleanup.lease_launch_refusal import _refuse
from rust_cleanup.lease_refusal import (
    RefusalClass,
)
from rust_cleanup.lease_workload import start_workload

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.lease_launch_state import Execution
    from rust_cleanup.lease_registry import Lease

EXIT_REFUSED = 2


def _run_legacy(
    execution: Execution,
    own: tuple[int, ...],
    leases: cabc.Sequence[Lease],
    lock_directory: Path,
) -> int:
    """Return the legacy handoff refusal or workload execution status.

    Returns
    -------
    int
        Refusal or workload status.
    """
    environment = handoff_environment(execution.environment, lock_directory, own)
    if environment is None:
        return _refuse(
            execution,
            RefusalClass.DESCRIPTOR_HANDOFF,
            "cannot pass an inherited build-tree lease to the workload",
            held=leases,
        )
    lease_strict_start.withhold_descriptor(execution.channel.descriptor)
    return (execution.workload or start_workload)(execution.command, environment)
