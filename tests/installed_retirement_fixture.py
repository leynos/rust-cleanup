"""Real retirement refusal and CLI publication over a synthetic owned stage.

This fixture never installs a wheel or runs Cargo. It checks the filesystem
retirement port and the actual publish CLI, supplementing the separately
qualified native success path. Copied helpers run only under the private root.
"""

import dataclasses
import hashlib
import json
import shutil
import sys
import typing as typ

import installed_lane_admission as admission
import installed_lane_evidence as evidence
import installed_lane_failure as failure
import installed_lane_run as lane
import installed_lane_subject as subjects
import installed_support as support
import installed_wheel as wheel
import pytest
from installed_contract import require
from installed_lane_output import record

if typ.TYPE_CHECKING:
    from pathlib import Path

SOURCE = "a" * 40


@dataclasses.dataclass(frozen=True, slots=True)
class FailedStage:
    """The exact private namespace and still-owned failed retirement payload."""

    root: Path
    task: Path
    stage: Path
    environment: dict[str, str]


def prepare(root: Path) -> FailedStage:
    """Use a real permission refusal, then record failure through the real writer.

    Returns
    -------
    FailedStage
        Synthetic source metadata and archive, never native qualification.
    """
    root.mkdir(mode=0o700)
    environment = wheel.SYSTEM | {
        "GITHUB_ACTIONS": "true",
        "RUNNER_ENVIRONMENT": "github-hosted",
        "RUNNER_OS": "Linux",
        "GITHUB_REPOSITORY": "leynos/rust-cleanup",
        "GITHUB_WORKSPACE": str(root),
        "GITHUB_EVENT_NAME": "pull_request",
        "GITHUB_WORKFLOW_REF": (
            "leynos/rust-cleanup/.github/workflows/"
            "installed-cargo.yml@refs/pull/144/merge"
        ),
        "GITHUB_WORKFLOW_SHA": "b" * 40,
        "GITHUB_RUN_ID": "123",
        "GITHUB_RUN_ATTEMPT": "1",
        "QUALIFICATION_HEAD": SOURCE,
        "QUALIFICATION_BASE": "c" * 40,
    }
    hosting = admission._hosting(root, environment, SOURCE)
    task = evidence.ensure_task(root, SOURCE, hosting, clock=lambda: 1_800_000_000)
    stage = root / "build/installed-acceptance.refused"
    stage.mkdir(mode=0o700, parents=True)
    wheels = stage / "wheels"
    wheels.mkdir()
    data = b"non-executable retirement-port fixture; not an installed wheel"
    (wheels / "synthetic.whl").write_bytes(data)
    blocked = stage / "blocked"
    blocked.mkdir()
    (blocked / "kept").write_bytes(b"owned retained payload")
    with pytest.MonkeyPatch.context() as patch:
        # Root selection is the existing fixture seam. The stage owner, inode,
        # mount lookup, archive preservation and rmtree are all real OS work.
        patch.setattr(wheel, "REPO", root)
        subject = subjects.Subject(
            stage,
            SOURCE,
            "d" * 40,
            hashlib.sha256(data).hexdigest(),
            support._stage(stage),
            {},
        )
        record(
            task / "stage.json",
            {"stage": str(stage), "identity": wheel.identity(stage, private=True)},
        )
        mode = blocked.stat().st_mode & 0o7777
        blocked.chmod(0o500)
        try:
            with pytest.raises(PermissionError) as caught:
                lane._retire(subject, task)
            failure.record_failure(root, task, caught.value)
        finally:
            blocked.chmod(mode)
    require(stage.is_dir(), "failed retirement lost its owned root")
    require(
        (blocked / "kept").read_bytes() == b"owned retained payload",
        "permission refusal lost protected payload",
    )
    require(
        not (task / "result.json").exists(), "failed retirement published local success"
    )
    return FailedStage(root, task, stage, environment)


def copy_publish_command(case: FailedStage) -> Path:
    """Copy exact current helpers for a real private-root publish CLI invocation.

    Returns
    -------
    Path
        The copied command. Its source is not a qualified Git candidate.
    """
    destination = case.root / "tests"
    destination.mkdir()
    helpers = [
        *wheel.REPO.joinpath("tests").glob("installed*.py"),
        wheel.REPO / "tests/checked_run.py",
        wheel.REPO / "tests/baseline_admission.py",
    ]
    for helper in helpers:
        shutil.copyfile(helper, destination / helper.name)
    (case.root / ".venv").symlink_to(sys.prefix, target_is_directory=True)
    return destination / "installed_qualification.py"


def require_failed_publication(case: FailedStage) -> None:
    """Check actual packet failure and the complement of successful evidence."""
    publication = json.loads((case.task / "publish/publication.json").read_bytes())
    require(
        publication["complete_local_packet"] is False,
        "failed retirement became complete",
    )
    require(
        publication["result_status"] == "unavailable", "failure invented local success"
    )
    require(
        not (case.task / "publish/result.json").exists(),
        "failed CLI published a success receipt",
    )
    receipt = json.loads((case.task / "publish/failure.json").read_bytes())
    require(receipt["exception"] == "PermissionError", "real retirement error changed")
    require(case.stage.is_dir(), "publication deleted failed-stage evidence")
