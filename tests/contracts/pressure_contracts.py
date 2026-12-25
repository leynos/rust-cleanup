"""Contracts over the pure pressure decisions.

Every annotated type is imported at run time: CrossHair silently skips a
function whose annotations it cannot resolve. A configuration is built from
integers rather than taken as a symbolic value, which searches far better.
"""

# Each symbolic input is a parameter of its own.
# pylint: disable=too-many-arguments,too-many-positional-arguments

from rust_cleanup.config import CleanupConfig, PressurePolicy, RetentionPolicy
from rust_cleanup.pressure import Mode, exit_watermark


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


def watermark_only_under_pressure(
    mode: Mode, pe: int, px: int, ce: int, cx: int
) -> int | None:
    """Claim that normal mode alone has no recovery watermark.

    post: (__return__ is None) == (mode is Mode.NORMAL)

    Returns
    -------
    int | None
        The watermark the claim is about.
    """
    return exit_watermark(mode, _config(pe, px, ce, cx))
