"""Read-only preflight decisions before any marker reporting or lease acquisition.

The launcher owns reporting. This query identifies marker aliases before any
refusal could write into a lease, then applies custody compatibility policy.
"""

import enum
import typing as typ

from rust_cleanup.custody_policy import OfferKind, refuses_offer
from rust_cleanup.custody_protocol import incompatible, marker_conflicts
from rust_cleanup.lease_refusal import names_a_lease

if typ.TYPE_CHECKING:
    import collections.abc as cabc


class PreflightFailure(enum.Enum):
    """The bounded refusal decisions the launcher reports."""

    MARKER_COLLISION = enum.auto()
    INCOMPATIBLE = enum.auto()


def inspect_preflight(
    environment: cabc.Mapping[str, str],
    marker: int | None,
    *,
    strict: bool,
    fallback: bool,
) -> PreflightFailure | None:
    """Inspect inherited offers without writing to either diagnostic channel.

    Returns
    -------
    PreflightFailure | None
        The refusal decision, or None when launch preparation may proceed.
    """
    if names_a_lease(marker, marker_conflicts(environment)):
        return PreflightFailure.MARKER_COLLISION
    if refuses_offer(
        OfferKind.ABSENT, strict=strict, fallback=fallback
    ) or incompatible(environment, strict=strict):
        return PreflightFailure.INCOMPATIBLE
    return None
