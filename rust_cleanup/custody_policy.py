"""Pure compatibility and release decisions for supervised lease custody.

The adapters supply parsed offer kinds and observed scope populations. This
module decides whether a strict launch can preserve ownership, and when custody
may end, without reading descriptors or state.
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


def may_release_custody(population: ScopePopulation) -> bool:
    """Release custody only when the scope is verified to be empty.

    Live work and unrecognized observations both retain the persistent fences,
    because a writer may still be using the build tree.

    Returns
    -------
    bool
        Whether the invocation's fences may be removed.

    Examples
    --------
    >>> may_release_custody(ScopePopulation.UNKNOWN)
    False
    """
    return population is ScopePopulation.EMPTY


MAX_LOCKS = 16


def has_bounded_distinct_compatible_locks(
    kind: OfferKind, locks: tuple[int, ...], *, strict: bool
) -> bool:
    """Accept bounded, distinct lease numbers with compatible provenance.

    This covers the count, the distinctness of the numbers and the offer's
    provenance. It does not check the descriptor floor or what a number refers
    to; the custody adapter does that. For example, an absent offer with one
    distinct lease is accepted.

    Returns
    -------
    bool
        Whether custody may acquire the offered locks.
    """
    return (
        0 < len(locks) <= MAX_LOCKS
        and len(set(locks)) == len(locks)
        and not refuses_offer(kind, strict=strict)
    )
