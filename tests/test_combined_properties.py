"""Properties of the combined-cleanup contracts over generated inputs.

Each oracle states its rule without using the code under test.
"""

import collections
import dataclasses
import typing as typ
from pathlib import Path, PurePosixPath

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup import artefact_vocabulary as vocabulary
from rust_cleanup.artefact_contracts import SECONDS_PER_DAY as DAY
from rust_cleanup.pressure import FilesystemIdentity

# Binary fractions of a second stay exact when added to and taken from NOW.
NEAR = st.integers(-2048, 2048).map(lambda n: n / 1024)
FAR = st.integers(-(10**8), 10**8).map(float)
NOW = 10**9
TIMES = st.integers(0, 10**9)
# Names that share a prefix, and the empty list for ``/``.
PATHS = st.lists(st.sampled_from(["a", "ab", "b"]), max_size=3).map(
    lambda parts: "/" + "/".join(parts)
)


# Names Cargo could give a lock, and names that only resemble one.
CARGO_LOCKS = st.text("abc-", max_size=5).map(lambda part: f".cargo{part}lock")
OTHER_NAMES = st.sampled_from([
    ".cargo-config",
    ".cargo-lock.bak",
    "Cargo.lock",
    "build-lock",
    "lock",
])


@st.composite
def _profiles(
    draw: st.DrawFn,
) -> tuple[vocabulary.LockSet, frozenset[str], frozenset[str], frozenset[str]]:
    """Generate a lock set and the files a profile might hold beside it.

    Returns
    -------
    tuple
        The set, the required names left out, the unlisted Cargo lock names
        present, and other names present.
    """
    names = draw(st.lists(CARGO_LOCKS, min_size=1, max_size=6, unique=True))
    split = draw(st.integers(1, len(names)))
    end = draw(st.integers(split, len(names)))
    required = frozenset(names[:split])
    locks = vocabulary.LockSet(required, frozenset(names[split:end]))
    absent = frozenset(draw(st.sets(st.sampled_from(sorted(required)))))
    others = frozenset(draw(st.sets(OTHER_NAMES)))
    return locks, absent, frozenset(names[end:]), others


@given(_profiles())
def test_lock_shortfall_over_generated_profiles(
    profile: tuple[vocabulary.LockSet, frozenset[str], frozenset[str], frozenset[str]],
) -> None:
    """Missing outranks unlisted; only Cargo lock names can be unlisted."""
    locks, absent, unlisted, others = profile
    present = (locks.required - absent) | unlisted | others

    expected = None
    if unlisted:
        expected = vocabulary.PreservationReason.GUARD_LOCK_UNLISTED
    if absent:
        expected = vocabulary.PreservationReason.GUARD_LOCK_MISSING

    without = vocabulary.lock_file_shortfall(present, locks)
    held = present | locks.conditional
    with_conditional = vocabulary.lock_file_shortfall(held, locks)
    assert without == expected, "lock rule differs"
    assert with_conditional == expected, "a conditional lock changed the result"


def _group(
    target: str,
    *,
    profile: str = "debug",
    digit: str = "0",
    layout: vocabulary.GroupLayout = vocabulary.GroupLayout.PER_UNIT,
) -> contracts.ArtefactGroup:
    """Build a memberless group.

    Returns
    -------
    contracts.ArtefactGroup
        A group identified by its target, profile, layout, and hash.
    """
    return contracts.ArtefactGroup(
        target=Path(target),
        profile=PurePosixPath(profile),
        hash=digit * 16,
        layout=layout,
        use=contracts.UseEvidence(((0.0, 0.0),)),
    )


@given(days=st.integers(1, 1000), delta=NEAR | FAR, newer=st.integers(0, 10**6))
@example(days=2, delta=-1 / 1024, newer=0)
def test_eligibility_boundary_and_monotonicity(
    days: int, delta: float, newer: int
) -> None:
    """Age equal to the limit is eligible, and a newer use never helps."""
    policy = contracts.ArtefactPolicy(stale_after_days=days)
    last_used = NOW - (days * DAY + delta)
    use = contracts.UseEvidence(((last_used, last_used),))
    eligible = contracts.is_artefact_eligible(use, NOW, policy)

    assert eligible is (delta >= 0), "eligibility differs at the boundary"
    if delta < 0:
        touched = dataclasses.replace(use, own_directory_mtimes=(last_used + newer,))
        later = contracts.is_artefact_eligible(touched, NOW, policy)
        assert later is False, "a newer use made the group eligible"


@given(
    fingerprints=st.lists(st.tuples(TIMES, TIMES), min_size=1, max_size=4),
    directories=st.lists(TIMES, max_size=4),
    extra=st.tuples(TIMES, TIMES),
)
@example(fingerprints=[(1, 1)], directories=[1, 1, 1, 1], extra=(9, 9))
def test_last_use_is_the_latest_of_all_the_evidence(
    fingerprints: list[tuple[int, int]],
    directories: list[int],
    extra: tuple[int, int],
) -> None:
    """One more directory time or fingerprint child counts in full."""
    pairs, mtimes = tuple(fingerprints), tuple(directories)
    last_used = contracts.UseEvidence(pairs, mtimes).last_used
    times = [t for pair in fingerprints for t in pair] + directories

    assert last_used == max(times), "not the latest of the evidence"
    with_directory = contracts.UseEvidence(pairs, (*mtimes, extra[0])).last_used
    assert with_directory == max(*times, extra[0]), "directory time ignored"
    with_child = contracts.UseEvidence((*pairs, extra), mtimes).last_used
    assert with_child == max(*times, *extra), "fingerprint child ignored"


@given(whole=st.lists(PATHS, max_size=3), retained=st.lists(PATHS, max_size=3))
@example(whole=["/a"], retained=["/ab"])
@example(whole=["/"], retained=["/a"])
def test_plan_never_holds_a_group_under_a_whole_target(
    whole: list[str], retained: list[str]
) -> None:
    """Construction fails exactly when a group's target is inside a whole one."""
    nested = any(
        PurePosixPath(group).parts[: len(PurePosixPath(target).parts)]
        == PurePosixPath(target).parts
        for group in retained
        for target in whole
    )

    def build() -> contracts.OperationPlan:
        return contracts.OperationPlan(
            FilesystemIdentity(Path("/"), 1),
            whole=tuple(contracts.WholeTargetOperation(Path(p)) for p in whole),
            groups=tuple(_group(p) for p in retained),
        )

    if nested:
        with pytest.raises(ValueError, match="whole-target"):
            build()
    else:
        assert len(build().groups) == len(retained), "disjoint groups were lost"


def _record(
    group: contracts.ArtefactGroup, state: vocabulary.GroupState, members: int = 0
) -> contracts.GroupDisposition:
    """Build a valid disposition for ``group``.

    Returns
    -------
    contracts.GroupDisposition
        A disposition whose reason suits its state.
    """
    return contracts.GroupDisposition(
        group,
        state,
        reason=vocabulary.PreservationReason.GUARD_BUSY
        if state is vocabulary.GroupState.PRESERVED
        else None,
        completed_members=tuple(PurePosixPath(str(n)) for n in range(members)),
    )


@st.composite
def _dispositions(draw: st.DrawFn) -> contracts.GroupDisposition:
    """Generate one valid disposition of any state.

    Returns
    -------
    contracts.GroupDisposition
        A disposition of a group drawn from a few identities.
    """
    state = draw(st.sampled_from(vocabulary.GroupState))
    attempted = state in {vocabulary.GroupState.COMPLETED, vocabulary.GroupState.FAILED}
    group = _group(
        draw(PATHS),
        profile=draw(st.sampled_from(["debug", "release"])),
        digit=draw(st.sampled_from("01")),
        layout=draw(st.sampled_from(vocabulary.GroupLayout)),
    )
    return _record(group, state, draw(st.integers(0, 3)) if attempted else 0)


def _identity(record: contracts.GroupDisposition) -> tuple[object, ...]:
    """Name the group a record is about.

    Returns
    -------
    tuple[object, ...]
        Target, profile, layout, and hash.
    """
    group = record.group
    return group.target, group.profile, group.layout, group.hash


@given(st.lists(_dispositions(), max_size=8, unique_by=_identity))
def test_counts_are_derived_from_dispositions(
    records: list[contracts.GroupDisposition],
) -> None:
    """Each group counts once, and only completed groups count as completed."""
    counts = contracts.GroupCounts.from_dispositions(records)
    states = collections.Counter(record.state.value for record in records)
    touched = {
        record.group.target
        for record in records
        if record.state.value in {"planned", "completed"} or record.completed_members
    }

    actual = (counts.planned, counts.completed, counts.failed, counts.preserved)
    expected = tuple(states[s] for s in ("planned", "completed", "failed", "preserved"))
    members = sum(len(record.completed_members) for record in records)

    assert actual == expected, "group counts differ"
    assert counts.completed_member_paths == members, "member paths differ"
    assert counts.affected_retained_targets == len(touched), "targets differ"


@pytest.mark.parametrize("second", ["planned", "completed"], ids=["same", "different"])
def test_counts_refuse_two_records_for_one_group(second: str) -> None:
    """A group counted twice is an error, whatever the states."""
    group = _group("/t")
    records = [
        _record(group, vocabulary.GroupState.PLANNED),
        _record(_group("/t"), vocabulary.GroupState(second)),
    ]

    with pytest.raises(ValueError, match="more than one disposition"):
        contracts.GroupCounts.from_dispositions(records)


@pytest.mark.parametrize(
    "other",
    [
        {"target": Path("/u")},
        {"profile": PurePosixPath("release")},
        {"hash": "1" * 16},
        {"layout": vocabulary.GroupLayout.LEGACY},
    ],
    ids=["target", "profile", "hash", "layout"],
)
def test_counts_keep_groups_that_differ_in_one_part(
    other: dict[str, typ.Any],
) -> None:
    """Each part of the identity separates two groups."""
    groups = (_group("/t"), dataclasses.replace(_group("/t"), **other))
    records = [_record(group, vocabulary.GroupState.PLANNED) for group in groups]

    assert contracts.GroupCounts.from_dispositions(records).planned == 2, "merged"
