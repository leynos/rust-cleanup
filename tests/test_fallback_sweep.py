"""Sweep-level contracts for a fallback-admitted target.

Discovery and reclamation both decide whether a directory is build output. A
fallback candidate must survive *both* decisions: discovery must offer it, and
the re-check immediately before deletion must accept it on the same evidence.
Re-applying only the base rule would preserve every partially cleaned target at
the last moment, which would make the fallback useless, so these contracts run
the real sweep over a real repository and assert the deletion happens.

They also pin the opposite direction: when the tree changes between discovery
and deletion, the re-check's fresh survey declines it.
"""

import shutil
import typing as typ

import pytest
from cargo_fixture_support import write_fingerprint_record, write_rmeta
from conftest import InactiveBuilds, RunOptions, build_run, synthetic_identity
from git_repo_support import init_repository

from rust_cleanup import CleanupOutcome, cleanup_scan_roots
from rust_cleanup.discovery import fallback_check
from rust_cleanup.evidence import DeclineReasonChecker
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from pathlib import Path

git_available = pytest.mark.skipif(
    shutil.which("git") is None, reason="git is required for the fallback"
)


def _sweep(
    root: Path, tmp_path: Path, **overrides: typ.Unpack[RunOptions]
) -> CleanupOutcome:
    """Run one inert sweep over ``root`` with every safeguard scripted open.

    Parameters
    ----------
    root : Path
        Repository to sweep.
    tmp_path : Path
        Test directory holding the sweep's state document.
    **overrides : Unpack[RunOptions]
        CleanupRun overrides layered over the inert defaults.

    Returns
    -------
    CleanupOutcome
        The completed sweep outcome.
    """
    options: RunOptions = {
        "state_store": StateStore(tmp_path / "state.json"),
        "active_build_detector": InactiveBuilds(),
        "usage_getter": lambda _path: 1.0,
        "identity_getter": lambda _path: synthetic_identity(tmp_path),
        "activity_getter": lambda _path: 1.0,
        "now": 10000,
        **overrides,
    }
    return cleanup_scan_roots((root,), build_run(**options))


def _partial_target(root: Path, name: str = "target") -> Path:
    """Create an ignored candidate holding two validated families.

    Parameters
    ----------
    root : Path
        Repository root the candidate is created under.
    name : str, default="target"
        Candidate directory name.

    Returns
    -------
    Path
        The partially cleaned candidate.
    """
    candidate = root / name
    profile = candidate / "debug"
    write_fingerprint_record(profile)
    write_rmeta(profile)
    return candidate


@git_available
def test_a_fallback_target_is_deleted_by_a_real_sweep(tmp_path: Path) -> None:
    """The fallback admission survives the pre-deletion evidence re-check."""
    repository = init_repository(tmp_path / "repo")
    candidate = _partial_target(repository)

    outcome = _sweep(repository, tmp_path)

    assert outcome.scanned == 1, "the fallback target was not offered at all"
    assert not outcome.discovery_failed, "the scan reported itself incomplete"
    assert outcome.deleted == 1, (
        "the fallback target was offered but preserved before deletion"
    )
    assert outcome.filesystems[0].deleted_paths == [candidate.resolve()], (
        "the deleted path was not the fallback candidate"
    )


@git_available
def test_the_recheck_reapplies_the_fallback(tmp_path: Path) -> None:
    """A fallback-admitted directory is still accepted immediately before use."""
    repository = init_repository(tmp_path / "repo")
    candidate = _partial_target(repository)
    checker = DeclineReasonChecker(fallback=fallback_check)

    assert checker(candidate.resolve()) is None, (
        "the re-check declined a directory discovery admitted"
    )


@git_available
def test_the_recheck_declines_a_tree_that_became_a_checkout(
    tmp_path: Path,
) -> None:
    """A source marker appearing after discovery protects the candidate."""
    repository = init_repository(tmp_path / "repo")
    candidate = _partial_target(repository)
    checker = DeclineReasonChecker(fallback=fallback_check)
    assert checker(candidate.resolve()) is None, "the fixture was not admitted"
    (candidate / "Cargo.toml").write_text("[package]\n", encoding="utf-8")

    assert checker(candidate.resolve()) == "source-tree", (
        "a directory that became a checkout was still admitted"
    )


@git_available
def test_the_recheck_declines_a_tree_that_lost_a_family(
    tmp_path: Path,
) -> None:
    """Removing one family drops the candidate below the documented minimum."""
    repository = init_repository(tmp_path / "repo")
    candidate = _partial_target(repository)
    checker = DeclineReasonChecker(fallback=fallback_check)
    assert checker(candidate.resolve()) is None, "the fixture was not admitted"
    shutil.rmtree(candidate / "debug" / "deps")

    assert checker(candidate.resolve()) == "fallback-insufficient-evidence", (
        "a directory that lost a family was still admitted"
    )


@git_available
def test_the_recheck_declines_a_directory_now_holding_a_symlink(
    tmp_path: Path,
) -> None:
    """A link appearing after discovery protects the candidate."""
    repository = init_repository(tmp_path / "repo")
    candidate = _partial_target(repository)
    checker = DeclineReasonChecker(fallback=fallback_check)
    assert checker(candidate.resolve()) is None, "the fixture was not admitted"
    outside = tmp_path / "outside"
    outside.mkdir()
    (candidate / "escape").symlink_to(outside, target_is_directory=True)

    assert checker(candidate.resolve()) == "fallback-symlink", (
        "a directory that gained a symlink was still admitted"
    )
