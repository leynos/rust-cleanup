"""Contracts for a scan that could not inspect the whole tree.

Discovery decides what the sweep is allowed to delete, so a scan that failed
part way must be distinguishable from one that found little. ``DiscoveryScan``
separates the two: ``omissions`` records candidates the scan deliberately
declined, and ``failures`` counts the scan's own inspections it could not
complete, with ``complete`` true only when there were none. Optional fallback
evidence that cannot be inspected declines that candidate as a
``fallback-unreadable`` omission instead of failing the whole scan.

The positive-evidence rules for which directories count as Cargo output live in
:mod:`test_cargo_discovery`. These contracts are about the scan's own
bookkeeping, so they use the simplest possible trees and never assert which
directory was found, only whether the scan can be trusted.
"""

import os
import typing as typ

import pytest
from fault_doubles import raises_oserror

from rust_cleanup import TARGET_DIR, fallback_survey
from rust_cleanup.discovery import fallback_check, scan_target_dirs

if typ.TYPE_CHECKING:
    from pathlib import Path

_ROOT_BYPASS = "root bypasses directory permission bits"


def test_a_missing_root_is_an_incomplete_scan_not_an_empty_one(tmp_path: Path) -> None:
    """A root that cannot be walked fails the scan without needing permissions.

    The permission-based case below can skip under a privileged runner. A
    missing root produces the same kind of environmental failure everywhere,
    so it pins the contract deterministically: an unwalkable root is one
    failed inspection, an empty target list, and an incomplete scan.
    """
    scan = scan_target_dirs(tmp_path / "absent")

    assert not scan.targets, "a missing root reported targets"
    assert scan.failures == 1, "a missing root was not one failed inspection"
    assert not scan.complete, "a missing root was reported as a complete scan"


def test_omissions_are_reported_without_making_the_scan_incomplete(
    tmp_path: Path,
) -> None:
    """Declining a candidate is a decision, not a failed inspection."""
    (tmp_path / TARGET_DIR).mkdir()

    scan = scan_target_dirs(tmp_path)

    assert scan.complete, "a deliberate omission was reported as a failed inspection"
    assert len(scan.omissions) == 1, "the omission was not recorded"


@pytest.mark.skipif(os.geteuid() == 0, reason=_ROOT_BYPASS)
@pytest.mark.parametrize("uninspectable", ["candidate", "link-destination"])
def test_an_uninspectable_candidate_makes_the_scan_incomplete(
    tmp_path: Path, uninspectable: str
) -> None:
    """A candidate that cannot be inspected is a hard failure, however reached.

    A link is omitted only when its destination can be shown to hold Cargo
    output. When that cannot be established the link is neither followed nor
    declared irrelevant: what it points at was never seen, so the scan must
    not be treated as complete.

    Parameters
    ----------
    tmp_path : Path
        Root directory searched for build output.
    uninspectable : str
        The unreadable candidate: ``candidate`` for a directory reached
        directly, or ``link-destination`` for the target of a linked output.
    """
    if uninspectable == "candidate":
        root = tmp_path
        blocked = root / TARGET_DIR
        blocked.mkdir()
        (blocked / "data").write_text("x", encoding="utf-8")
    else:
        root = tmp_path / "root"
        root.mkdir()
        blocked = tmp_path / "external"
        (blocked / "debug").mkdir(parents=True)
        (root / "linked-build-output").symlink_to(blocked, target_is_directory=True)
    blocked.chmod(0o000)
    try:
        scan = scan_target_dirs(root)
    finally:
        blocked.chmod(0o700)
    assert not scan.complete, f"an uninspectable {uninspectable} did not fail the scan"


def test_a_fallback_unreadable_omission_leaves_the_scan_complete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Optional fallback evidence failures decline a candidate, not the scan.

    The fallback is optional evidence, so a tree it cannot inspect is recorded
    as a ``fallback-unreadable`` omission rather than incrementing ``failures``.
    ``complete`` can therefore be true while such an omission is present, and a
    caller that needs to know about it inspects ``scan.omissions``.
    """
    candidate = tmp_path / TARGET_DIR
    candidate.mkdir()
    (candidate / "debug").mkdir()
    monkeypatch.setattr(fallback_survey, "scan_entries", raises_oserror("cannot list"))

    scan = scan_target_dirs(tmp_path, fallback_check)

    assert scan.failures == 0, "optional fallback evidence failure counted as a failure"
    assert scan.complete, "a fallback-unreadable omission made the scan incomplete"
    assert not scan.targets, "a candidate the fallback could not inspect was offered"
    assert [omission.reason for omission in scan.omissions] == [
        "fallback-unreadable"
    ], "the fallback decline reason was not preserved in the scan's omissions"
