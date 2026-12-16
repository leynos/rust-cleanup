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

from ext4_support import requires_git
from fallback_support import partial_target
from git_repo_support import init_repository
from sweep_support import inert_sweep

from rust_cleanup.discovery import fallback_check
from rust_cleanup.evidence import DeclineReasonChecker

if typ.TYPE_CHECKING:
    from pathlib import Path

_EVIDENCE = DeclineReasonChecker(fallback=fallback_check)


def _admitted_candidate(tmp_path: Path) -> tuple[Path, Path]:
    """Create a repository holding a candidate the fallback admits.

    Returns
    -------
    tuple[Path, Path]
        The repository and the partially cleaned candidate inside it.
    """
    repository = init_repository(tmp_path / "repo")
    return repository, partial_target(repository)


@requires_git
def test_a_fallback_target_is_deleted_by_a_real_sweep(tmp_path: Path) -> None:
    """The fallback admission survives the pre-deletion evidence re-check."""
    repository, candidate = _admitted_candidate(tmp_path)

    outcome = inert_sweep(repository, tmp_path)

    assert outcome.scanned == 1, "the fallback target was not offered at all"
    assert not outcome.discovery_failed, "the scan reported itself incomplete"
    assert outcome.deleted == 1, (
        "the fallback target was offered but preserved before deletion"
    )
    assert outcome.filesystems[0].deleted_paths == [candidate.resolve()], (
        "the deleted path was not the fallback candidate"
    )


@requires_git
def test_the_recheck_reapplies_the_fallback(tmp_path: Path) -> None:
    """A fallback-admitted directory is still accepted immediately before use."""
    _repository, candidate = _admitted_candidate(tmp_path)

    assert _EVIDENCE(candidate.resolve()) is None, (
        "the re-check declined a directory discovery admitted"
    )


@requires_git
def test_the_recheck_declines_a_tree_that_became_a_checkout(
    tmp_path: Path,
) -> None:
    """A source marker appearing after discovery protects the candidate."""
    _repository, candidate = _admitted_candidate(tmp_path)
    (candidate / "Cargo.toml").write_text("[package]\n", encoding="utf-8")

    assert _EVIDENCE(candidate.resolve()) == "source-tree", (
        "a directory that became a checkout was still admitted"
    )


@requires_git
def test_the_recheck_declines_a_tree_that_lost_a_family(
    tmp_path: Path,
) -> None:
    """Removing one family drops the candidate below the documented minimum."""
    _repository, candidate = _admitted_candidate(tmp_path)
    shutil.rmtree(candidate / "debug" / "deps")

    assert _EVIDENCE(candidate.resolve()) == "fallback-insufficient-evidence", (
        "a directory that lost a family was still admitted"
    )


@requires_git
def test_the_recheck_declines_a_directory_now_holding_a_symlink(
    tmp_path: Path,
) -> None:
    """A link appearing after discovery protects the candidate."""
    _repository, candidate = _admitted_candidate(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (candidate / "escape").symlink_to(outside, target_is_directory=True)

    assert _EVIDENCE(candidate.resolve()) == "fallback-symlink", (
        "a directory that gained a symlink was still admitted"
    )
