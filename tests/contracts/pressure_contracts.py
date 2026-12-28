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


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def initial_is_critical_at_watermark(
    usage: float, pe: int, px: int, ce: int, cx: int
) -> Mode:
    """Claim that the critical entry watermark is inclusive.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: ce <= usage <= 100.0
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
        The initial mode.
    """
    return initial_mode(usage, _config(pe, px, ce, cx))


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def initial_is_not_critical_between(
    usage: float, pe: int, px: int, ce: int, cx: int
) -> Mode:
    """Claim that the pressure range does not start critical.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: pe <= usage < ce
    post: __return__ is not Mode.CRITICAL

    Returns
    -------
    Mode
        The initial mode.
    """
    return initial_mode(usage, _config(pe, px, ce, cx))


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def initial_is_normal_below(usage: float, pe: int, px: int, ce: int, cx: int) -> Mode:
    """Claim that usage below the pressure watermark starts in normal mode.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: 0.0 <= usage < pe
    post: __return__ is Mode.NORMAL

    Returns
    -------
    Mode
        The initial mode.
    """
    return initial_mode(usage, _config(pe, px, ce, cx))


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def initial_is_not_normal_at_watermark(
    usage: float, pe: int, px: int, ce: int, cx: int
) -> Mode:
    """Claim that the pressure entry watermark is inclusive.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: pe <= usage <= 100.0
    post: __return__ is not Mode.NORMAL

    Returns
    -------
    Mode
        The initial mode.
    """
    return initial_mode(usage, _config(pe, px, ce, cx))


# Entry into critical is claimed in two halves that meet at its watermark and
# cover every usage: ``ce`` and above (`*_at_watermark`, `entry_from_*`) and
# below it. From critical mode the halves meet at ``cx`` instead
# (`critical_is_held`, `critical_is_dropped`). The normal threshold is split the
# same way at ``pe``. Where CrossHair did not dependably confirm a claim over
# its whole range, it is stated over the parts of it: below ``ce`` as below
# ``pe`` (`initial_is_normal_below`, `below_both_from_normal`) and from ``pe``
# (`*_between*`), and "normal again only below ``px``" as below ``px`` and from
# ``px`` (`*_exit_*`).
# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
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


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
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


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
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


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def below_both_from_normal(usage: float, pe: int, px: int, ce: int, cx: int) -> Mode:
    """Claim that normal mode stays out of critical below ``pe``.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: 0.0 <= usage < pe
    post: __return__ is not Mode.CRITICAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.NORMAL, usage, _config(pe, px, ce, cx))


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def between_entries_from_normal(
    usage: float, pe: int, px: int, ce: int, cx: int
) -> Mode:
    """Claim that normal mode stays out of critical from ``pe`` up.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: pe <= usage < ce
    post: __return__ is not Mode.CRITICAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.NORMAL, usage, _config(pe, px, ce, cx))


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def below_entry_from_pressure(usage: float, pe: int, px: int, ce: int, cx: int) -> Mode:
    """Claim that pressure mode stays out of critical below its watermark.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: 0.0 <= usage < ce
    post: __return__ is not Mode.CRITICAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.PRESSURE, usage, _config(pe, px, ce, cx))


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def critical_is_dropped(usage: float, pe: int, px: int, ce: int, cx: int) -> Mode:
    """Claim that critical mode is left below its exit watermark.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: 0.0 <= usage < cx
    post: __return__ is not Mode.CRITICAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.CRITICAL, usage, _config(pe, px, ce, cx))


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def normal_again_from_pressure(
    usage: float, pe: int, px: int, ce: int, cx: int
) -> Mode:
    """Claim that pressure mode is normal again only below ``px``.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: 0.0 <= usage <= 100.0
    post: (__return__ is Mode.NORMAL) == (usage < px)

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.PRESSURE, usage, _config(pe, px, ce, cx))


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def below_exit_from_critical(usage: float, pe: int, px: int, ce: int, cx: int) -> Mode:
    """Claim that critical mode is normal again below ``px``.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: 0.0 <= usage < px
    post: __return__ is Mode.NORMAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.CRITICAL, usage, _config(pe, px, ce, cx))


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def from_exit_up_from_critical(
    usage: float, pe: int, px: int, ce: int, cx: int
) -> Mode:
    """Claim that critical mode is not normal from ``px`` up.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: px <= usage <= 100.0
    post: __return__ is not Mode.NORMAL

    Returns
    -------
    Mode
        The next mode.
    """
    return transition_mode(Mode.CRITICAL, usage, _config(pe, px, ce, cx))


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


# CrossHair varies four watermarks independently of the fifth input.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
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
