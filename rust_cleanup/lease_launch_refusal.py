"""Release held leases before reporting a refusal or starting fallback work.

The launcher, acquisition command and legacy handoff call this refusal command.
Strict startup receives a bound refusal callback and completes it before its
custody diagnostic. Legacy startup uses the same release and reporting order
when inherited handoff fails. Only the legacy policy can request fallback.
"""

import typing as typ

from rust_cleanup import (
    lease_batch,
)
from rust_cleanup.lease_lock_targets import Workload
from rust_cleanup.lease_refusal import (
    RefusalChannel,
    RefusalClass,
)
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.lease_unleased import UnleasedStart, start_unleased
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.lease_launch_state import Execution
    from rust_cleanup.lease_registry import Lease

EXIT_REFUSED = 2


def _refuse(
    execution: Execution,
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
