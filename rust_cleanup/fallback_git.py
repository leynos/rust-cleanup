"""Ask Git about a candidate, for the fallback's survey (design §4.1).

The query is an adapter's work: it can run a program a nested repository names,
and it can fail as an operating system call does. This module only asks and
says how asking failed; :mod:`rust_cleanup.fallback` decides over the answer.
"""

import typing as typ

from rust_cleanup.read_notices import error_name

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.git_evidence import GitOwnership


class QueryFailed(typ.NamedTuple):
    """Git could not be asked.

    Attributes
    ----------
    error : str
        The lower-case ``errno`` name, or the exception's where it has none.
    """

    error: str


def ask_git(path: Path, query: GitOwnership) -> str | QueryFailed:
    """Put one question to Git, returning a failure of the call as a value.

    Parameters
    ----------
    path : pathlib.Path
        Candidate being surveyed.
    query : GitOwnership
        The Git query adapter.

    Returns
    -------
    str | QueryFailed
        Git's answer, or how an ``OSError`` or ``RuntimeError`` named itself.
        Any other exception is a fault and is raised.

    Examples
    --------
    >>> from pathlib import Path
    >>> ask_git(Path("t"), lambda _: "ignored")
    'ignored'
    """
    try:
        return query(path)
    except OSError as error:
        return QueryFailed(
            error_name(error.errno) if error.errno else type(error).__name__.lower()
        )
    except RuntimeError as error:
        return QueryFailed(type(error).__name__.lower())
