"""Property: one sweep stays safe and complete while its facts change.

The production planner and reclaimer run over two filesystems. Between planning
and each removal, builds, locks, leases, writes, replaced paths and mounts
arise, and readings and removals fail. No removal happens unless the world
allows it at that instant (``history_world``), the outcome matches the design
(``history_rules``), and every target ends in exactly one place.

These are modelled interleavings: a change lands after planning or after a
removal attempt, never between two checks of one target, and no operating
system race is exercised.

**The coverage floor.** The property fails if any class in
``history_rules.FLOOR`` was never reached, counted from what each sweep
recorded.

Examples within one Hypothesis run are correlated, so one run cannot promise
every class. The property therefore runs up to eight rounds of 200 sweeps and
stops at the first that completes the floor. Over 203 rounds, with a joint 95%
upper limit on each class's miss rate and rounds taken as independent, the
chance that a whole run misses any class is under 2e-7. A lower round limit or
example count, or a changed strategy or floor, needs that measurement again.
"""

import dataclasses
import typing as typ

import history_facts as facts_of
import history_rules as rules
import history_strategies as histories
import history_world as world
import pressure_strategies as drawn
import pytest
from hypothesis import event, given, note, settings
from hypothesis import strategies as st

from rust_cleanup.config import DEFAULT_CONFIG

# Each round is an independent Hypothesis run of 200 sweeps; see the floor above.
_ROUNDS = 8


@dataclasses.dataclass(frozen=True, slots=True)
class _Sweep:
    """One generated sweep: a world and what the sweep is told."""

    config: typ.Any
    targets: dict[typ.Any, facts_of.Facts]
    saved_from: tuple[list[float], list[float]]
    script: facts_of.Script

    def __repr__(self) -> str:
        """Show the history one line to a fact, for a maintainer reading it.

        Returns
        -------
        str
            The configuration, saved modes, targets and script.
        """
        lines = [
            histories.described(self.config),
            f"earlier readings {self.saved_from}",
            *(f"{path} {facts}" for path, facts in self.targets.items()),
            f"readings {self.script.readings}, dry_run={self.script.dry_run}",
            *(str(item) for item in self.script.interruptions),
        ]
        return "_Sweep(\n    " + "\n    ".join(lines) + "\n)"


@st.composite
def _sweeps(draw: st.DrawFn) -> _Sweep:
    """Draw two to four targets on each filesystem and one script.

    Returns
    -------
    _Sweep
        Both filesystems have targets, so there are usually two plans.
    """
    config = draw(histories.configs())
    facts = histories.target_facts(config)
    targets = {
        facts_of.target(number, place): draw(facts)
        for number, least in enumerate((2, 2))
        for place in range(draw(st.integers(least, 4)))
    }
    # A saved mode is the one a single earlier reading at its entry would leave.
    earlier = st.sampled_from((
        [],
        [0.0],
        [float(config.pressure.enter_percent)],
        [float(config.critical.enter_percent)],
    ))
    return _Sweep(
        config,
        targets,
        (draw(earlier), draw(earlier)),
        draw(
            histories.scripts(config, dry_run=st.sampled_from((False,) * 7 + (True,)))
        ),
    )


def _run(sweep: _Sweep) -> set[str]:
    """Run one sweep under both judges.

    Returns
    -------
    set[str]
        The classes the sweep's record shows.
    """
    model = world.World(sweep.config, sweep.targets, sweep.saved_from)
    record = model.sweep(sweep.script)
    differences = record.violations + rules.judge(sweep.config, record)
    assert not differences, "\n".join(differences)
    return rules.classes(record)


def test_built_policy_is_what_the_loader_accepts() -> None:
    """Configurations built in memory equal the loader's for the same numbers."""
    for numbers in (((2, 0, 1), (3, 2, 1)), ((99, 0, 60), (100, 99, 86400))):
        built, loaded = histories.policy(*numbers), drawn.load_policy(*numbers)
        assert built == loaded, f"the loader disagrees on {numbers}"


def _two_rounds(run_seed: str | None) -> list[list[int]]:
    """Run two rounds of a small property from CI's profile.

    Returns
    -------
    list[list[int]]
        What each round drew.
    """
    draws: list[int] = []

    def record(value: int) -> None:
        """Keep one draw."""
        draws.append(value)

    kept = histories.round_settings(settings.get_profile("ci"), examples=20)
    check = kept(given(st.integers())(record))
    rounds = []
    for number in (0, 1):
        draws.clear()
        histories.round_seeded(check, run_seed, number)()
        rounds.append(list(draws))
    return rounds


def test_each_round_draws_afresh_under_the_ci_profile(
    pytestconfig: pytest.Config,
) -> None:
    """A second round draws other examples, with a run seed or without one."""
    first, second = _two_rounds(pytestconfig.getoption("--hypothesis-seed"))
    assert first != second, "both rounds drew the same examples"


def test_a_run_seed_reproduces_every_round() -> None:
    """Rounds of a seeded run differ, and the same seed draws them again."""
    first, second = rounds = _two_rounds("7")
    assert first != second, "both rounds drew the same examples"
    assert _two_rounds("7") == rounds, "the seed did not reproduce the run"


# A failure must have time to shrink to a readable history.
@pytest.mark.timeout(300)
def test_one_sweep_is_safe_and_complete_while_its_facts_change(
    pytestconfig: pytest.Config,
) -> None:
    """Every generated sweep satisfies both judges, and every class occurs."""
    seen: set[str] = set()
    run_seed = pytestconfig.getoption("--hypothesis-seed")

    @given(sweep=_sweeps())
    @histories.round_settings(examples=200)
    def each_sweep_satisfies_both_judges(sweep: _Sweep) -> None:
        """Judge one sweep and remember what it reached."""
        note(repr(sweep))  # Printed only for a failing sweep, one line to a fact.
        found = _run(sweep)
        seen.update(found)
        for label in sorted(found):
            event(label)

    # A broken rule raises out of its round at once; only a missing class leads
    # to another.
    rounds = 0
    while rounds < _ROUNDS and not seen >= rules.FLOOR:
        histories.round_seeded(each_sweep_satisfies_both_judges, run_seed, rounds)()
        rounds += 1

    missing = sorted(rules.FLOOR - seen)
    assert not missing, f"never reached after {rounds} rounds: {missing}"


def _named(
    *changes: tuple[int, str],
    readings: tuple[float, float | None] = (96.0, 96.0),
    older_fails: bool = False,
) -> _Sweep:
    """Build a sweep of two old targets on the first filesystem.

    Returns
    -------
    _Sweep
        Critical by default. The first target is the older, past every cutoff
        as the second is, so it is offered first.
    """
    old = facts_of.NOW - 1_000_000
    return _Sweep(
        DEFAULT_CONFIG,
        {
            facts_of.target(0, 0): facts_of.Facts(old, fails=older_fails),
            facts_of.target(0, 1): facts_of.Facts(old + 1000),
        },
        ([], []),
        facts_of.Script(
            (list(readings), [0.0]),
            tuple(facts_of.Interruption(0, place, change) for place, change in changes),
        ),
    )


@pytest.mark.parametrize(
    ("sweep", "expected"),
    [
        (_named((1, "build")), "arose after planning: build"),
        (_named((0, "fails")), "a failed removal followed by another attempt"),
        (_named(readings=(96.0, None)), "a failed reread"),
        (_named(readings=(96.0, 10.0)), "a stop at recovery with candidates left"),
        (
            _named(readings=(10.0, 10.0), older_fails=True),
            "a failed removal followed by another attempt",
        ),
        (_named(readings=(10.0, None)), "a removal"),
    ],
    ids=[
        "late-build",
        "failed-removal",
        "failed-reread",
        "recovery",
        "normal-older-fails",
        "normal-no-reread",
    ],
)
def test_named_history(sweep: _Sweep, expected: str) -> None:
    """Fixed histories reach what their names say and satisfy both judges."""
    assert expected in _run(sweep), f"not reached: {expected}"
