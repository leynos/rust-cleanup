"""Build real Git repositories for the fallback's ownership contracts.

The fallback's strongest signal is Git's own declaration that a directory is
disposable. Scripting that away would test nothing, so these builders create
real repositories in ``tmp_path`` and let the production adapter query them.
Every repository is created with an explicit identity and auto-gc disabled, so
the suite never depends on the host's global Git configuration.
"""

import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - building Git fixtures is the purpose.
from pathlib import Path

from rust_cleanup.git_evidence import git_environment

# A fixed identity, so a host without a global Git identity is unaffected.
_IDENTITY = (
    "-c",
    "user.email=fallback@example.invalid",
    "-c",
    "user.name=Fallback Test",
)

_GIT_ENVIRONMENT = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_TERMINAL_PROMPT": "0",
    "LC_ALL": "C",
}

# The adapter owns the set of variables that redirect Git's repository
# discovery; reusing it keeps the fixtures answering about the repository they
# create, not one the caller's environment names.


def git(repository: Path, *arguments: str) -> str:
    """Run one Git command inside ``repository`` and return its output.

    Parameters
    ----------
    repository : pathlib.Path
        Working tree the command runs in.
    *arguments : str
        Git sub-arguments, without the leading ``git``.

    Returns
    -------
    str
        Standard output, decoded as UTF-8. A Git that exits non-zero raises
        ``CalledProcessError`` from ``check=True``, so a broken fixture fails
        loudly instead of being silently ignored.

    Raises
    ------
    FileNotFoundError
        If the host has no Git, before anything runs.
    """
    executable = shutil.which("git")
    if executable is None:
        message = "git is required for these fixtures"
        raise FileNotFoundError(message)
    completed = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed absolute argv.
        [executable, *_IDENTITY, *arguments],
        cwd=repository,
        env={**_environment(), "GIT_OPTIONAL_LOCKS": "0"},
        capture_output=True,
        check=True,
        text=True,
    )
    return completed.stdout


def _environment() -> dict[str, str]:
    """Return a Git environment isolated from the host's global configuration.

    The production adapter already strips the redirection variables, so the
    fixture extends its environment with the extra isolation the fixtures need
    rather than repeating the strip.

    Returns
    -------
    dict[str, str]
        The adapter's environment with home-level Git configuration disabled.
    """
    return {**git_environment(), **_GIT_ENVIRONMENT}


def init_repository(root: Path, *, ignore: str = "target/\n") -> Path:
    r"""Create a repository whose ``.gitignore`` ignores ``target/``.

    Parameters
    ----------
    root : pathlib.Path
        Directory the repository is created in, which must be empty.
    ignore : str, default="target/\\n"
        Content written to ``.gitignore`` and committed.

    Returns
    -------
    Path
        The repository root.
    """
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "--quiet", "--initial-branch=main", ".")
    (root / ".gitignore").write_text(ignore, encoding="utf-8")
    git(root, "add", ".gitignore")
    git(root, "commit", "--quiet", "-m", "Initial commit")
    return root


def linked_worktree(
    repository: Path, worktree: Path, *, branch: str = "linked"
) -> Path:
    """Add a linked worktree of ``repository`` beside it.

    Parameters
    ----------
    repository : pathlib.Path
        Repository the worktree is added to.
    worktree : pathlib.Path
        Directory the linked worktree occupies.
    branch : str, default="linked"
        Branch created for the worktree.

    Returns
    -------
    Path
        The linked worktree root.
    """
    git(
        repository,
        "worktree",
        "add",
        "--quiet",
        "-b",
        branch,
        str(worktree),
    )
    return worktree


def track(repository: Path, relative: str) -> None:
    """Force-add a path a repository would otherwise ignore, and commit it.

    Parameters
    ----------
    repository : pathlib.Path
        Repository to add the path to.
    relative : str
        Repository-relative path to track.
    """
    git(repository, "add", "--force", "--", relative)
    git(repository, "commit", "--quiet", "-m", f"Track {relative}")


def nested_repository(root: Path) -> Path:
    """Create a repository inside another repository's tree.

    Returns
    -------
    Path
        The nested repository root.
    """
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "--quiet", "--initial-branch=main", ".")
    return root


def enclosing_repository(path: Path) -> Path | None:
    """Return the working-tree root enclosing ``path`` from a raw Git query.

    The production adapter strips ``GIT_CEILING_DIRECTORIES``, so this probe
    runs Git itself with a ceiling at the path's own parent to avoid walking
    above it. It lets a test that asserts "outside any repository" skip when
    the temporary directory happens to sit inside a checkout, rather than fail
    for a reason unrelated to the adapter.

    Parameters
    ----------
    path : Path
        Directory whose enclosing repository is checked.

    Returns
    -------
    Path | None
        The enclosing working-tree root, or ``None`` when there is none.
    """
    executable = shutil.which("git")
    if executable is None:
        return None
    environment = {**os.environ, "GIT_CEILING_DIRECTORIES": str(path.parent)}
    completed = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed absolute argv.
        [executable, "rev-parse", "--show-toplevel"],
        cwd=path,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=20,
        check=False,
    )
    if completed.returncode != 0:
        return None
    return Path(completed.stdout.decode().strip())


def skip_inside_repository(path: Path) -> None:
    """Skip the calling test when ``path`` sits inside a checkout.

    A test that asserts a directory is outside any repository is meaningless
    when the temporary directory descends from a checkout, so it skips there
    instead of failing for a reason unrelated to the adapter.

    Parameters
    ----------
    path : Path
        Directory the test treats as repository-free.
    """
    import pytest  # only this guard needs the skip marker.

    if enclosing_repository(path) is not None:
        pytest.skip("the temporary directory sits inside a repository")
