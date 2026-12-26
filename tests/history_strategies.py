"""Strategies for sweep histories: configurations, facts, readings, changes.

Draws lean towards what reaches the checks after planning. Most targets are
old and unremarkable, most readings are high, and interruptions name the first
places of a plan.
"""

import typing as typ

import history_facts as model
import pressure_strategies as drawn
from hypothesis import Phase
from hypothesis import strategies as st

from rust_cleanup.config import DEFAULT_CONFIG

if typ.TYPE_CHECKING:
    from rust_cleanup.config import CleanupConfig

# Without the ``explain`` phase a failing history shrinks in far less time.
PHASES = tuple(phase for phase in Phase if phase is not Phase.explain)
_USUAL = 8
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


def configs() -> st.SearchStrategy[CleanupConfig]:
    """Draw the default configuration or any other the loader accepts.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[CleanupConfig]
        Valid configurations.
    """
    return st.one_of(st.just(DEFAULT_CONFIG), drawn.configs())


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
        """Draw one of ``usual``, failing about one time in nine.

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
    return st.tuples(reading(high, high, usage), rereads).map(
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
