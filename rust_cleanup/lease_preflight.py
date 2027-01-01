"""Read-only preflight decisions before any marker reporting or lease acquisition.

The launcher checks for marker aliases and owns reporting. This query maps
the caller's collision result to a refusal before applying custody compatibility
policy.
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

    A marker collision takes precedence over an incompatible offer, so the
    launcher never writes a refusal into a lease file.

    Parameters
    ----------
    kind : OfferKind
        Protocol provenance of the inherited environment.
    marker_collision : bool
        Whether the refusal-marker descriptor names an inherited lease.
    strict : bool
        Whether the caller asked for supervised custody.
    fallback : bool
        Whether the caller allowed an unleased start after a refusal.

    Returns
    -------
    PreflightFailure | None
        The refusal decision, or None when launch preparation may proceed.

    Examples
    --------
    >>> inspect_preflight(
    ...     OfferKind.ABSENT, marker_collision=False, strict=True, fallback=False
    ... ) is None
    True
    """
    if marker_collision:
        return PreflightFailure.MARKER_COLLISION
    if refuses_offer(kind, strict=strict, fallback=fallback):
        return PreflightFailure.INCOMPATIBLE
    return None
