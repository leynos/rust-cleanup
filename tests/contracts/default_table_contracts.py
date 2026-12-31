"""The default transition table of design section 5, one claim to a row.

The numbers here are the table's, not read from ``DEFAULT_CONFIG``: the table
is the oracle, so a changed default must be refuted.
``scripts/verify_contracts.py``, behind ``make verify-contracts``, searches
these claims.
"""

from rust_cleanup.config import DEFAULT_CONFIG, CleanupConfig
from rust_cleanup.pressure import Mode, initial_mode, transition_mode


def _entry_modes(usage: float, config: CleanupConfig) -> tuple[Mode, Mode]:
    """Compare an initial decision with the next sweep from normal mode.

    Returns
    -------
    tuple[Mode, Mode]
        At 80% the default policy puts both decisions in pressure mode.
    """
    return (
        initial_mode(usage, config),
        transition_mode(Mode.NORMAL, usage, config),
    )


def entry_below_80(usage: float) -> tuple[Mode, Mode]:
    """At 79% both first use and a normal-mode sweep stay normal.

    pre: 0.0 <= usage < 80.0
    post: __return__[0] is Mode.NORMAL and __return__[1] is Mode.NORMAL

    Returns
    -------
    tuple[Mode, Mode]
    """
    return _entry_modes(usage, DEFAULT_CONFIG)


def entry_from_80_below_95(usage: float) -> tuple[Mode, Mode]:
    """At 80% both paths enter pressure, even at exact equality.

    pre: 80.0 <= usage < 95.0
    post: __return__[0] is Mode.PRESSURE and __return__[1] is Mode.PRESSURE

    Returns
    -------
    tuple[Mode, Mode]
    """
    return _entry_modes(usage, DEFAULT_CONFIG)


def entry_from_95(usage: float) -> tuple[Mode, Mode]:
    """At 95% both paths enter critical mode directly.

    pre: 95.0 <= usage <= 100.0
    post: __return__[0] is Mode.CRITICAL and __return__[1] is Mode.CRITICAL

    Returns
    -------
    tuple[Mode, Mode]
    """
    return _entry_modes(usage, DEFAULT_CONFIG)


def pressure_below_75(usage: float) -> Mode:
    """At 74% the filesystem moves from pressure to normal.

    pre: 0.0 <= usage < 75.0
    post: __return__ is Mode.NORMAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.PRESSURE, usage, DEFAULT_CONFIG)


def pressure_from_75_below_95(usage: float) -> Mode:
    """At 75% recovery is still incomplete and pressure persists.

    pre: 75.0 <= usage < 95.0
    post: __return__ is Mode.PRESSURE

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.PRESSURE, usage, DEFAULT_CONFIG)


def pressure_from_95(usage: float) -> Mode:
    """At 95% a pressure sweep escalates to critical.

    pre: 95.0 <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.PRESSURE, usage, DEFAULT_CONFIG)


def critical_from_90(usage: float) -> Mode:
    """At 90% a critical sweep cannot yet step down to pressure.

    pre: 90.0 <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.CRITICAL, usage, DEFAULT_CONFIG)


def critical_from_75_below_90(usage: float) -> Mode:
    """At 75% a critical sweep steps down only as far as pressure.

    pre: 75.0 <= usage < 90.0
    post: __return__ is Mode.PRESSURE

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.CRITICAL, usage, DEFAULT_CONFIG)


def critical_below_75(usage: float) -> Mode:
    """At 74% both exit points have been crossed and normal mode resumes.

    pre: 0.0 <= usage < 75.0
    post: __return__ is Mode.NORMAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.CRITICAL, usage, DEFAULT_CONFIG)
