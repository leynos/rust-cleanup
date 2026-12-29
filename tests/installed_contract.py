"""Shared refusal and byte limits for installed acceptance helpers.

This is a test-harness foundation, not an application port. For example,
require(False, "unknown") always raises ValueError, including under python -O.
"""

MIB = 1024**2
LOG_LIMIT = 16 * MIB


def require(condition: object, reason: str) -> None:
    """Refuse an uncertain condition even under optimized Python.

    Raises
    ------
    ValueError
        If the check failed.
    """
    if not condition:
        raise ValueError(reason)
