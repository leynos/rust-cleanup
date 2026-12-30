"""Ask Git about a candidate, for the fallback's survey (design §4.1).

The query is an adapter's work: it can run a program a nested repository names,
and it can fail as an operating system call does. :mod:`rust_cleanup.fallback`
decides over the answer.
"""

import typing as typ

from rust_cleanup.fallback import GIT_ABSENT, GIT_IGNORED, GIT_OWNED, needs_git

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.git_evidence import GitOwnership


def git_view(path: Path, *, vetoed: bool, units: int, query: GitOwnership) -> str:
    """Ask Git only if it matters: the query can run a nested repository's program.

    Parameters
    ----------
    path : pathlib.Path
        Candidate being surveyed.
    vetoed : bool
        Whether a veto already declines it.
    units : int
        The validated families and matched records found.
    query : GitOwnership
        The Git query adapter.

    Returns
    -------
    str
        Git's view when it can affect the verdict, otherwise ``absent``. A
        query that raises ``OSError`` or ``RuntimeError`` also gives
        ``absent``.

    Examples
    --------
    >>> git_view(Path("t"), vetoed=True, units=2, query=lambda _: "ignored")
    'absent'
    """
    if not needs_git(vetoed=vetoed, evidence_units=units):
        return GIT_ABSENT
    try:
        answer = query(path)
    except OSError, RuntimeError:
        return GIT_ABSENT
    return answer if answer in {GIT_IGNORED, GIT_OWNED} else GIT_ABSENT
