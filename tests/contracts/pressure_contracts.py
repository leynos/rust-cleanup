"""Contracts over the pure pressure decisions.

Every annotated type is imported at run time: CrossHair silently skips a
function whose annotations it cannot resolve. A configuration is built from
integers, and the previous mode is named in the code, because symbolic
configurations and modes beside a float search badly.
"""

# Each symbolic input is a parameter of its own.
# pylint: disable=too-many-arguments,too-many-positional-arguments

from rust_cleanup.config import CleanupConfig, PressurePolicy, RetentionPolicy
from rust_cleanup.pressure import (
    Mode,
    exit_watermark,
    initial_mode,
    mode_cutoff,
    transition_mode,
)


def _config(pe: int, px: int, ce: int, cx: int) -> CleanupConfig:
    """Build a configuration from its four watermarks.

    Returns
    -------
    CleanupConfig
        Policies with fixed ages and the given watermarks.
    """
    return CleanupConfig(
        RetentionPolicy(3), PressurePolicy(2, pe, px), PressurePolicy(1, ce, cx)
    )


def initial_thresholds(usage: float, pe: int, px: int, ce: int, cx: int) -> Mode:
    """Claim that both entry watermarks are inclusive.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: 0.0 <= usage <= 100.0
    post: (__return__ is Mode.CRITICAL) == (usage >= ce)
    post: (__return__ is Mode.NORMAL) == (usage < pe)

    Returns
    -------
    Mode
        The initial mode.
    """
    return initial_mode(usage, _config(pe, px, ce, cx))


def entry_from_normal(usage: float, pe: int, px: int, ce: int, cx: int) -> Mode:
    """Claim that normal mode enters critical at its watermark.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: ce <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.NORMAL, usage, _config(pe, px, ce, cx))


def entry_from_pressure(usage: float, pe: int, px: int, ce: int, cx: int) -> Mode:
    """Claim that pressure mode enters critical at its watermark.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: ce <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.PRESSURE, usage, _config(pe, px, ce, cx))


def entry_from_critical(usage: float, pe: int, px: int, ce: int, cx: int) -> Mode:
    """Claim that critical mode enters critical at its watermark.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: ce <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.CRITICAL, usage, _config(pe, px, ce, cx))


def critical_is_held(usage: float, pe: int, px: int, ce: int, cx: int) -> Mode:
    """Claim that critical mode is not left early.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: cx <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.CRITICAL, usage, _config(pe, px, ce, cx))


def pressure_is_left(
    usage: float, pe: int, px: int, ce: int, cx: int
) -> tuple[Mode, Mode]:
    """Claim that only the pressure exit watermark leads back to normal.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: 0.0 <= usage <= 100.0
    post: (__return__[0] is Mode.NORMAL) == (usage < px)
    post: (__return__[1] is Mode.NORMAL) == (usage < px)

    Returns
    -------
    tuple[Mode, Mode]
        The next mode from pressure and from critical.
    """
    config = _config(pe, px, ce, cx)
    return (
        transition_mode(Mode.PRESSURE, usage, config),
        transition_mode(Mode.CRITICAL, usage, config),
    )


def cutoff_follows_mode(mode: Mode, a: int, b: int, c: int) -> int:
    """Claim that each mode selects its own retention age.

    post: __return__ == {Mode.NORMAL: a, Mode.PRESSURE: b, Mode.CRITICAL: c}[mode]

    Returns
    -------
    int
        The cutoff in seconds.
    """
    config = CleanupConfig(
        RetentionPolicy(a), PressurePolicy(b, 80, 70), PressurePolicy(c, 90, 80)
    )
    return mode_cutoff(mode, config)


def watermark_follows_mode(
    mode: Mode, pe: int, px: int, ce: int, cx: int
) -> int | None:
    """Claim that each mode selects its own recovery watermark.

    post: __return__ == {Mode.NORMAL: None, Mode.PRESSURE: px, Mode.CRITICAL: cx}[mode]

    Returns
    -------
    int | None
        The watermark.
    """
    return exit_watermark(mode, _config(pe, px, ce, cx))
