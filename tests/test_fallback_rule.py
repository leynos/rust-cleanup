"""Contracts for the pure fallback decision over surveyed facts.

The rule is a total function from an observation to a fixed token, so these
contracts fix its exact acceptance boundary and its refusal precedence without
touching a filesystem. The survey that produces the facts, and the discovery
integration that calls the rule, are pinned separately.

The generated property is the important one: it asserts acceptance happens
exactly on the documented predicate over every combination of Git answer, veto
flags, family count, and record presence, which is the whole input space of the
decision.
"""

import itertools
import typing as typ

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup.cargo_artefacts import (
    FAMILY_FINGERPRINT,
    FAMILY_INCREMENTAL,
    FAMILY_RUSTC_OUTPUT,
    MINIMUM_FAMILIES,
)
from rust_cleanup.fallback import (
    GIT_ABSENT,
    GIT_IGNORED,
    GIT_OWNED,
    OMIT_FALLBACK_CROSS_DEVICE,
    OMIT_FALLBACK_FAMILIES,
    OMIT_FALLBACK_GIT,
    OMIT_FALLBACK_REPOSITORY,
    OMIT_FALLBACK_SOURCE,
    OMIT_FALLBACK_SYMLINK,
    OMIT_FALLBACK_TRACKED,
    OMIT_FALLBACK_UNIT,
    OMIT_FALLBACK_UNREADABLE,
    TOKENS,
    FallbackObservation,
    decline,
    git_reason,
    is_fallback_token,
    veto_reason,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

ALL_FAMILIES = (FAMILY_FINGERPRINT, FAMILY_INCREMENTAL, FAMILY_RUSTC_OUTPUT)

# One representative flag per veto, in the rule's documented precedence order.
VETO_FLAGS = (
    ("has_source_marker", OMIT_FALLBACK_SOURCE),
    ("has_repository", OMIT_FALLBACK_REPOSITORY),
    ("has_symlink", OMIT_FALLBACK_SYMLINK),
    ("has_cross_device", OMIT_FALLBACK_CROSS_DEVICE),
    ("unreadable", OMIT_FALLBACK_UNREADABLE),
)


def _accepted(
    *,
    git: str,
    families: frozenset[str],
    record_matched: bool,
    flags: cabc.Mapping[str, bool],
) -> bool:
    """Return the documented acceptance predicate for one observation.

    Returns
    -------
    bool
        Whether the rule must accept these facts.
    """
    if git != GIT_IGNORED or any(flags.values()):
        return False
    return len(families) + int(record_matched) >= MINIMUM_FAMILIES


def _observation(
    *,
    git: str,
    families: frozenset[str] = frozenset(),
    record_matched: bool = False,
    **flags: bool,
) -> FallbackObservation:
    """Build an observation from Git's answer, evidence, and veto flags.

    Returns
    -------
    FallbackObservation
        The observation the rule under test reads.
    """
    return FallbackObservation(
        git=git, families=families, record_matched=record_matched, **flags
    )


class EvidenceCase(typ.NamedTuple):
    """One acceptance case for the minimum-evidence table.

    Attributes
    ----------
    families : frozenset[str]
        Validated families the survey found.
    record_matched : bool
        Whether a provenance record matched the live directory.
    is_accepted : bool
        Whether the rule must accept the candidate.
    """

    families: frozenset[str]
    record_matched: bool
    is_accepted: bool


def _case(
    families: frozenset[str], *, record_matched: bool, is_accepted: bool
) -> EvidenceCase:
    """Build one minimum-evidence case with named booleans.

    Returns
    -------
    EvidenceCase
        The case to check.
    """
    return EvidenceCase(families, record_matched, is_accepted)


MINIMUM_EVIDENCE_CASES = {
    "no-evidence": _case(frozenset(), record_matched=False, is_accepted=False),
    "record-alone": _case(frozenset(), record_matched=True, is_accepted=False),
    "one-family": _case(frozenset({"a"}), record_matched=False, is_accepted=False),
    "one-family-and-record": _case(
        frozenset({"a"}), record_matched=True, is_accepted=True
    ),
    "two-families": _case(
        frozenset({"a", "b"}), record_matched=False, is_accepted=True
    ),
    "three-families": _case(
        frozenset({"a", "b", "c"}), record_matched=False, is_accepted=True
    ),
    "two-families-and-record": _case(
        frozenset({"a", "b"}), record_matched=True, is_accepted=True
    ),
}


@pytest.mark.parametrize(
    "case", MINIMUM_EVIDENCE_CASES.values(), ids=MINIMUM_EVIDENCE_CASES.keys()
)
def test_the_minimum_evidence_combination_is_two_units(case: EvidenceCase) -> None:
    """Acceptance needs two independent units, one of which may be a record.

    A lone provenance record is not enough, because the record supplements live
    evidence; it does not replace it.

    Parameters
    ----------
    case : EvidenceCase
        The families, record presence, and expected acceptance to check.
    """
    observation = _observation(
        git=GIT_IGNORED,
        families=case.families,
        record_matched=case.record_matched,
    )

    reason = decline(observation)

    assert (reason is None) is case.is_accepted, (
        f"acceptance disagreed with the documented minimum: {reason!r}"
    )
    if not case.is_accepted:
        assert reason == OMIT_FALLBACK_FAMILIES, (
            f"the evidence shortfall recorded another reason: {reason!r}"
        )


def test_every_pair_of_real_families_is_accepted() -> None:
    """Every pair of the three real families meets the minimum."""
    for first, second in itertools.combinations(ALL_FAMILIES, 2):
        observation = _observation(git=GIT_IGNORED, families=frozenset({first, second}))
        assert decline(observation) is None, f"the pair {first, second} was declined"


def test_one_real_family_alone_is_declined() -> None:
    """A single family, however strong, is below the minimum."""
    for family in ALL_FAMILIES:
        observation = _observation(git=GIT_IGNORED, families=frozenset({family}))
        assert decline(observation) == OMIT_FALLBACK_FAMILIES, (
            f"the single family {family!r} was accepted"
        )


@pytest.mark.parametrize(
    ("git", "expected"),
    [
        pytest.param(GIT_IGNORED, None, id="ignored"),
        pytest.param(GIT_OWNED, OMIT_FALLBACK_TRACKED, id="tracked"),
        pytest.param(GIT_ABSENT, OMIT_FALLBACK_GIT, id="absent"),
        pytest.param("unknown", OMIT_FALLBACK_GIT, id="unrecognized"),
    ],
)
def test_git_answers_map_to_their_reasons(git: str, expected: str | None) -> None:
    """Each Git answer has exactly one meaning for the rule.

    Parameters
    ----------
    git : str
        Git's answer about the candidate.
    expected : str | None
        The reason the rule must record, or ``None`` when Git vouches.
    """
    reason = git_reason(_observation(git=git))

    assert reason == expected, f"{git!r} recorded the wrong reason: {reason!r}"


@pytest.mark.parametrize(("flag", "expected"), VETO_FLAGS)
def test_each_veto_declines_with_its_own_reason(flag: str, expected: str) -> None:
    """Every structural veto has a distinct, fixed token.

    Parameters
    ----------
    flag : str
        Observation field that is set.
    expected : str
        Token the rule must record for that veto.
    """
    observation = _observation(
        git=GIT_IGNORED,
        families=frozenset({FAMILY_FINGERPRINT, FAMILY_INCREMENTAL}),
        **{flag: True},
    )

    assert decline(observation) == expected, f"{flag} recorded the wrong reason"


def test_veto_precedence_is_fixed() -> None:
    """When several vetoes apply, the first in precedence is reported."""
    observation = _observation(
        git=GIT_IGNORED,
        has_symlink=True,
        unreadable=True,
    )

    assert veto_reason(observation) == OMIT_FALLBACK_SYMLINK, (
        "the symlink veto did not outrank the unreadable one"
    )


def test_a_structural_veto_is_reported_before_the_git_answer() -> None:
    """The tree-shape explanation is the more actionable one to report."""
    observation = _observation(
        git=GIT_ABSENT,
        has_source_marker=True,
        families=frozenset({FAMILY_FINGERPRINT, FAMILY_INCREMENTAL}),
    )

    assert decline(observation) == OMIT_FALLBACK_SOURCE, (
        "the Git answer outranked the structural veto"
    )


def test_insufficient_evidence_is_reported_before_the_git_answer() -> None:
    """A lookalike reports the evidence shortfall, as its base decline would."""
    observation = _observation(git=GIT_OWNED, families=frozenset({FAMILY_FINGERPRINT}))

    assert decline(observation) == OMIT_FALLBACK_FAMILIES, (
        "the Git answer outranked the evidence shortfall"
    )


def test_the_tokens_are_a_closed_vocabulary() -> None:
    """Every token the rule can return is in the module's exported set."""
    expected = {
        OMIT_FALLBACK_CROSS_DEVICE,
        OMIT_FALLBACK_FAMILIES,
        OMIT_FALLBACK_GIT,
        OMIT_FALLBACK_REPOSITORY,
        OMIT_FALLBACK_SOURCE,
        OMIT_FALLBACK_SYMLINK,
        OMIT_FALLBACK_TRACKED,
        OMIT_FALLBACK_UNIT,
        OMIT_FALLBACK_UNREADABLE,
    }
    assert expected == TOKENS, "the exported token set drifted from the reasons"


@pytest.mark.parametrize("token", sorted(TOKENS))
def test_is_fallback_token_recognizes_every_token(token: str) -> None:
    """A caller can tell a fallback token from a base-classifier one.

    Parameters
    ----------
    token : str
        Fallback token under test.
    """
    assert is_fallback_token(token), f"{token!r} was not recognized"
    assert not is_fallback_token("lookalike"), (
        "a base-classifier token was mistaken for a fallback token"
    )


@pytest.mark.parametrize("token", sorted(TOKENS))
def test_every_token_is_a_bounded_lowercase_token(token: str) -> None:
    """Tokens are safe to count, log, and store in a receipt.

    Parameters
    ----------
    token : str
        Fallback token under test.
    """
    assert token.isascii(), f"{token!r} is not lowercase ASCII"
    assert token.islower(), f"{token!r} is not lowercase ASCII"
    assert " " not in token, f"{token!r} is not bounded"
    assert len(token) <= 32, f"{token!r} is not bounded"


_VETO_FLAG_NAMES = tuple(name for name, _token in VETO_FLAGS)


@settings(max_examples=200)
@given(
    git=st.sampled_from([GIT_ABSENT, GIT_IGNORED, GIT_OWNED, "unrecognized"]),
    family_count=st.integers(min_value=0, max_value=len(ALL_FAMILIES)),
    record_matched=st.booleans(),
    vetoes=st.frozensets(st.sampled_from(_VETO_FLAG_NAMES)),
)
def test_acceptance_matches_the_documented_predicate(
    *,
    git: str,
    family_count: int,
    record_matched: bool,
    vetoes: frozenset[str],
) -> None:
    """Acceptance holds exactly on the documented predicate, for every input.

    This samples the rule's whole input space, so it is a complete statement of
    the decision rather than a representative table.

    Parameters
    ----------
    git : str
        Git's answer about the candidate.
    family_count : int
        How many validated families the survey found.
    record_matched : bool
        Whether a provenance record matched.
    vetoes : frozenset[str]
        Which structural veto flags are set.
    """
    families = frozenset(ALL_FAMILIES[:family_count])
    flags = {name: name in vetoes for name in _VETO_FLAG_NAMES}
    observation = _observation(
        git=git, families=families, record_matched=record_matched, **flags
    )

    reason = decline(observation)

    expected = _accepted(
        git=git,
        families=families,
        record_matched=record_matched,
        flags=flags,
    )
    assert (reason is None) is expected, (
        f"acceptance disagreed for {observation!r}: {reason!r}"
    )
    if reason is not None:
        assert reason in TOKENS, f"the rule returned an outside token: {reason!r}"
