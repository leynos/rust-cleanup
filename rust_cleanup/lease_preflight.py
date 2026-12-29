"""Read-only preflight decisions before any marker reporting or lease acquisition.

The launcher owns reporting. This query identifies marker aliases before any
refusal could write into a lease, then applies custody compatibility policy.
"""

import enum

from rust_cleanup.custody_policy import OfferKind, refuses_offer


class PreflightFailure(enum.Enum):
    """The bounded refusal decisions the launcher reports."""

    MARKER_COLLISION = enum.auto()
    INCOMPATIBLE = enum.auto()


def inspect_preflight(
    kind: OfferKind,
    *,
    marker_collision: bool,
    strict: bool,
    fallback: bool,
) -> PreflightFailure | None:
    """Inspect inherited offers without writing to either diagnostic channel.

    Returns
    -------
    PreflightFailure | None
        The refusal decision, or None when launch preparation may proceed.
    """
    if marker_collision:
        return PreflightFailure.MARKER_COLLISION
    if refuses_offer(kind, strict=strict, fallback=fallback):
        return PreflightFailure.INCOMPATIBLE
    return None
