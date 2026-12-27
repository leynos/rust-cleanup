"""Pure compatibility decisions for supervised lease custody.

The protocol adapter supplies parsed offer kinds. This module decides whether
a strict launch can preserve ownership without reading descriptors or state.
"""

import enum


class OfferKind(enum.Enum):
    """Protocol provenance parsed before descriptor acquisition."""

    ABSENT = enum.auto()
    LEGACY = enum.auto()
    NEUTRAL = enum.auto()


def refuses_offer(kind: OfferKind, *, strict: bool, fallback: bool = False) -> bool:
    """Reject offers that cannot preserve the requested ownership contract.

    Returns
    -------
    bool
        Whether a nested offer, mixed protocol or unleased fallback is refused.
    """
    return kind is OfferKind.NEUTRAL or (
        strict and (kind is OfferKind.LEGACY or fallback)
    )


class ScopePopulation(enum.Enum):
    """The observed population boundary that controls custody release."""

    UNKNOWN = enum.auto()
    POPULATED = enum.auto()
    EMPTY = enum.auto()
