"""Retain bounded failure facts without inferring descendant retirement.

These qualification-only helpers own the failure projection, separate from
successful execution. For example, record_failure(root, task, error) preserves
the original interruption if writing its diagnostic fails.
"""

import itertools
import json
import os
from pathlib import Path

import installed_lane_results as results
from installed_lane_output import RECEIPT_LIMIT, record
from installed_wheel import identity

CASE_LIMIT = 64


def retirement(root: Path, task: Path) -> dict:
    """Report only independently inspectable remaining owned stage evidence.

    Returns
    -------
    dict
        Failed cases may already have retired; unknown state remains explicit.
    """
    try:
        stage = json.loads(results.small(task / "stage.json", RECEIPT_LIMIT))
        path = Path(stage["stage"])
        if path.parent != root / "build" or not path.name.startswith(
            "installed-acceptance."
        ):
            return {"stage": "unknown namespace"}
        if not os.path.lexists(path):
            return {
                "stage": "absent",
                "failed_case_retention": (
                    "some assertions may follow successful case retirement"
                ),
            }
        if identity(path, private=True) != tuple(stage["identity"]):
            return {"stage": "changed identity"}
        cases = list(itertools.islice(path.glob("case-*"), CASE_LIMIT + 1))
        return {
            "stage": str(path),
            "remaining_case_names": [case.name for case in cases[:CASE_LIMIT]],
            "case_name_overflow": len(cases) > CASE_LIMIT,
            "descendant_retirement": "not established after failure",
        }
    except OSError, ValueError, KeyError, TypeError:
        return {"stage": "unavailable", "descendant_retirement": "not established"}


def record_failure(root: Path, task: Path, error: BaseException) -> None:
    """Record uncertainty without replacing the primary failure or cancellation."""
    try:
        record(
            task / "failure.json",
            {
                "status": "failed",
                "exception": type(error).__name__,
                "diagnostic": str(error)[:512],
                "retirement": retirement(root, task),
            },
        )
    except OSError as recording_error:
        error.add_note(
            "Failure evidence could not be written: " + type(recording_error).__name__
        )
