"""Candidates discovery declines, including those it finds only as links.

:mod:`rust_cleanup.discovery` re-exports these names, which callers import from
there; they sit here so the walk and what it reports stay readable apart.
"""

import dataclasses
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


def linked_candidates(
    here: Path, dirs: list[str], record: cabc.Callable[[OSError], None]
) -> list[Omission]:
    """Report symbolic links that name build output, without following them.

    A link is never traversed, so it can neither widen the deletion boundary
    nor hide the fact that output exists outside the root. Inspection looks at
    the destination only to decide whether the omission is worth reporting.

    Parameters
    ----------
    here : pathlib.Path
        Directory being walked.
    dirs : list[str]
        Names of its subdirectories, links among them.
    record : collections.abc.Callable[[OSError], None]
        Receives the error of each link whose destination could not be
        inspected. It belongs in the scan's failures: a link that could not be
        read is an open question about the tree, not a decision to leave it
        alone.

    Returns
    -------
    list[Omission]
        One ``symlink`` omission for each linked candidate.
    """
    found: list[Omission] = []
    for dirname in dirs:
        link = here / dirname
        if not link.is_symlink():
            continue
        if dirname == TARGET_DIR:
            found.append(Omission(link, cargo_layout.OMIT_SYMLINK))
            continue
        try:
            holds_info = cargo_layout.holds_rustc_info(link)
        except OSError as error:
            record(error)
            continue
        if holds_info:
            found.append(Omission(link, cargo_layout.OMIT_SYMLINK))
    return found
