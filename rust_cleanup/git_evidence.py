"""Ask Git whether a candidate is disposable build output.

The fallback's strongest signal is not content but ownership: a repository that
ignores a directory and tracks nothing inside it has already declared the
directory disposable. That declaration survives a partial cleanup, because it
comes from ``.gitignore`` rather than from Cargo's metadata.

Resolution uses the working tree's own view, so a linked worktree reports its
own root rather than the main checkout's, and a candidate outside any
repository is reported as absent rather than guessed. Three queries answer the
question:

``git rev-parse --show-toplevel``
    Which repository encloses the candidate.
``git check-ignore``
    Whether that repository ignores the candidate.
``git ls-files``
    Whether any tracked file lies beneath it.

An absent Git, an unusable repository, a timeout, or a failed query all report
:data:`rust_cleanup.fallback.GIT_ABSENT`. Declining a candidate is the safe
direction; inventing an answer is not.
"""

import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - querying Git is the purpose.
import typing as typ
from pathlib import Path

from rust_cleanup.fallback import GIT_ABSENT, GIT_IGNORED, GIT_OWNED

# Git is queried, never modified, so it needs no interactive input and no index
# refresh. A short timeout keeps an unreachable hook or a network filesystem
# from stalling a sweep.
_TIMEOUT_SECONDS = 20

# Variables Git uses to redirect repository discovery. A caller's environment
# must not point the query at a different repository than the one enclosing the
# candidate.
REDIRECTING_VARIABLES = frozenset({
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_CEILING_DIRECTORIES",
    "GIT_COMMON_DIR",
    "GIT_DIR",
    "GIT_DISCOVERY_ACROSS_FILESYSTEM",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_WORK_TREE",
    # Git config injected through the environment: an inherited override such as
    # ``core.worktree`` or ``safe.directory`` would change what the query sees.
    "GIT_CONFIG_PARAMETERS",
})


class GitOwnership(typ.Protocol):
    """Report how Git regards one candidate directory."""

    def __call__(self, path: Path, /) -> str:
        """Return Git's view of ``path``.

        Parameters
        ----------
        path : pathlib.Path
            Directory considered for reclamation.

        Returns
        -------
        str
            :data:`rust_cleanup.fallback.GIT_IGNORED` when the enclosing
            repository ignores the directory and tracks nothing beneath it,
            :data:`rust_cleanup.fallback.GIT_OWNED` when it is tracked or holds
            a tracked file, and :data:`rust_cleanup.fallback.GIT_ABSENT`
            otherwise.
        """


def git_environment() -> dict[str, str]:
    """Return an environment that queries the repository enclosing the path.

    Returns
    -------
    dict[str, str]
        The process environment without Git's repository-redirection
        variables, with terminal prompting and optional locking disabled.
    """
    environment = {
        name: value
        for name, value in os.environ.items()
        if name not in REDIRECTING_VARIABLES
    }
    environment["GIT_OPTIONAL_LOCKS"] = "0"
    environment["GIT_TERMINAL_PROMPT"] = "0"
    environment["LC_ALL"] = "C"
    # ``check-ignore`` and ``ls-files`` read the index, which can invoke a
    # repository-configured ``core.fsmonitor`` program as the cleanup user.
    # Disabling it keeps an evidence query from running a program defined in
    # the very repository it is judging.
    # Disable FSMonitor without discarding any config the caller already
    # injected through these variables: append our entry after any existing
    # ones instead of overwriting the count.
    existing = _existing_config_count(environment)
    environment["GIT_CONFIG_COUNT"] = str(existing + 1)
    environment[f"GIT_CONFIG_KEY_{existing}"] = "core.fsmonitor"
    environment[f"GIT_CONFIG_VALUE_{existing}"] = "false"
    return environment


def _existing_config_count(environment: dict[str, str]) -> int:
    """Return how many ``GIT_CONFIG_COUNT`` entries the caller already set.

    Returns
    -------
    int
        The existing count, or ``0`` when it is absent or not a non-negative
        integer.
    """
    raw = environment.get("GIT_CONFIG_COUNT", "0")
    try:
        count = int(raw)
    except ValueError:
        return 0
    return max(count, 0)


def git_executable() -> str | None:
    """Return the absolute path of the Git executable, or ``None``.

    Resolving the path once, rather than letting the kernel search ``PATH``,
    makes an absent Git an explicit answer and keeps the executed binary a
    fixed absolute path.

    Returns
    -------
    str | None
        Git's absolute path, or ``None`` when Git is not installed.

    Examples
    --------
    >>> git_executable() is None or git_executable().endswith("git")
    True
    """
    found = shutil.which("git")
    if found is None:
        return None
    # ``which`` can return a relative path when PATH holds a relative or empty
    # entry; `_invoke` runs it with `cwd=directory`, so make it absolute first.
    return str(Path(found).resolve())


def _invoke(
    arguments: list[str], *, directory: Path
) -> subprocess.CompletedProcess[bytes] | None:
    """Run one Git query, or report that Git could not be asked.

    Parameters
    ----------
    arguments : list[str]
        Git sub-arguments, without the leading ``git``.
    directory : pathlib.Path
        Working directory for the query.

    Returns
    -------
    subprocess.CompletedProcess[bytes] | None
        The completed invocation, or ``None`` when Git is absent or did not
        answer. A non-zero exit is returned rather than raised, because the
        caller interprets it.
    """
    executable = git_executable()
    if executable is None:
        return None
    try:
        return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed absolute argv.
            [executable, *arguments],
            cwd=directory,
            env=git_environment(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=_TIMEOUT_SECONDS,
            check=False,
        )
    except OSError, subprocess.SubprocessError:
        return None


def _run(arguments: list[str], *, directory: Path, limit: int) -> bytes | None:
    """Run one Git query and return its standard output.

    Parameters
    ----------
    arguments : list[str]
        Git sub-arguments, without the leading ``git``.
    directory : pathlib.Path
        Working directory for the query.
    limit : int
        Maximum bytes of standard output retained.

    Returns
    -------
    bytes | None
        The output when Git exited successfully, otherwise ``None``. Failure,
        absence, and timeout are all reported the same way, because each means
        the question was not answered.
    """
    completed = _invoke(arguments, directory=directory)
    if completed is None or completed.returncode != 0:
        return None
    return completed.stdout[:limit]


def _is_ignored(repository: Path, path: Path) -> bool | None:
    """Report whether ``repository`` ignores ``path``.

    Returns
    -------
    bool | None
        ``True`` when Git reports the path ignored, ``False`` when Git reports
        it not ignored, and ``None`` when Git could not answer. Exit status 1
        is Git's "not ignored"; any other failure means the question went
        unanswered, which the caller reports as ``absent`` rather than as
        ownership.
    """
    completed = _invoke(
        ["check-ignore", "--quiet", "--", str(path)], directory=repository
    )
    if completed is None:
        return None
    if completed.returncode == 0:
        return True
    if completed.returncode == 1:
        return False
    return None


def _has_tracked_descendant(repository: Path, path: Path) -> bool:
    """Report whether ``repository`` tracks any file beneath ``path``.

    Returns
    -------
    bool
        Whether at least one tracked entry lies beneath ``path``. A query that
        could not run reports ``True``, because an unanswered question must not
        be read as "nothing is tracked". A Git that cannot be started or does
        not answer is reported the same way.
    """
    completed = _invoke(
        ["--literal-pathspecs", "ls-files", "-z", "--", str(path)],
        directory=repository,
    )
    if completed is None or completed.returncode != 0:
        return True
    return bool(completed.stdout)


def git_ownership(path: Path) -> str:
    """Return Git's view of one candidate directory.

    A candidate is :data:`rust_cleanup.fallback.GIT_IGNORED` only when a
    repository encloses it, ignores it, and tracks nothing beneath it.

    Parameters
    ----------
    path : pathlib.Path
        Directory considered for reclamation.

    Returns
    -------
    str
        Git's view of ``path``.

    Examples
    --------
    >>> git_ownership(Path("/nonexistent/candidate"))
    'absent'
    """
    # Resolve the candidate to an absolute path once, so every query below
    # names the same directory regardless of the process working directory.
    try:
        candidate = path.resolve(strict=False)
    except OSError, RuntimeError:
        return GIT_ABSENT
    repository = repository_root(candidate)
    if repository is None:
        return GIT_ABSENT
    ignored = _is_ignored(repository, candidate)
    if ignored is None:
        return GIT_ABSENT
    if not ignored:
        return GIT_OWNED
    if _has_tracked_descendant(repository, candidate):
        return GIT_OWNED
    return GIT_IGNORED


def repository_root(path: Path) -> Path | None:
    """Return the working-tree root of the repository enclosing ``path``.

    A linked worktree reports its own root, not the main checkout's, because
    the query runs inside the worktree. A candidate outside any repository, or
    a host where Git cannot be asked, reports ``None``.

    Parameters
    ----------
    path : pathlib.Path
        Directory inside a repository.

    Returns
    -------
    pathlib.Path | None
        The enclosing working-tree root, or ``None`` when Git cannot answer.

    Examples
    --------
    >>> repository_root(Path("/nonexistent/candidate")) is None
    True
    """
    output = _run(["rev-parse", "--show-toplevel"], directory=path, limit=1 << 16)
    if not output:
        return None
    # Git terminates the path with one newline; strip only that, so a worktree
    # whose name ends in a space keeps it. ``fsdecode`` matches how the path is
    # stored rather than assuming UTF-8.
    return Path(os.fsdecode(output.removesuffix(b"\n")))
