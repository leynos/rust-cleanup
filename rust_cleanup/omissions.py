"""Candidates discovery declines, including those it finds only as links.

:mod:`rust_cleanup.discovery` re-exports these names, which callers import from
there; they sit here so the walk and what it reports stay readable apart.
"""

import dataclasses
import stat
import typing as typ

from rust_cleanup import cargo_layout

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

# Cargo's conventional output directory name.
TARGET_DIR = "target"


@dataclasses.dataclass(frozen=True, slots=True)
class Omission:
    """One candidate directory the scan declined, and why.

    Attributes
    ----------
    path : pathlib.Path
        The directory that was considered.
    reason : str
        One of ``unmarked-no-evidence``, ``lookalike``, ``symlink``,
        ``source-tree``, ``mount-point``, ``mount-unknown``, or a ``fallback-*``
        token.
    """

    path: Path
    reason: str


@dataclasses.dataclass(frozen=True, slots=True)
class LinkedCandidates:
    """What looking at the links among some subdirectories found.

    Attributes
    ----------
    omissions : tuple[Omission, ...]
        One ``symlink`` omission for each linked candidate.
    errors : tuple[OSError, ...]
        The errors of the names and destinations that could not be inspected.
        They belong in the scan's failures: a link that could not be read is an
        open question about the tree, not a decision to leave it alone.
    unasked : frozenset[str]
        Names that could not be asked what they are. Their errors are among
        ``errors``, so a walk must not meet them again.
    """

    omissions: tuple[Omission, ...] = ()
    errors: tuple[OSError, ...] = ()
    unasked: frozenset[str] = frozenset()


def linked_candidates(here: Path, dirs: cabc.Sequence[str]) -> LinkedCandidates:
    """Report symbolic links that name build output, without following them.

    A link is never traversed, so it can neither widen the deletion boundary
    nor hide the fact that output exists outside the root. Inspection looks at
    the destination only to decide whether the omission is worth reporting.

    Parameters
    ----------
    here : pathlib.Path
        Directory being walked.
    dirs : collections.abc.Sequence[str]
        Names of its subdirectories, links among them. It is only read.

    Returns
    -------
    LinkedCandidates
        The omissions, the errors met and the names that could not be asked.

    Examples
    --------
    >>> from pathlib import Path
    >>> linked_candidates(Path("/nonexistent"), []).omissions
    ()
    """
    found: list[Omission] = []
    errors: list[OSError] = []
    unasked: set[str] = set()
    for dirname in dirs:
        link = here / dirname
        try:
            linked = stat.S_ISLNK(link.lstat().st_mode)
        except OSError as error:
            errors.append(error)
            unasked.add(dirname)
            continue
        if not linked:
            continue
        try:
            names_output = dirname == TARGET_DIR or cargo_layout.holds_rustc_info(link)
        except OSError as error:
            errors.append(error)
            continue
        if names_output:
            found.append(Omission(link, cargo_layout.OMIT_SYMLINK))
    return LinkedCandidates(tuple(found), tuple(errors), frozenset(unasked))
