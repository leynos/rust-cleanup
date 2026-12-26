"""Properties of one filesystem's plan: eligibility, order and input order.

Both drive the real planner over in-memory ports, with ages drawn on and
beside every cutoff so that exact boundaries and ties are common.
"""

import dataclasses
import itertools
import typing as typ

import planner_doubles as memory
import pressure_strategies as drawn
from hypothesis import event, example, given, settings
from hypothesis import strategies as st

from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.pressure import Mode

if typ.TYPE_CHECKING:
    from rust_cleanup.config import CleanupConfig
    from rust_cleanup.plans import FilesystemPlan
    from rust_cleanup.reclaim import TargetCandidate

# Text order differs from path-component order here: ``a-b`` sorts before
# ``a/c`` as text and after it by components.
_NAMES = ("a", "a-b", "a/c", "ab", "b", "B", "c")


@dataclasses.dataclass(frozen=True, slots=True)
class _Case:
    """One filesystem's saved mode, reading and discovered targets."""

    config: CleanupConfig
    previous: Mode | None
    usage: float
    targets: list[TargetCandidate]


@st.composite
def _cases(draw: st.DrawFn) -> _Case:
    """Draw targets whose activity clusters around the cutoffs.

    Returns
    -------
    _Case
        Uniquely named targets, some tied, some of unknown activity and some
        empty, which the activity port reports as infinitely old.
    """
    config = draw(st.one_of(st.just(DEFAULT_CONFIG), drawn.configs()))
    activity = st.one_of(
        drawn.ages(config).map(lambda age: memory.NOW - age),
        st.sampled_from((None, float("-inf"), memory.NOW)),
    )
    targets = draw(
        st.dictionaries(st.sampled_from(_NAMES), activity, max_size=len(_NAMES))
    )
    return _Case(
        config,
        draw(st.one_of(st.none(), st.sampled_from(Mode))),
        draw(drawn.usage_readings(config)),
        list(
            itertools.starmap(
                memory.candidate, draw(st.permutations(list(targets.items())))
            )
        ),
    )


# Three targets tied, listed against path order, one aged exactly the normal
# cutoff and one of unknown activity.
_AT_CUTOFF = memory.NOW - drawn.stale_after(Mode.NORMAL, DEFAULT_CONFIG)
_WITNESS = _Case(
    DEFAULT_CONFIG,
    None,
    10.0,
    [
        memory.candidate("b", _AT_CUTOFF - 1),
        memory.candidate("a/c", _AT_CUTOFF - 1),
        memory.candidate("a-b", _AT_CUTOFF - 1),
        memory.candidate("c", _AT_CUTOFF),
        memory.candidate("ab", None),
    ],
)


@st.composite
def _reorderings(draw: st.DrawFn) -> tuple[_Case, list[TargetCandidate]]:
    """Draw a case and its targets in a second order.

    Returns
    -------
    tuple[_Case, list[TargetCandidate]]
        The case, and a permutation of its targets.
    """
    case = draw(_cases())
    return case, draw(st.permutations(case.targets))


def _plan(case: _Case, targets: list[TargetCandidate]) -> FilesystemPlan:
    """Plan the case's filesystem with the targets in the given order.

    Returns
    -------
    FilesystemPlan
        The production planner's plan.
    """
    store = memory.memory_store()
    if case.previous is not None:
        store.set_mode(memory.FILESYSTEM, case.previous)
    ports = memory.MemorySweep(case.config, store, lambda _path: case.usage)
    # A copy, so that a planner altering its input cannot alter the case too.
    return ports.planner().plan(memory.FILESYSTEM, list(targets))


@example(case=_WITNESS)
@given(case=_cases())
@settings(max_examples=300, deadline=None)
def test_a_plan_holds_exactly_the_stale_targets_in_a_total_order(
    case: _Case,
) -> None:
    """Only a known age strictly over the cutoff is planned, ties going by path."""
    plan = _plan(case, case.targets)
    cutoff = drawn.stale_after(plan.diagnostics.selected_mode, case.config)

    planned = [
        (item.last_activity, str(item.path))
        for item in plan.candidates
        if item.last_activity is not None
    ]
    stale = {
        str(item.path)
        for item in case.targets
        if item.last_activity is not None and memory.NOW - item.last_activity > cutoff
    }
    unknown = sum(item.last_activity is None for item in case.targets)
    snapshots = {item.path: item for item in case.targets}

    assert all(item == snapshots[item.path] for item in plan.candidates), (
        "a planned candidate differs from the target as discovered"
    )
    assert len(planned) == len(plan.candidates), "unknown activity was planned"
    assert {path for _, path in planned} == stale, f"wrong eligibility at {cutoff}s"
    assert all(first < second for first, second in itertools.pairwise(planned)), (
        f"the plan is not strictly oldest first, then by path: {planned}"
    )
    assert plan.diagnostics.unknown_activity == unknown, "unknown activity miscounted"
    assert plan.diagnostics.protected == len(case.targets) - len(stale), (
        "a target was neither planned nor counted as kept"
    )
    if len({activity for activity, _ in planned}) < len(planned):
        event("a tie in the plan")
    if unknown:
        event("an unknown activity")
    if any(item.last_activity == memory.NOW - cutoff for item in case.targets):
        event("an age equal to the cutoff")


@example(reordering=(_WITNESS, _WITNESS.targets[::-1]))
@given(reordering=_reorderings())
@settings(max_examples=200, deadline=None)
def test_the_order_targets_arrive_in_does_not_change_the_plan(
    reordering: tuple[_Case, list[TargetCandidate]],
) -> None:
    """Any permutation of the same targets gives the same plan and counts."""
    case, shuffled = reordering

    first = _plan(case, case.targets)
    second = _plan(case, shuffled)

    assert first.candidates == second.candidates, "input order changed the plan"
    assert (
        first.diagnostics.protection_reasons == second.diagnostics.protection_reasons
    ), "input order changed why targets were kept"
    tied = len({item.last_activity for item in first.candidates}) < len(
        first.candidates
    )
    if tied and shuffled != case.targets:
        event("tied targets reordered")
