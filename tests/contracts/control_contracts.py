"""Controls that every run must reject, or the search itself is not working.

``scripts/verify_contracts.py`` searches them beside the real claims, and its
``MANIFEST`` requires one to be refuted and the other to have an unmet
precondition. A run of this module in which either comes to anything else is
not verified.
"""

from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.pressure import Mode, initial_mode


def narrow_counterexample(usage: int) -> Mode:
    """Claim falsely that the pressure entry watermark is still normal.

    pre: 0 <= usage <= 100
    post: usage != 80 or __return__ is Mode.NORMAL

    Returns
    -------
    Mode
        The mode the claim is about.
    """
    return initial_mode(usage, DEFAULT_CONFIG)


def unsatisfiable_precondition(usage: int) -> Mode:
    """State a claim that nothing can reach.

    pre: usage > 10 and usage < 5
    post: __return__ is Mode.CRITICAL

    Returns
    -------
    Mode
        The mode the claim is about.
    """
    return initial_mode(usage, DEFAULT_CONFIG)
