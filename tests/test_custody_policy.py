"""Pure offer compatibility is independent of descriptors and kernel state.

The decision table checks the launcher's ownership choices before the
protocol adapter allocates a control channel.
"""

import pytest

from rust_cleanup.custody_policy import OfferKind, refuses_offer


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
