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
from rust_cleanup.read_notices import error_name

if typ.TYPE_CHECKING:
    import collections.abc as cabc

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
        # Strip Git config injected through the environment as well as the
        # repository-redirection variables: an inherited ``core.worktree`` or
        # index setting would change what the ownership query sees. The sweep
        # reapplies only the config it needs (FSMonitor off) below.
        if name not in REDIRECTING_VARIABLES and not _is_git_config_variable(name)
    }
    environment["GIT_OPTIONAL_LOCKS"] = "0"
    environment["GIT_TERMINAL_PROMPT"] = "0"
    environment["LC_ALL"] = "C"
    # ``check-ignore`` and ``ls-files`` read the index, which can invoke a
    # repository-configured ``core.fsmonitor`` program as the cleanup user.
    # Disabling it keeps an evidence query from running a program defined in
    # the very repository it is judging.
    # Re-inject only what the query needs: FSMonitor off, so an evidence query
    # does not run a program the repository defines, and any inherited
    # ``safe.directory`` entries, so a container's ownership exemption still
    # applies. Every other inherited setting is dropped, because a
    # ``core.worktree`` or index override could change what is tracked.
    forwarded = _safe_directories(dict(os.environ))
    entries = [*forwarded, ("core.fsmonitor", "false")]
    environment["GIT_CONFIG_COUNT"] = str(len(entries))
    for index, (key, value) in enumerate(entries):
        environment[f"GIT_CONFIG_KEY_{index}"] = key
        environment[f"GIT_CONFIG_VALUE_{index}"] = value
    return environment


def _safe_directories(environment: dict[str, str]) -> list[tuple[str, str]]:
    """Return the inherited ``safe.directory`` entries to forward.

    Git's ownership exemption is the one inherited setting an evidence query
    still needs, so a container or CI host that marks its checkout safe keeps
    working. Every other inherited setting is dropped.

    Returns
    -------
    list[tuple[str, str]]
        ``(safe.directory, path)`` pairs in the order they were supplied.
    """
    try:
        count = int(environment.get("GIT_CONFIG_COUNT", "0"))
    except ValueError:
        return []
    forwarded: list[tuple[str, str]] = []
    for index in range(max(count, 0)):
        key = environment.get(f"GIT_CONFIG_KEY_{index}", "")
        if key == "safe.directory":
            forwarded.append((key, environment.get(f"GIT_CONFIG_VALUE_{index}", "")))
    return forwarded


def _is_git_config_variable(name: str) -> bool:
    """Report whether ``name`` is a ``GIT_CONFIG_*`` injection variable.

    Returns
    -------
    bool
        Whether the variable carries config into Git through the environment.
    """
    return name == "GIT_CONFIG_COUNT" or name.startswith((
        "GIT_CONFIG_KEY_",
        "GIT_CONFIG_VALUE_",
    ))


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


# Told why Git gave no answer, as a stable lower-case name.
type Unanswered = cabc.Callable[[str], object] | None


def _report(unanswered: Unanswered, error: str) -> None:
    """Pass the reason to a caller that asked for it."""
    if unanswered is not None:
        unanswered(error)


def _invoke(
    arguments: list[str], *, directory: Path, unanswered: Unanswered = None
) -> subprocess.CompletedProcess[bytes] | None:
    """Run one Git query, or report that Git could not be asked.

    Parameters
    ----------
    arguments : list[str]
        Git sub-arguments, without the leading ``git``.
    directory : pathlib.Path
        Working directory for the query.
    unanswered : Unanswered, default=None
        Told why, when Git could not be asked.

    Returns
    -------
    subprocess.CompletedProcess[bytes] | None
        The completed invocation, or ``None`` when Git is absent or did not
        answer. A non-zero exit is returned rather than raised, because the
        caller interprets it.
    """
    executable = git_executable()
    if executable is None:
        _report(unanswered, "no_git")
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
    except subprocess.TimeoutExpired:
        _report(unanswered, "timeout")
    except OSError as error:
        _report(unanswered, error_name(error.errno))
    except subprocess.SubprocessError as error:
        _report(unanswered, type(error).__name__.lower())
    return None


def _run(
    arguments: list[str], *, directory: Path, limit: int, unanswered: Unanswered
) -> bytes | None:
    """Run one Git query and return its standard output.

    Parameters
    ----------
    arguments : list[str]
        Git sub-arguments, without the leading ``git``.
    directory : pathlib.Path
        Working directory for the query.
    limit : int
        Maximum bytes of standard output retained.
    unanswered : Unanswered
        As for :func:`_invoke`. A failing status is not reported here: outside
        a repository that is Git's answer.

    Returns
    -------
    bytes | None
        The output when Git exited successfully, otherwise ``None``. Failure,
        absence, and timeout are all reported the same way, because each means
        the question was not answered.
    """
    completed = _invoke(arguments, directory=directory, unanswered=unanswered)
    if completed is None or completed.returncode != 0:
        return None
    return completed.stdout[:limit]


def _is_ignored(repository: Path, path: Path, unanswered: Unanswered) -> bool | None:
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
        ["check-ignore", "--quiet", "--", str(path)],
        directory=repository,
        unanswered=unanswered,
    )
    if completed is None:
        return None
    if completed.returncode == 0:
        return True
    if completed.returncode == 1:
        return False
    _report(unanswered, "exit_status")
    return None


def _has_tracked_descendant(
    repository: Path, path: Path, unanswered: Unanswered
) -> bool:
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
        unanswered=unanswered,
    )
    if completed is None:
        return True
    if completed.returncode != 0:
        _report(unanswered, "exit_status")
        return True
    return bool(completed.stdout)


def git_ownership(path: Path, *, unanswered: Unanswered = None) -> str:
    """Return Git's view of one candidate directory.

    A candidate is :data:`rust_cleanup.fallback.GIT_IGNORED` only when a
    repository encloses it, ignores it, and tracks nothing beneath it.

    Parameters
    ----------
    path : pathlib.Path
        Directory considered for reclamation.
    unanswered : Unanswered, default=None
        Told why, when a question got no answer. The view is the same with or
        without it.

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
    repository = repository_root(candidate, unanswered=unanswered)
    if repository is None:
        return GIT_ABSENT
    ignored = _is_ignored(repository, candidate, unanswered)
    if ignored is None:
        return GIT_ABSENT
    if not ignored:
        return GIT_OWNED
    if _has_tracked_descendant(repository, candidate, unanswered):
        return GIT_OWNED
    return GIT_IGNORED


def repository_root(path: Path, *, unanswered: Unanswered = None) -> Path | None:
    """Return the working-tree root of the repository enclosing ``path``.

    A linked worktree reports its own root, not the main checkout's, because
    the query runs inside the worktree. A candidate outside any repository, or
    a host where Git cannot be asked, reports ``None``.

    Parameters
    ----------
    path : pathlib.Path
        Directory inside a repository.
    unanswered : Unanswered, default=None
        Told why, when Git could not be asked.

    Returns
    -------
    pathlib.Path | None
        The enclosing working-tree root, or ``None`` when Git cannot answer.

    Examples
    --------
    >>> repository_root(Path("/nonexistent/candidate")) is None
    True
    """
    output = _run(
        ["rev-parse", "--show-toplevel"],
        directory=path,
        limit=1 << 16,
        unanswered=unanswered,
    )
    if not output:
        return None
    # Git terminates the path with one newline; strip only that, so a worktree
    # whose name ends in a space keeps it. ``fsdecode`` matches how the path is
    # stored rather than assuming UTF-8.
    return Path(os.fsdecode(output.removesuffix(b"\n")))
