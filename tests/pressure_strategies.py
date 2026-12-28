"""Hypothesis strategies for the pressure policy, shared by its properties.

The pressure, planning and isolation properties all need two things: a
configuration the loader accepts, and readings and ages that land on, just
inside and just outside the boundaries that configuration sets. Drawing both
here keeps one definition of "valid" and of "near a boundary".
"""

import math
import typing as typ
from pathlib import Path

from hypothesis import strategies as st

from rust_cleanup.config_loading import load_config
from rust_cleanup.pressure import Mode

if typ.TYPE_CHECKING:
    from rust_cleanup.config import CleanupConfig

# No file of this name exists, so the loader applies the overrides to the
# built-in defaults and writes nothing.
_NO_CONFIG_FILE = Path(__file__).with_name("no-such-config.toml")
_LONGEST_CUTOFF = 24 * 60 * 60


def load_policy(
    pressure: tuple[int, int, int], critical: tuple[int, int, int]
) -> CleanupConfig:
    """Build a configuration through the production loader and its checks.

    Parameters
    ----------
    pressure : tuple[int, int, int]
        Entry percentage, exit percentage and cutoff seconds.
    critical : tuple[int, int, int]
        The same three values for critical mode.

    Returns
    -------
    CleanupConfig
        The validated configuration. The normal cutoff is the other two added
        together, so it differs from both; those two may be equal.
    """
    overrides = {
        "normal_stale_after": pressure[2] + critical[2],
        "pressure_enter_percent": pressure[0],
        "pressure_exit_percent": pressure[1],
        "pressure_stale_after": pressure[2],
        "critical_enter_percent": critical[0],
        "critical_exit_percent": critical[1],
        "critical_stale_after": critical[2],
    }
    return load_config(_NO_CONFIG_FILE, overrides)


@st.composite
def thresholds(
    draw: st.DrawFn,
) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Draw any thresholds the loader accepts, without rejecting draws.

    Each exit percentage lies below its own entry, and the critical entry lies
    above the pressure entry. The critical exit is otherwise free, so it may
    fall below the pressure exit.

    Returns
    -------
    tuple[tuple[int, int, int], tuple[int, int, int]]
        The pressure and critical arguments of :func:`load_policy`.
    """
    critical_enter = draw(st.integers(2, 100))
    pressure_enter = draw(st.integers(1, critical_enter - 1))
    cutoff = st.integers(1, _LONGEST_CUTOFF)
    return (
        (pressure_enter, draw(st.integers(0, pressure_enter - 1)), draw(cutoff)),
        (critical_enter, draw(st.integers(0, critical_enter - 1)), draw(cutoff)),
    )


def configs() -> st.SearchStrategy[CleanupConfig]:
    """Draw any configuration the loader accepts, as the loader builds it.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[CleanupConfig]
        Valid configurations.
    """
    return thresholds().map(lambda pair: load_policy(*pair))


def watermarks(config: CleanupConfig) -> tuple[int, ...]:
    """Return the four percentages a reading is compared with.

    Returns
    -------
    tuple[int, ...]
        Both entry and both exit percentages.
    """
    return (
        config.critical.enter_percent,
        config.critical.exit_percent,
        config.pressure.enter_percent,
        config.pressure.exit_percent,
    )


def usage_readings(config: CleanupConfig) -> st.SearchStrategy[float]:
    """Draw used-capacity percentages, favouring each watermark's neighbourhood.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[float]
        Readings from 0 to 100: a watermark, the floating-point value on either
        side of one, or anything in the range.
    """
    edges = {
        min(100.0, max(0.0, edge))
        for mark in watermarks(config)
        for edge in (
            float(mark),
            math.nextafter(mark, -math.inf),
            math.nextafter(mark, math.inf),
        )
    }
    return st.one_of(st.sampled_from(sorted(edges)), st.floats(0.0, 100.0))


def ages(config: CleanupConfig) -> st.SearchStrategy[int]:
    """Draw inactivity ages one second either side of, and on, every cutoff.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[int]
        Ages in seconds, so that ties and exact cutoffs are common.
    """
    cutoffs = (
        config.normal.stale_after,
        config.pressure.stale_after,
        config.critical.stale_after,
    )
    return st.sampled_from(
        sorted({cutoff + step for cutoff in cutoffs for step in (-1, 0, 1)})
    )


def stale_after(mode: Mode, config: CleanupConfig) -> int:
    """Read the cutoff configured for a mode, by the mode's name.

    Returns
    -------
    int
        The inactivity cutoff in seconds.
    """
    policy = {
        Mode.NORMAL: config.normal,
        Mode.PRESSURE: config.pressure,
        Mode.CRITICAL: config.critical,
    }[mode]
    return policy.stale_after


def latched_mode(readings: list[float], config: CleanupConfig) -> Mode:
    """State the hysteresis rule over a whole history of readings.

    A pressure mode latches: it holds from a reading at or above its entry
    percentage for as long as every later reading is at or above its exit
    percentage. This looks back over the history instead of stepping a second
    transition table beside the production one.

    Returns
    -------
    Mode
        The mode in force after the last reading of a filesystem that had no
        saved mode before the first.
    """

    def holds(enter: int, leave: int) -> bool:
        """Report whether one mode's latch is still closed.

        Returns
        -------
        bool
            Whether some reading entered the mode and no later one left it.
        """
        return any(
            reading >= enter and all(later >= leave for later in readings[place + 1 :])
            for place, reading in enumerate(readings)
        )

    if holds(config.critical.enter_percent, config.critical.exit_percent):
        return Mode.CRITICAL
    if holds(config.pressure.enter_percent, config.pressure.exit_percent):
        return Mode.PRESSURE
    return Mode.NORMAL
