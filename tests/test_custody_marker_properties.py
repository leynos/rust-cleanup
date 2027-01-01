"""Marker refusal excludes every descriptor named by a custody envelope.

Generate inherited descriptor lists for both protocols. The launcher
needs every possible alias before it can safely write a refusal marker.
"""

import contextlib

from hypothesis import example, given
from hypothesis import strategies as st

from rust_cleanup import custody_protocol
from rust_cleanup.custody_protocol import CONTROL, OFFER
from rust_cleanup.lease_handoff import LEASE_FDS_VARIABLE

_LEGACY_FIELD = st.one_of(
    st.integers(min_value=-100, max_value=100).map(str),
    st.integers(min_value=-100, max_value=100).map(lambda value: f" {value:+d} "),
    st.sampled_from(("", " ", "\t", "+", "-", "1.5", "word", "1_2", "\u0661")),
    st.text(max_size=12),
)
_LEGACY_VALUE = st.lists(_LEGACY_FIELD, max_size=6).map(",".join)
_NEUTRAL_FRAGMENT = st.one_of(
    st.integers(min_value=-100, max_value=100).map(str),
    st.sampled_from(("", " ", "v1", "fd=", "not-a-fd", "1.5", "\u0661")),
    st.text(max_size=12),
)
_NEUTRAL_VALUE = st.lists(_NEUTRAL_FRAGMENT, max_size=6).map(",".join)


def _legacy_descriptors(value: str) -> tuple[int, ...]:
    """Model comma fields using Python's whole-token integer conversion.

    Returns
    -------
    tuple[int, ...]
        Integer fields, preserving order and duplicates while skipping invalid
        tokens.
    """
    descriptors: list[int] = []
    for token in value.split(","):
        with contextlib.suppress(ValueError):
            descriptors.append(int(token))
    return tuple(descriptors)


def _ascii_digit_runs(values: tuple[str, ...]) -> tuple[int, ...]:
    """Model neutral fields as ordered ASCII digit runs without a regex.

    Returns
    -------
    tuple[int, ...]
        Every run of ASCII digits, preserving field order and duplicates.
    """
    numbers: list[int] = []
    for value in values:
        run: list[str] = []
        for character in value:
            if "0" <= character <= "9":
                run.append(character)
            elif run:
                numbers.append(int("".join(run)))
                run.clear()
        if run:
            numbers.append(int("".join(run)))
    return tuple(numbers)


@given(legacy=_LEGACY_VALUE, offer=_NEUTRAL_VALUE, control=_NEUTRAL_VALUE)
@example(legacy="", offer="", control="")
@example(legacy=" +7 , -8 ,not-an-int,,1_2", offer="v1=9, -10", control="fd=9; 11tail")
@example(legacy=" ", offer="--", control="\u06612")
def test_marker_conflicts_preserves_legacy_and_neutral_candidates(
    legacy: str, offer: str, control: str
) -> None:
    """All legacy integers and neutral digit runs remain excluded in order."""
    environment = {
        LEASE_FDS_VARIABLE: legacy,
        OFFER: offer,
        CONTROL: control,
    }
    expected = _legacy_descriptors(legacy) + _ascii_digit_runs((offer, control))

    assert custody_protocol.marker_conflicts(environment) == expected, (
        "legacy whole integers and neutral ASCII runs must all remain excluded"
    )
