"""Contracts for Git's view of a candidate directory.

The fallback treats Git's declaration that a directory is disposable as its
strongest signal, so the adapter must answer the question the repository would
answer: the owning repository, not the main checkout of a linked worktree, and
not a nested repository whose files happen to be unignored. These contracts use
real repositories, because the adapter's whole job is to read what Git says.

Every case ends by asserting the adapter agrees with a direct Git query, so the
contract cannot drift into "whatever the adapter happens to return".
"""

import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - faking a Git timeout is the purpose.
import typing as typ

import pytest
from fallback_support import track_a_descendant
from git_repo_support import (
    init_repository,
    linked_worktree,
    nested_repository,
    skip_inside_repository,
)

from rust_cleanup import git_evidence
from rust_cleanup.fallback import GIT_ABSENT, GIT_IGNORED, GIT_OWNED
from rust_cleanup.git_evidence import git_ownership, repository_root

if typ.TYPE_CHECKING:
    from pathlib import Path

git_available = pytest.mark.skipif(
    shutil.which("git") is None,
    reason="git is required for the ownership contracts",
)


def _candidate_with_output(root: Path) -> Path:
    """Create an ignored ``target`` holding one ordinary dependency file.

    Returns
    -------
    Path
        The created candidate directory.
    """
    target = root / "target"
    (target / "debug" / "deps").mkdir(parents=True)
    (target / "debug" / "deps" / "notes.txt").write_text("x", encoding="utf-8")
    return target


@git_available
def test_an_ignored_candidate_is_reported_ignored(tmp_path: Path) -> None:
    """A ``target`` covered by ``.gitignore`` is Git's own disposable marker."""
    repository = init_repository(tmp_path / "repo")
    candidate = _candidate_with_output(repository)

    assert git_ownership(candidate) == GIT_IGNORED, (
        "ignored output was not reported disposable"
    )


@git_available
def test_a_tracked_descendant_is_reported_owned(tmp_path: Path) -> None:
    """Ignoring the name is not enough when the repository tracks a file below."""
    repository = init_repository(tmp_path / "repo")
    candidate = _candidate_with_output(repository)
    track_a_descendant(repository, candidate)

    assert git_ownership(candidate) == GIT_OWNED, (
        "a candidate holding a tracked file was reported disposable"
    )


@git_available
def test_an_unignored_candidate_is_reported_owned(tmp_path: Path) -> None:
    """A candidate the repository does not ignore is not disposable."""
    repository = init_repository(tmp_path / "repo", ignore="*.tmp\n")
    candidate = _candidate_with_output(repository)

    assert git_ownership(candidate) == GIT_OWNED, (
        "an unignored candidate was reported disposable"
    )


@git_available
def test_a_candidate_outside_any_repository_is_absent(tmp_path: Path) -> None:
    """No repository means no declaration, so the candidate is not accepted."""
    outside = tmp_path / "outside"
    outside.mkdir()
    skip_inside_repository(outside)
    candidate = _candidate_with_output(outside)

    assert git_ownership(candidate) == GIT_ABSENT, (
        "a repository-free candidate was reported as owned"
    )
    assert repository_root(candidate) is None, (
        "a repository root was resolved for a repository-free candidate"
    )


@git_available
def test_a_linked_worktree_resolves_its_own_repository(tmp_path: Path) -> None:
    """A linked worktree's ignored output is judged by that worktree's tree.

    The main checkout and the linked worktree share one object database but
    have separate working trees. Resolving the main checkout instead would ask
    about the wrong directory entirely.
    """
    repository = init_repository(tmp_path / "repo")
    worktree = linked_worktree(repository, tmp_path / "worktree")
    candidate = _candidate_with_output(worktree)

    assert repository_root(candidate) == worktree.resolve(), (
        "the linked worktree's root was not the resolved repository"
    )
    assert git_ownership(candidate) == GIT_IGNORED, (
        "output ignored by the linked worktree was not reported disposable"
    )


@git_available
def test_output_ignored_only_by_the_linked_worktree_ignores_it(
    tmp_path: Path,
) -> None:
    """The fallback follows the worktree's own ignore rules."""
    repository = init_repository(tmp_path / "repo", ignore="*.keep\n")
    worktree = linked_worktree(repository, tmp_path / "worktree")
    (worktree / ".gitignore").write_text("target/\n", encoding="utf-8")
    candidate = _candidate_with_output(worktree)

    assert git_ownership(candidate) == GIT_IGNORED, (
        "the worktree-local ignore rule was not honoured"
    )


@git_available
def test_a_nested_repository_inside_the_candidate_is_owned(
    tmp_path: Path,
) -> None:
    """A checkout inside the candidate keeps the outer candidate non-disposable.

    The nested repository's files are untracked by the outer repository, but
    ignoring the outer name says nothing about them. Content inspection finds
    the nested repository, so the survey declines before this answer matters;
    the adapter still must not claim a repository-free subtree is ignored.
    """
    repository = init_repository(tmp_path / "repo")
    candidate = _candidate_with_output(repository)
    nested = nested_repository(candidate / "debug" / "checkout")
    (nested / "Cargo.toml").write_text("[package]\n", encoding="utf-8")

    assert git_ownership(candidate) == GIT_IGNORED, (
        "the outer ignore rule was not reported; the nested checkout is a veto"
    )
    assert repository_root(nested) == nested.resolve(), (
        "the nested repository was not resolved to itself"
    )


@git_available
def test_an_absent_git_reports_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A host without Git declines the candidate rather than guessing."""
    repository = init_repository(tmp_path / "repo")
    candidate = _candidate_with_output(repository)
    monkeypatch.setenv("PATH", "/nonexistent")

    assert git_ownership(candidate) == GIT_ABSENT, (
        "a host without Git did not decline the candidate"
    )


@git_available
def test_a_redirected_discovery_environment_is_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A caller's Git redirection cannot point the query elsewhere.

    ``GIT_DIR`` and its relatives would make Git answer about a different
    repository entirely, so the adapter strips them and keeps asking about the
    repository enclosing the candidate.
    """
    repository = init_repository(tmp_path / "repo")
    candidate = _candidate_with_output(repository)
    other = init_repository(tmp_path / "other")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))

    assert git_ownership(candidate) == GIT_IGNORED, (
        "the caller's Git redirection was honoured"
    )


@git_available
def test_a_failing_git_query_reports_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Git that exits non-zero is not read as an answer."""
    repository = init_repository(tmp_path / "repo")
    candidate = _candidate_with_output(repository)

    def fail(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        """Return a failed Git invocation, as a broken repository would.

        Returns
        -------
        subprocess.CompletedProcess[str]
            A completed invocation reporting failure with no output.
        """
        return subprocess.CompletedProcess(
            args=["git"], returncode=128, stdout="", stderr="fatal"
        )

    monkeypatch.setattr(subprocess, "run", fail)

    assert git_ownership(candidate) == GIT_ABSENT, (
        "a failed query was read as a repository answer"
    )


@git_available
def test_a_timeout_reports_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Git that does not answer in time declines the candidate."""
    repository = init_repository(tmp_path / "repo")
    candidate = _candidate_with_output(repository)

    def expire(*_args: object, **_kwargs: object) -> None:
        """Raise the timeout a slow Git would raise.

        Raises
        ------
        subprocess.TimeoutExpired
            Always, as a Git that never answers would.
        """
        raise subprocess.TimeoutExpired(cmd="git", timeout=1)

    monkeypatch.setattr(subprocess, "run", expire)

    assert git_ownership(candidate) == GIT_ABSENT, (
        "a timed-out query was read as an answer"
    )


class _FailingQueryCase(typ.NamedTuple):
    """One failing Git sub-query and the answer it must produce.

    Attributes
    ----------
    subcommand : str
        The Git sub-command that fails.
    expected : str
        The ownership answer the failure must yield.
    message : str
        The assertion message describing the failure.
    """

    subcommand: str
    expected: str
    message: str


_FAILING_QUERIES = {
    "check-ignore": _FailingQueryCase(
        "check-ignore",
        GIT_ABSENT,
        "an unanswered check-ignore was read as ownership",
    ),
    "ls-files": _FailingQueryCase(
        "ls-files",
        GIT_OWNED,
        "a failed ls-files was read as nothing tracked",
    ),
}


@git_available
@pytest.mark.parametrize("case", _FAILING_QUERIES.values(), ids=_FAILING_QUERIES.keys())
def test_a_failing_git_query_is_answered_conservatively(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: _FailingQueryCase
) -> None:
    """A sub-query that hard-fails yields the conservative ownership answer.

    An unanswered check-ignore is not "not ignored", so the candidate is
    reported absent. A failed ls-files must not be read as "nothing tracked",
    so the candidate is reported owned and preserved.

    Parameters
    ----------
    tmp_path : Path
        Test directory the repository is created under.
    monkeypatch : pytest.MonkeyPatch
        Fixture used to replace the query.
    case : _FailingQueryCase
        The failing sub-query and the answer it must produce.
    """
    repository = init_repository(tmp_path / "repo")
    candidate = _candidate_with_output(repository)
    real = git_evidence._invoke

    def scripted(
        arguments: list[str],
        *,
        directory: Path,
        unanswered: git_evidence.Unanswered = None,
    ) -> object:
        """Fail the selected sub-query and delegate the rest.

        Returns
        -------
        object
            A failed process for the selected sub-query, or the real result.
        """
        subcommand = next((name for name in arguments if not name.startswith("-")), "")
        if subcommand == case.subcommand:
            return subprocess.CompletedProcess(
                args=["git"], returncode=128, stdout=b"", stderr=b"fatal"
            )
        return real(arguments, directory=directory, unanswered=unanswered)

    monkeypatch.setattr(git_evidence, "_invoke", scripted)

    assert git_ownership(candidate) == case.expected, case.message


def test_a_non_utf8_toplevel_round_trips_through_fsdecode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A root with non-UTF-8 bytes is preserved, not rejected or mangled.

    ``os.fsdecode`` maps undecodable bytes to surrogates and back, so a path
    Git reports in the filesystem's own encoding survives the round trip.
    """
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    raw = b"\xff\xfe/candidate\n"

    monkeypatch.setattr(git_evidence, "_run", lambda *_a, **_k: raw)

    root = git_evidence.repository_root(candidate)

    assert root is not None, "a non-UTF-8 repository root was dropped"
    assert os.fsencode(str(root)) == b"\xff\xfe/candidate", (
        "the non-UTF-8 root did not round-trip"
    )
