"""Properties of the pressure policy over generated configurations.

The first property pins which mode a history of readings selects, against the
rule of design section 5 stated over the whole history. The second drives the
real planner and reclaimer through several sweeps of one filesystem, and pins
when each stops deleting and which mode the next one starts from.
"""

import dataclasses
import itertools
import typing as typ

from deletion_support import RecordingDeleter
from hypothesis import event, example, given, settings
from hypothesis import strategies as st
from planner_doubles import FILESYSTEM, NOW, MemorySweep, candidate, memory_store
from pressure_strategies import (
    ages,
    configs,
    latched_mode,
    load_policy,
    stale_after,
    usage_readings,
    watermarks,
)

from rust_cleanup import pressure
from rust_cleanup.config import DEFAULT_CONFIG, CleanupConfig
from rust_cleanup.pressure import Mode
from rust_cleanup.reclaim import candidate_order

if typ.TYPE_CHECKING:
    from rust_cleanup.state import StateStore

# The rule is checked after every reading against the whole history, which is
# quadratic in the length. A mode depends on which watermarks the history has
# crossed, not on its length, so longer histories are left out rather than
# letting a loaded machine stall on them.
_LONGEST_HISTORY = 20
# The critical exit sits below the pressure exit, which the loader allows.
_CRITICAL_EXIT_LOWEST = load_policy((80, 75, 600), (95, 70, 120))


@st.composite
def _histories(draw: st.DrawFn) -> tuple[CleanupConfig, list[float]]:
    """Draw a configuration and readings taken under it.

    Returns
    -------
    tuple[CleanupConfig, list[float]]
        Readings drawn mostly from the neighbourhood of that configuration's
        watermarks.
    """
    config = draw(st.one_of(st.just(DEFAULT_CONFIG), configs()))
    readings = st.lists(usage_readings(config), min_size=1, max_size=_LONGEST_HISTORY)
    return config, draw(readings)


@example(history=(DEFAULT_CONFIG, [95.0, 90.0, 89.0, 75.0, 74.0]))
@example(history=(DEFAULT_CONFIG, [80.0, 75.0, 74.0]))
@example(history=(_CRITICAL_EXIT_LOWEST, [95.0, 72.0, 70.0, 69.0]))
@given(history=_histories())
@settings(max_examples=300, deadline=None)
def test_each_reading_selects_the_latched_mode(
    history: tuple[CleanupConfig, list[float]],
) -> None:
    """The mode, cutoff and watermark follow from the readings seen so far.

    A critical filesystem is therefore held at any reading at or above its
    exit percentage, and released strictly below it.
    """
    config, readings = history
    mode: Mode | None = None
    for count, usage in enumerate(readings, start=1):
        mode = (
            pressure.initial_mode(usage, config)
            if mode is None
            else pressure.transition_mode(mode, usage, config)
        )
        expected = latched_mode(readings[:count], config)

        assert pressure.initial_mode(usage, config) is pressure.transition_mode(
            Mode.NORMAL, usage, config
        ), "no saved mode and a saved normal mode disagree"
        assert mode is expected, f"after {readings[:count]} under {config}"
        assert pressure.mode_cutoff(mode, config) == stale_after(expected, config), (
            "the mode did not select its own configured cutoff"
        )
        watermark = {
            Mode.NORMAL: None,
            Mode.PRESSURE: config.pressure.exit_percent,
            Mode.CRITICAL: config.critical.exit_percent,
        }[expected]
        assert pressure.exit_watermark(mode, config) == watermark, (
            "the mode did not select its own configured watermark"
        )
        if usage in watermarks(config):
            event("a reading exactly on a watermark")
        if mode is Mode.CRITICAL and usage < config.critical.enter_percent:
            event("critical held below the critical entry")
        if mode is Mode.CRITICAL and usage < config.pressure.exit_percent:
            event("critical held below the pressure exit")


@dataclasses.dataclass(frozen=True, slots=True)
class _Sweep:
    """One scripted sweep: a first reading, then one after each deletion."""

    first: float
    rereads: list[float]
    ages: list[int]


@st.composite
def _sweeps(draw: st.DrawFn) -> tuple[CleanupConfig, list[_Sweep]]:
    """Draw several sweeps of one filesystem under one configuration.

    Returns
    -------
    tuple[CleanupConfig, list[_Sweep]]
        Sweeps whose targets have ages around every cutoff.
    """
    config = draw(st.one_of(st.just(DEFAULT_CONFIG), configs()))
    reading = usage_readings(config)

    def sweep(targets: list[int]) -> st.SearchStrategy[_Sweep]:
        """Script readings for the given targets.

        Returns
        -------
        hypothesis.strategies.SearchStrategy[_Sweep]
            A sweep with a reread for every target.
        """
        rereads = st.lists(reading, min_size=len(targets), max_size=len(targets))
        return st.builds(_Sweep, reading, rereads, st.just(targets))

    one = st.lists(ages(config), max_size=5).flatmap(sweep)
    return config, draw(st.lists(one, min_size=1, max_size=4))


def _run(
    config: CleanupConfig, store: StateStore, sweep: _Sweep
) -> tuple[list[str], bool]:
    """Plan, reclaim and save one scripted sweep as the orchestrator does.

    Returns
    -------
    tuple[list[str], bool]
        The deleted paths in order, and whether recovery was reported.
    """
    readings = itertools.chain((sweep.first,), sweep.rereads)
    ports = MemorySweep(config, store, lambda _path: next(readings))
    candidates = [
        candidate(f"t{number}", NOW - age) for number, age in enumerate(sweep.ages)
    ]
    plan = ports.planner().plan(FILESYSTEM, candidates)
    deleter = RecordingDeleter()
    reclaimer = ports.reclaimer(candidates, deleter)
    reclaimer.reclaim(plan)
    reclaimer.record_outcome(plan)
    reclaimer.persist_mode(plan)
    return [str(path) for path in deleter.deleted], plan.diagnostics.exit_reached


def _expected_run(
    config: CleanupConfig, mode: Mode, sweep: _Sweep
) -> tuple[list[str], bool]:
    """Say what a sweep in ``mode`` must delete, and whether it recovers.

    Returns
    -------
    tuple[list[str], bool]
        Every stale target oldest first, cut after the first reading strictly
        below the mode's exit percentage, and whether there was such a reading.
        Normal mode has no watermark, so it deletes every stale target.
        The order is borrowed from ``candidate_order``, so this cannot see an
        ordering fault. The plan order is pinned by
        ``test_a_plan_holds_exactly_the_stale_targets_in_a_total_order``.
    """
    stale = sorted(
        (
            candidate(f"t{number}", NOW - age)
            for number, age in enumerate(sweep.ages)
            if age > stale_after(mode, config)
        ),
        key=candidate_order,
    )
    paths = [str(item.path) for item in stale]
    if mode is Mode.NORMAL:
        return paths, True
    leave = (config.critical if mode is Mode.CRITICAL else config.pressure).exit_percent
    for count, reading in enumerate(sweep.rereads[: len(paths)], start=1):
        if reading < leave:
            return paths[:count], True
    return paths, False


@example(
    scenario=(
        DEFAULT_CONFIG,
        [
            _Sweep(96.0, [90.0, 89.0, 10.0], [7201, 7201, 7201]),
            _Sweep(90.0, [90.0, 74.0], [121, 120]),
        ],
    )
)
@given(scenario=_sweeps())
@settings(max_examples=200, deadline=None)
def test_sweeps_stop_only_below_the_watermark_and_keep_the_selected_mode(
    scenario: tuple[CleanupConfig, list[_Sweep]],
) -> None:
    """Recovery is strict, and a recovering sweep does not downgrade the mode.

    Each sweep's mode follows from the first readings of the sweeps so far.
    The lower readings taken while deleting never change what is saved, so a
    filesystem that recovered from critical is still critical at the next
    sweep unless that sweep's own first reading releases it.
    """
    config, sweeps = scenario
    store = memory_store()
    first_readings: list[float] = []
    for sweep in sweeps:
        first_readings.append(sweep.first)
        mode = latched_mode(first_readings, config)

        deleted, recovered = _run(config, store, sweep)

        paths, reached = _expected_run(config, mode, sweep)
        assert deleted == paths, f"wrong deletions for {sweep} in {mode}"
        assert recovered is reached, f"wrong recovery verdict for {sweep} in {mode}"
        assert store.mode_for(FILESYSTEM) is mode, "the selected mode was not saved"
        if reached and mode is not Mode.NORMAL:
            event("recovered")
            if len(paths) < sum(age > stale_after(mode, config) for age in sweep.ages):
                event("recovered with stale targets left")
        if not reached:
            event("left above the watermark")
