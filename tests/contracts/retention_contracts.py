"""Contracts over eligibility and recovery.

Claims about the two decisions that let a sweep delete, or stop deleting:
``is_eligible`` and ``is_recovered``. A counterexample means the sweep could
remove a target it should keep, or misjudge that it has freed enough.
``scripts/verify_contracts.py``, behind ``make verify-contracts``, searches
them; a claim refuted or left unconfirmed fails that run.
"""

from pathlib import Path

from rust_cleanup.diagnostics import FilesystemDiagnostics
from rust_cleanup.plans import FilesystemPlan, is_recovered
from rust_cleanup.pressure import FilesystemIdentity, Mode
from rust_cleanup.reclaim import TargetCandidate, is_eligible

_FILESYSTEM = FilesystemIdentity(Path("/"), 1)


def _target(last: float | None) -> TargetCandidate:
    """Describe a target last active at ``last``.

    Returns
    -------
    TargetCandidate
        The target.
    """
    return TargetCandidate(Path("/t"), _FILESYSTEM, last)


def eligibility_of_special_ages(last: float | None, cutoff_time: float) -> bool:
    """Claim what unknown, equal and empty-target ages come to.

    post: not (last is None and __return__)
    post: not (last == cutoff_time and __return__)
    post: __return__ or not (last == float("-inf") and cutoff_time > float("-inf"))

    Returns
    -------
    bool
        Whether the candidate is eligible.
    """
    return is_eligible(_target(last), cutoff_time)


def recovery_needs_a_reading(
    usage: float, watermark: int | None, *, failed: bool
) -> bool:
    """Claim that only a measured usage below a watermark has recovered.

    pre: 0.0 <= usage <= 100.0
    post: __return__ == (not failed and watermark is not None and usage < watermark)

    Returns
    -------
    bool
        Whether the plan counts as recovered.
    """
    diagnostics = FilesystemDiagnostics(
        _FILESYSTEM, usage, usage, None, Mode.PRESSURE, cutoff_seconds=1, scanned=0
    )
    plan = FilesystemPlan(diagnostics, [], 0.0, watermark, usage_failed=failed)
    return is_recovered(plan)


def older_than_the_cutoff(last: float, cutoff_time: float) -> bool:
    """Claim that activity strictly before the cutoff is eligible.

    pre: float("-inf") < last < cutoff_time < float("inf")
    post: __return__

    Returns
    -------
    bool
        Whether it is eligible.
    """
    return is_eligible(_target(last), cutoff_time)


def not_older_than_the_cutoff(last: float, cutoff_time: float) -> bool:
    """Claim that activity at or after the cutoff is kept.

    pre: float("-inf") < cutoff_time <= last < float("inf")
    post: not __return__

    Returns
    -------
    bool
        Whether it is eligible.
    """
    return is_eligible(_target(last), cutoff_time)


def endless_and_unordered_activity(cutoff_time: float) -> tuple[bool, bool]:
    """Claim that ``+inf`` and NaN activity are never old.

    post: __return__ == (False, False)

    Returns
    -------
    tuple[bool, bool]
        Whether each is eligible.
    """
    return (
        is_eligible(_target(float("inf")), cutoff_time),
        is_eligible(_target(float("nan")), cutoff_time),
    )


def endless_and_unordered_cutoffs(last: float | None) -> tuple[bool, bool]:
    """Claim that nothing precedes a ``-inf`` or NaN cutoff.

    post: __return__ == (False, False)

    Returns
    -------
    tuple[bool, bool]
        Whether the target is eligible under each.
    """
    target = _target(last)
    return is_eligible(target, float("-inf")), is_eligible(target, float("nan"))
