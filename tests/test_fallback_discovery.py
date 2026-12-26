"""End-to-end contracts for fallback admission through discovery.

These contracts run the real survey, the real Git adapter, and the real
classifier together over trees in ``tmp_path``. They are the acceptance tests
for the issue: a partially cleaned target that keeps substantial Cargo output is
found, and a source tree, a lookalike, a linked escape, or a cross-device tree is
declined with a bounded reason.

Every positive case builds its evidence by hand from the byte shapes Cargo and
rustc write, so no toolchain is required, and every repository is real, so Git's
answer is the answer a host would receive.
"""

import os
import sys
import typing as typ

import pytest
from ext4_support import requires_git
from fallback_support import accepted, build_candidate, track_a_descendant
from fallback_support import omission_reason as _omission_reason
from git_repo_support import init_repository, linked_worktree, skip_inside_repository

from rust_cleanup.bounded_reads import DISCARD
from rust_cleanup.discovery import fallback_check, scan_target_dirs
from rust_cleanup.fallback_survey import survey

if typ.TYPE_CHECKING:
    from pathlib import Path


@requires_git
def test_a_partially_cleaned_target_is_discovered(tmp_path: Path) -> None:
    """Missing root metadata and profile names no longer hide real output."""
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(repository, "fingerprint", "metadata")

    assert not (candidate / ".rustc_info.json").exists(), "the fixture is marked"
    assert accepted(repository, candidate), (
        "a partially cleaned target with two families was not offered"
    )
    assert _omission_reason(repository, candidate) is None, (
        "a partially cleaned target with two families was declined"
    )


@requires_git
def test_a_target_whose_root_metadata_was_removed_is_discovered(
    tmp_path: Path,
) -> None:
    """The case the issue names: ``.rustc_info.json`` is gone, output remains."""
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(repository, "incremental", "dep-info")

    assert scan_target_dirs(repository, fallback_check).targets == (candidate,), (
        "output without root metadata was not discovered"
    )


@requires_git
def test_a_nested_rust_extension_target_is_discovered(tmp_path: Path) -> None:
    """A workload's ``rust_extension/target`` is found, not only a top-level one."""
    repository = init_repository(tmp_path / "repo")
    extension = repository / "rust_extension"
    extension.mkdir()
    (extension / "Cargo.toml").write_text("[package]\n", encoding="utf-8")
    candidate = build_candidate(extension, "fingerprint", "incremental")

    assert scan_target_dirs(repository, fallback_check).targets == (candidate,), (
        "a nested extension target was not discovered"
    )


@requires_git
def test_a_hidden_worktree_target_is_discovered(tmp_path: Path) -> None:
    """A linked worktree's top-level target is found through its own repository."""
    repository = init_repository(tmp_path / "repo")
    worktree = linked_worktree(repository, tmp_path / "worktree")
    candidate = build_candidate(worktree, "fingerprint", "metadata")

    assert scan_target_dirs(worktree, fallback_check).targets == (candidate,), (
        "a linked worktree's partially cleaned target was not discovered"
    )


@requires_git
def test_an_ignored_source_tree_is_declined(tmp_path: Path) -> None:
    """A checkout that happened to be ignored is still a checkout."""
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(repository, "fingerprint", "metadata")
    (candidate / "Cargo.toml").write_text("[package]\n", encoding="utf-8")

    assert _omission_reason(repository, candidate) == "source-tree", (
        "an ignored source tree was not declined as a source tree"
    )


@requires_git
def test_a_tracked_descendant_is_declined(tmp_path: Path) -> None:
    """Git ignoring the name does not permit deleting a tracked file."""
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(repository, "fingerprint", "metadata")
    track_a_descendant(repository, candidate)

    assert _omission_reason(repository, candidate) == "fallback-tracked-descendant", (
        "a candidate holding a tracked file was not declined"
    )


@requires_git
def test_a_generic_lookalike_is_declined(tmp_path: Path) -> None:
    """Ordinary names under an ignored ``target`` prove nothing."""
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    for name in ("debug", "release", "build"):
        (candidate / name / "deps").mkdir(parents=True)
    (candidate / "debug" / "deps" / "notes.txt").write_text("x", encoding="utf-8")

    reason = _omission_reason(repository, candidate)

    assert reason == "fallback-insufficient-evidence", (
        "a single family was accepted as enough evidence"
    )


@requires_git
def test_a_nested_repository_is_declined(tmp_path: Path) -> None:
    """A checkout inside the candidate vetoes it however ignored it looks."""
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(repository, "fingerprint", "metadata")
    checkout = candidate / "debug" / "checkout"
    checkout.mkdir()
    (checkout / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")

    assert _omission_reason(repository, candidate) == "fallback-repository", (
        "a nested checkout was not declined as repository metadata"
    )


@requires_git
def test_a_symbolic_link_escape_is_declined(tmp_path: Path) -> None:
    """A link could make deletion remove something outside the candidate."""
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(repository, "fingerprint", "metadata")
    outside = tmp_path / "outside"
    outside.mkdir()
    (candidate / "escape").symlink_to(outside, target_is_directory=True)

    assert _omission_reason(repository, candidate) == "fallback-symlink", (
        "a symbolic link did not veto the candidate"
    )


@requires_git
def test_a_candidate_outside_a_repository_is_declined(tmp_path: Path) -> None:
    """Without Git there is no ownership declaration to rely on."""
    outside = tmp_path / "outside"
    outside.mkdir()
    skip_inside_repository(outside)
    candidate = build_candidate(outside, "fingerprint", "metadata")

    reason = _omission_reason(outside, candidate)

    assert reason == "fallback-not-git-ignored", (
        "a candidate outside any repository was not declined"
    )


@requires_git
def test_an_unreadable_subdirectory_is_declined(tmp_path: Path) -> None:
    """A tree that was not fully seen cannot be offered for deletion."""
    if os.geteuid() == 0:
        pytest.skip("root bypasses directory permission bits")
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(repository, "fingerprint", "metadata")
    locked = candidate / "debug" / "deps" / "locked"
    locked.mkdir()
    locked.chmod(0o000)
    try:
        reason = _omission_reason(repository, candidate)
    finally:
        locked.chmod(0o700)

    assert reason == "fallback-unreadable", "an uninspectable subtree was not declined"


@requires_git
def test_one_family_alone_is_declined(tmp_path: Path) -> None:
    """A single family, however genuine, is below the documented minimum."""
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(repository, "incremental")

    reason = _omission_reason(repository, candidate)

    assert reason == "fallback-insufficient-evidence", (
        "a single family was accepted as enough evidence"
    )


@requires_git
def test_the_base_classifier_still_wins_for_marked_output(tmp_path: Path) -> None:
    """A cache-marked target is accepted by the base rule without a survey."""
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    candidate.mkdir()
    (candidate / "CACHEDIR.TAG").touch()

    scan = scan_target_dirs(repository, fallback_check)

    assert scan.targets == (candidate,), "a marked target was not accepted"
    assert not scan.omissions, "an accepted target was reported as omitted"


@requires_git
def test_a_manifest_deep_inside_a_real_target_is_declined(tmp_path: Path) -> None:
    """The documented cost of the conservative manifest veto.

    Real Cargo trees contain manifests written by ``cargo package`` or trybuild
    fixtures. The fallback declines such a tree rather than special-casing the
    layout, which the users' guide records as a remaining omission. This test
    fixes that behaviour so it cannot drift silently.
    """
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(repository, "fingerprint", "metadata")
    packaged = candidate / "package" / "demo-0.1.0"
    packaged.mkdir(parents=True)
    (packaged / "Cargo.toml").write_text("[package]\n", encoding="utf-8")

    assert _omission_reason(repository, candidate) == "fallback-source-marker", (
        "a manifest deep inside a real target was not declined"
    )


@requires_git
def test_the_survey_reports_every_family_it_found(tmp_path: Path) -> None:
    """The survey reports validated families rather than a bare acceptance."""
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(
        repository, "fingerprint", "metadata", "incremental", "dep-info"
    )

    observation = survey(candidate, notices=DISCARD)

    assert observation.families == {"fingerprint", "rustc-output", "incremental"}, (
        f"the survey reported the wrong families: {sorted(observation.families)}"
    )


def _descend_chain(start: Path, *, extent: int) -> int:
    """Create ``extent`` nested directories below ``start``, one level at a time.

    Building each level relative to the previous one avoids constructing an
    absolute path that exceeds ``PATH_MAX``. A filesystem that refuses a level
    simply bounds the chain shorter than requested.

    Returns
    -------
    int
        How many levels were created before the filesystem refused.
    """
    current = os.open(start, os.O_RDONLY | os.O_DIRECTORY)
    reached = 0
    try:
        for index in range(extent):
            try:
                os.mkdir(f"level{index}", dir_fd=current)
                child = os.open(
                    f"level{index}", os.O_RDONLY | os.O_DIRECTORY, dir_fd=current
                )
            except OSError:
                # A depth or PATH_MAX limit bounds the chain; report how far it
                # got so the caller can skip rather than fail for the wrong
                # reason.
                break
            os.close(current)
            current = child
            reached += 1
    finally:
        os.close(current)
    return reached


@requires_git
def test_a_deep_directory_chain_is_declined_without_raising(
    tmp_path: Path,
) -> None:
    """A deep chain is surveyed without exhausting the interpreter stack.

    Six hundred nested directories exceed the default recursion limit. The walk
    must classify the tree iteratively and, when a level cannot be inspected,
    decline the candidate with a bounded reason rather than raising
    ``RecursionError`` out of the survey. Whether the deepest level is reachable
    depends on ``PATH_MAX`` and the filesystem, so the contract is that the
    survey returns a decision, not that it always accepts.
    """
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(repository, "fingerprint", "metadata")
    limit = sys.getrecursionlimit()
    deep = candidate / "debug"
    reached = _descend_chain(deep, extent=2 * limit)
    if reached <= limit:
        pytest.skip(
            f"PATH_MAX bounded the chain at {reached} levels, below the "
            f"recursion limit of {limit}"
        )

    reason = _omission_reason(repository, candidate)

    assert reason in {None, "fallback-unreadable", "fallback-cross-device"}, (
        f"a deep chain produced an unexpected decision: {reason!r}"
    )
    if reason is None:
        assert accepted(repository, candidate), (
            "an accepted deep candidate was not offered as a target"
        )
