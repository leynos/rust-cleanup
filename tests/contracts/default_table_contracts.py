"""The default transition table of design section 5, one claim to a row.

The numbers here are the table's, not read from ``DEFAULT_CONFIG``: the table
is the oracle, so a changed default must be refuted.
``scripts/verify_contracts.py``, behind ``make verify-contracts``, searches
these claims.
"""

from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.pressure import Mode, initial_mode, transition_mode


def entry_below_80(usage: float) -> tuple[Mode, Mode]:
    """Claim the row: absent or normal, below 80, is normal.

    pre: 0.0 <= usage < 80.0
    post: __return__[0] is Mode.NORMAL and __return__[1] is Mode.NORMAL

    Returns
    -------
    tuple[Mode, Mode]
        Both modes.
    """
    return (
        initial_mode(usage, DEFAULT_CONFIG),
        transition_mode(Mode.NORMAL, usage, DEFAULT_CONFIG),
    )


def entry_from_80_below_95(usage: float) -> tuple[Mode, Mode]:
    """Claim the row: absent or normal, 80 to below 95, is pressure.

    pre: 80.0 <= usage < 95.0
    post: __return__[0] is Mode.PRESSURE and __return__[1] is Mode.PRESSURE

    Returns
    -------
    tuple[Mode, Mode]
        Both modes.
    """
    return (
        initial_mode(usage, DEFAULT_CONFIG),
        transition_mode(Mode.NORMAL, usage, DEFAULT_CONFIG),
    )


def entry_from_95(usage: float) -> tuple[Mode, Mode]:
    """Claim the row: absent or normal, at least 95, is critical.

    pre: 95.0 <= usage <= 100.0
    post: __return__[0] is Mode.CRITICAL and __return__[1] is Mode.CRITICAL

    Returns
    -------
    tuple[Mode, Mode]
        Both modes.
    """
    return (
        initial_mode(usage, DEFAULT_CONFIG),
        transition_mode(Mode.NORMAL, usage, DEFAULT_CONFIG),
    )


def pressure_below_75(usage: float) -> Mode:
    """Claim the row: pressure, below 75, is normal.

    pre: 0.0 <= usage < 75.0
    post: __return__ is Mode.NORMAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.PRESSURE, usage, DEFAULT_CONFIG)


def pressure_from_75_below_95(usage: float) -> Mode:
    """Claim the row: pressure, 75 to below 95, stays.

    pre: 75.0 <= usage < 95.0
    post: __return__ is Mode.PRESSURE

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.PRESSURE, usage, DEFAULT_CONFIG)


def pressure_from_95(usage: float) -> Mode:
    """Claim the row: pressure, at least 95, is critical.

    pre: 95.0 <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.PRESSURE, usage, DEFAULT_CONFIG)


def critical_from_90(usage: float) -> Mode:
    """Claim the row: critical, at least 90, stays.

    pre: 90.0 <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.CRITICAL, usage, DEFAULT_CONFIG)


def critical_from_75_below_90(usage: float) -> Mode:
    """Claim the row: critical, 75 to below 90, is pressure.

    pre: 75.0 <= usage < 90.0
    post: __return__ is Mode.PRESSURE

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.CRITICAL, usage, DEFAULT_CONFIG)


def critical_below_75(usage: float) -> Mode:
    """Claim the row: critical, below 75, is normal.

    pre: 0.0 <= usage < 75.0
    post: __return__ is Mode.NORMAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.CRITICAL, usage, DEFAULT_CONFIG)
