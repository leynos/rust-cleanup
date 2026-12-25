"""The sweep's lease registry, and what it reports.

A build's launcher takes leases from the same registry and reports nothing,
since it has no channel that could not disturb the build.
"""

import typing as typ

from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.observability import EventPort


def sweep_registry(
    events: EventPort, correlation: str, warn: cabc.Callable[[str], None]
) -> LeaseRegistry:
    """Return the sweep's lease registry, reporting unpublished sidecars.

    The registry is found from the environment, as the launcher's is, so that
    receipts do not split it. A sidecar that cannot be published leaves its lock
    safe, and would otherwise go unseen. The journal record counts it; the
    warning names the unit by digest and the step that failed, never by path.

    Returns
    -------
    LeaseRegistry
        The default registry.
    """

    def unpublished(unit_digest: str, step: str) -> None:
        """Report one failed publication."""
        warn(f"unit sidecar not published: unit={unit_digest} step={step}")
        events.emit(
            "sidecar_publication",
            "finish",
            outcome="failed",
            correlation=correlation,
        )

    return LeaseRegistry(on_unpublished=unpublished)
