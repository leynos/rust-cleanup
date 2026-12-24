"""Candidates discovery declines, including those it finds only as links.

:mod:`rust_cleanup.discovery` re-exports these names, which callers import from
there; they sit here so the walk and what it reports stay readable apart.
"""

import dataclasses
import typing as typ

from rust_cleanup import cargo_layout

if typ.TYPE_CHECKING:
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


def linked_candidates(here: Path, dirs: list[str]) -> tuple[list[Omission], int]:
    """Report symbolic links that name build output, without following them.

    A link is never traversed, so it can neither widen the deletion boundary
    nor hide the fact that output exists outside the root. Inspection looks at
    the destination only to decide whether the omission is worth reporting.

    Returns
    -------
    tuple[list[Omission], int]
        One ``symlink`` omission for each linked candidate, and the number of
        links whose destination could not be inspected. That count belongs in
        the scan's failure total: a link that could not be read is an open
        question about the tree, not a decision to leave it alone.
    """
    found: list[Omission] = []
    failures = 0
    for dirname in dirs:
        link = here / dirname
        if not link.is_symlink():
            continue
        if dirname == TARGET_DIR:
            found.append(Omission(link, cargo_layout.OMIT_SYMLINK))
            continue
        holds_info = cargo_layout.holds_rustc_info(link)
        if holds_info is None:
            failures += 1
        elif holds_info:
            found.append(Omission(link, cargo_layout.OMIT_SYMLINK))
    return found, failures
