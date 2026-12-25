"""The checks made before a deletion report what they find and record nothing."""

import copy
import typing as typ
from unittest import mock

import pytest
from test_reclamation_support import plan_for

from rust_cleanup.deletion_checks import DeletionChecks, Protection
from rust_cleanup.reclaim import BuildStatus, ScopeStatus

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("status", "found"),
    [
        pytest.param(
            BuildStatus.UNCERTAIN,
            Protection("active-build", inspection_incomplete=True),
            id="incomplete",
        ),
        pytest.param(BuildStatus.ACTIVE, Protection("active-build"), id="build"),
        pytest.param(BuildStatus.FREE, None, id="free"),
    ],
)
def test_the_build_check_returns_its_outcome_and_leaves_the_plan_alone(
    tmp_path: Path, status: BuildStatus, found: Protection | None
) -> None:
    """An incomplete inspection is told apart without the check counting it."""
    plan = plan_for(tmp_path, last_activity=100.0, cutoff_time=1_000.0)
    candidate = plan.candidates[0]
    before = copy.deepcopy(plan.diagnostics)
    checks = DeletionChecks(
        detector_factory=lambda: mock.Mock(detect=lambda _path: status),
        lock_probe=mock.Mock(holds_lock=lambda _path: False),
        path_identity=lambda _path: candidate.identity,
        activity_getter=lambda _path: candidate.last_activity,
        evidence=lambda _path: None,
        scope_resolver=mock.Mock(return_value=ScopeStatus.IN_SCOPE),
        roots=(tmp_path,),
        mount_check=lambda _path: None,
    )

    assert checks.protection(plan, candidate) == found, "the outcome is wrong"
    assert plan.diagnostics == before, "the check recorded something"
