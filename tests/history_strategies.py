"""Strategies for sweep histories: configurations, facts, readings, changes.

Draws lean towards what reaches the checks after planning. Most targets are
old and unremarkable, most readings are high, and interruptions name the first
places of a plan.
"""

import typing as typ

import history_facts as model
import pressure_strategies as drawn
from hypothesis import Phase, seed, settings
from hypothesis import strategies as st

from rust_cleanup.config import (
    DEFAULT_CONFIG,
    CleanupConfig,
    PressurePolicy,
    RetentionPolicy,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# Without the ``explain`` phase a failing history shrinks in far less time.
PHASES = tuple(phase for phase in Phase if phase is not Phase.explain)
_USUAL = 5
# Each kind of change is equally likely, whatever its number of variants, and a
# failing removal twice as likely: it is what leads on to a second attempt.
_WEIGHTED = {
    ("build", "build-uncertain"): 3,
    ("lock", "lock-unknown"): 3,
    ("lease", "lease-unknown"): 3,
    ("written", "touched", "unreadable"): 2,
    ("replaced",): 6,
    ("evidence",): 8,
    ("link", "outside"): 4,
    ("mount", "mount-unknown"): 4,
    ("fails",): 16,
}
CHANGES = st.sampled_from([
    change
    for group, weight in _WEIGHTED.items()
    for change in group
    for _ in range(weight)
])
# Changes whose effect on a target present from the start is otherwise rare.
_AT_PLANNING = st.sampled_from(("lease", "lease-unknown", "unreadable", "fails"))


def round_settings(
    parent: settings | None = None, *, examples: int, steps: int = 50
) -> settings:
    """Set up one round of a floor loop.

    Returns
    -------
    hypothesis.settings
        The parent or loaded profile's, drawing afresh every round.
    """
    # Hypothesis's CI profile derandomizes, which would make every round of a
    # loop the same draw, when rounds are run to draw different sweeps.
    return settings(
        parent,
        max_examples=examples,
        stateful_step_count=steps,
        derandomize=False,
        phases=PHASES,
    )


def round_seeded[T: cabc.Callable[..., object]](
    test: T, run_seed: str | None, number: int
) -> T:
    """Give a round of a seeded run its own draw, not the one every round shares.

    A seed on a test or a state machine class outranks ``--hypothesis-seed``.

    Parameters
    ----------
    test : T
        A ``@given`` test or a state machine class, changed in place.
    run_seed : str | None
        What pytest's ``--hypothesis-seed`` option gives.
    number : int
        The round.

    Returns
    -------
    T
        ``test``, unchanged when the run has no seed.

    Examples
    --------
    >>> round_seeded(len, None, 1) is len
    True
    """
    return test if run_seed is None else seed(f"{run_seed}-{number}")(test)


def described(config: CleanupConfig) -> str:
    """Show a configuration as the numbers a history depends on.

    Returns
    -------
    str
        Cutoffs, and each pressure mode's entry and exit percentages.
    """
    return f"normal {config.normal.stale_after}s, " + ", ".join(
        f"{name} {item.enter_percent}/{item.exit_percent}% {item.stale_after}s"
        for name, item in (
            ("pressure", config.pressure),
            ("critical", config.critical),
        )
    )


def policy(
    pressure: tuple[int, int, int], critical: tuple[int, int, int]
) -> CleanupConfig:
    """Build in memory what ``drawn.load_policy`` reads a file for.

    Returns
    -------
    CleanupConfig
        Each mode's entry percentage, exit percentage and cutoff seconds; the
        normal cutoff is the other two added together.
    """
    low, high = (
        PressurePolicy(stale_after=cutoff, enter_percent=enter, exit_percent=leave)
        for enter, leave, cutoff in (pressure, critical)
    )
    normal = RetentionPolicy(stale_after=pressure[2] + critical[2])
    return CleanupConfig(normal, low, high)


def configs() -> st.SearchStrategy[CleanupConfig]:
    """Draw the default configuration or any other valid one.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[CleanupConfig]
        Valid configurations.
    """
    built = drawn.thresholds().map(lambda pair: policy(*pair))
    return st.one_of(st.just(DEFAULT_CONFIG), built)


@st.composite
def target_facts(draw: st.DrawFn, config: CleanupConfig) -> model.Facts:
    """Draw one target: usually old and unprotected, sometimes with one fact.

    Returns
    -------
    model.Facts
        The target's facts, with its activity measured back from ``NOW``.
    """
    stale = st.integers(1, 3).map(lambda step: config.normal.stale_after + step)
    age = draw(st.one_of(stale, stale, stale, drawn.ages(config)))
    facts = model.Facts(model.NOW - age)
    if draw(st.integers(0, 2)):
        return facts
    return model.changed(facts, draw(st.one_of(CHANGES, _AT_PLANNING)), model.NOW)


def readings(config: CleanupConfig) -> st.SearchStrategy[list[float | None]]:
    """Draw one filesystem's readings for one sweep, some of them failing.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[list[float | None]]
        A planning reading and one for each of up to four rereads.
    """
    high = st.floats(float(config.pressure.enter_percent), 100.0)
    usage = drawn.usage_readings(config)
    low = st.floats(0.0, float(config.pressure.exit_percent))

    def reading(*usual: st.SearchStrategy[float]) -> st.SearchStrategy[float | None]:
        """Draw one of ``usual``, failing about one time in six.

        Returns
        -------
        hypothesis.strategies.SearchStrategy[float | None]
            A reading or a failure.
        """
        return st.integers(0, _USUAL).flatmap(
            lambda pick: st.none() if pick == _USUAL else st.one_of(*usual)
        )

    # A high first reading gives a pressure mode; low rereads end it.
    rereads = st.lists(reading(high, usage, low), min_size=4, max_size=4)
    # Between a mode's two marks, only a saved mode keeps the sweep in it.
    latching = st.floats(config.pressure.exit_percent, config.pressure.enter_percent)
    return st.tuples(reading(high, usage, latching), rereads).map(
        lambda drawn_: [drawn_[0], *drawn_[1]]
    )


def interruptions() -> st.SearchStrategy[tuple[model.Interruption, ...]]:
    """Draw two to six changes that land while plans are carried out.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[tuple[model.Interruption, ...]]
        Changes, each naming a filesystem and a place in its plan.
    """
    one = st.builds(
        model.Interruption,
        st.integers(0, 1),
        st.sampled_from((0, 0, 0, 0, 1, 1, 2, 3)),
        CHANGES,
    )
    return st.lists(one, min_size=2, max_size=6).map(tuple)


def scripts(
    config: CleanupConfig, *, dry_run: st.SearchStrategy[bool]
) -> st.SearchStrategy[model.Script]:
    """Draw what one sweep is told.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[model.Script]
        Readings for both filesystems, interruptions and the mode of running.
    """
    return st.builds(
        model.Script,
        st.tuples(readings(config), readings(config)),
        interruptions(),
        dry_run,
    )
