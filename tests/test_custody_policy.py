"""Pure offer compatibility is independent of descriptors and kernel state.

The decision table checks the launcher's ownership choices before the
protocol adapter allocates a control channel.
"""

import pytest

from rust_cleanup.custody_policy import (
    OfferKind,
    ScopePopulation,
    has_bounded_distinct_compatible_locks,
    may_release_custody,
    refuses_offer,
)


@pytest.mark.parametrize("kind", list(OfferKind))
@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("fallback", [False, True])
def test_compatibility_requires_the_selected_ownership_contract(
    kind: OfferKind, *, strict: bool, fallback: bool
) -> None:
    """Neutral offers cannot nest, and strict launches cannot weaken custody."""
    accepted = {OfferKind.ABSENT, OfferKind.LEGACY}
    if strict:
        accepted = set() if fallback else {OfferKind.ABSENT}
    assert refuses_offer(kind, strict=strict, fallback=fallback) is (
        kind not in accepted
    ), "offer compatibility must preserve the selected ownership contract"


@pytest.mark.parametrize(
    ("locks", "accepted"),
    [
        ((), False),
        ((2,), True),
        ((3,), True),
        ((3, 3), False),
        (tuple(range(3, 19)), True),
        (tuple(range(3, 20)), False),
    ],
)
@pytest.mark.parametrize("kind", list(OfferKind))
@pytest.mark.parametrize("strict", [False, True])
def test_descriptor_policy_bounds(
    locks: tuple[int, ...], kind: OfferKind, *, accepted: bool, strict: bool
) -> None:
    """Malformed lock offers cannot cross the pure custody acceptance boundary."""
    expected = accepted and not refuses_offer(kind, strict=strict)
    assert (
        has_bounded_distinct_compatible_locks(kind, locks, strict=strict) is expected
    ), "descriptor bounds and provenance jointly authorize custody"


@pytest.mark.parametrize("population", list(ScopePopulation))
def test_only_a_verified_empty_scope_releases_custody(
    population: ScopePopulation,
) -> None:
    """Live work and unrecognized observations both retain custody."""
    assert may_release_custody(population) is (population is ScopePopulation.EMPTY), (
        "only verified emptiness authorizes release"
    )
