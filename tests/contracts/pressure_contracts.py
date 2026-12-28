"""Contracts over the pure pressure decisions.

Claims about the functions of ``rust_cleanup.pressure`` that choose a mode and
what follows from it. ``scripts/verify_contracts.py``, behind
``make verify-contracts``, searches them.

Every annotated type is imported at run time: CrossHair silently skips a
function whose annotations it cannot resolve. A configuration is built from
integers, and the previous mode is named in the code, because symbolic
configurations and modes beside a float search badly.
"""

from rust_cleanup.config import CleanupConfig, PressurePolicy, RetentionPolicy
from rust_cleanup.pressure import (
    Mode,
    exit_watermark,
    initial_mode,
    mode_cutoff,
    transition_mode,
)

# Each pair holds (entry, exit), p for pressure and c for critical.
# CrossHair creates an independent symbolic integer at each fixed position.
type Pair = tuple[int, int]
_FULL = 100


def _ordered(pressure: Pair, critical: Pair) -> bool:
    """Admit exactly the supported watermark order.

    Returns
    -------
    bool
        For example, ``(80, 75)`` and ``(95, 80)`` may touch at 80.
    """
    pe, px = pressure
    ce, cx = critical
    return 0 <= px < pe <= cx < ce <= _FULL


def _config(pressure: Pair, critical: Pair) -> CleanupConfig:
    """Build a configuration from its four watermarks.

    Returns
    -------
    CleanupConfig
        Policies with fixed ages and the given watermarks.
    """
    pe, px = pressure
    ce, cx = critical
    return CleanupConfig(
        RetentionPolicy(3), PressurePolicy(2, pe, px), PressurePolicy(1, ce, cx)
    )


def initial_is_critical_at_watermark(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that the critical entry watermark is inclusive.

    pre: _ordered(p, c) and c[0] <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
    """
    return initial_mode(usage, _config(p, c))


def initial_is_not_critical_between(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that the pressure range does not start critical.

    pre: _ordered(p, c) and p[0] <= usage < c[0]
    post: __return__ is not Mode.CRITICAL

    Returns
    -------
    Mode
    """
    return initial_mode(usage, _config(p, c))


def initial_is_normal_below(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that usage below the pressure watermark starts in normal mode.

    pre: _ordered(p, c) and 0.0 <= usage < p[0]
    post: __return__ is Mode.NORMAL

    Returns
    -------
    Mode
    """
    return initial_mode(usage, _config(p, c))


def initial_is_not_normal_at_watermark(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that the pressure entry includes equality below critical.

    pre: _ordered(p, c) and p[0] <= usage < c[0]
    post: __return__ is not Mode.NORMAL

    Returns
    -------
    Mode
    """
    return initial_mode(usage, _config(p, c))


# Each split keeps its boundary. At entry, critical starts at the critical
# entry threshold. In critical mode it lasts down to the critical exit.
# Domain splits at the pressure entry and exit isolate the branches that
# CrossHair could not consistently confirm together.
def entry_from_normal(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that normal mode enters critical at its watermark.

    pre: _ordered(p, c) and c[0] <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.NORMAL, usage, _config(p, c))


def entry_from_pressure(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that pressure mode enters critical at its watermark.

    pre: _ordered(p, c) and c[0] <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.PRESSURE, usage, _config(p, c))


def critical_is_held(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that critical mode is not left early.

    pre: _ordered(p, c) and c[1] <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.CRITICAL, usage, _config(p, c))


def below_both_from_normal(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that normal mode stays out of critical below pressure entry.

    pre: _ordered(p, c) and 0.0 <= usage < p[0]
    post: __return__ is not Mode.CRITICAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.NORMAL, usage, _config(p, c))


def between_entries_from_normal(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that normal mode stays out of critical from pressure entry up.

    pre: _ordered(p, c) and p[0] <= usage < c[0]
    post: __return__ is not Mode.CRITICAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.NORMAL, usage, _config(p, c))


def below_entry_from_pressure(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that pressure mode stays out of critical below its watermark.

    pre: _ordered(p, c) and 0.0 <= usage < c[0]
    post: __return__ is not Mode.CRITICAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.PRESSURE, usage, _config(p, c))


def critical_is_dropped(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that critical mode is left below its exit watermark.

    pre: _ordered(p, c) and 0.0 <= usage < c[1]
    post: __return__ is not Mode.CRITICAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.CRITICAL, usage, _config(p, c))


def normal_again_from_pressure(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that pressure mode is normal again only below pressure exit.

    pre: _ordered(p, c) and 0.0 <= usage <= 100.0
    post: (__return__ is Mode.NORMAL) == (usage < p[1])

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.PRESSURE, usage, _config(p, c))


def below_exit_from_critical(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that critical mode is normal again below pressure exit.

    pre: _ordered(p, c) and 0.0 <= usage < p[1]
    post: __return__ is Mode.NORMAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.CRITICAL, usage, _config(p, c))


def from_exit_up_from_critical(usage: float, p: Pair, c: Pair) -> Mode:
    """Claim that critical mode is not normal from pressure exit up.

    pre: _ordered(p, c) and p[1] <= usage <= 100.0
    post: __return__ is not Mode.NORMAL

    Returns
    -------
    Mode
    """
    return transition_mode(Mode.CRITICAL, usage, _config(p, c))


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


def watermark_follows_mode(mode: Mode, p: Pair, c: Pair) -> int | None:
    """Claim that each mode selects its own recovery watermark.

    post: __return__ == {Mode.NORMAL:None, Mode.PRESSURE:p[1], Mode.CRITICAL:c[1]}[mode]

    Returns
    -------
    int | None
        The watermark.
    """
    return exit_watermark(mode, _config(p, c))
