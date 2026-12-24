"""Recognize the directory a removal holds a target's entries in.

A removal renames each entry of a target into a holding directory before it
deletes anything, so Cargo never reads a half-deleted entry. The name alone
does not identify one: a marker inside it repeats that name, so a user's own
directory is not taken for ours. Everything that reads a target as build output
skips what is recognized here.
"""

import os
import re
import stat
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc

HOLDING_PREFIX = ".rust-cleanup-removing-"
MARKER_NAME = ".rust-cleanup-holding"

# A complete marker, and what a crash can leave before anything was moved in.
HELD = "held"
DEBRIS = "debris"

# Debris carries no marker to identify it, so only the exact names made here
# are taken for ours.
_GENERATED = re.compile(re.escape(HOLDING_PREFIX) + "[0-9a-f]{16}")


def marker_text(holding: Path) -> bytes:
    """Return the marker content that identifies ``holding``.

    Returns
    -------
    bytes
        A fixed first line and the directory's own name.

    Examples
    --------
    >>> marker_text(Path(".rust-cleanup-removing-1")).splitlines()[1]
    b'.rust-cleanup-removing-1'
    """
    return b"rust-cleanup holding directory v1\n" + os.fsencode(holding.name) + b"\n"


def holding_state(path: Path) -> str | None:
    """Say whether ``path`` is one of our holding directories.

    Parameters
    ----------
    path : pathlib.Path
        Entry to inspect. Links are never followed.

    Returns
    -------
    str | None
        :data:`HELD` with a complete marker; :data:`DEBRIS` when it is empty or
        holds only the start of its marker; ``None`` for anything else,
        including what cannot be read.

    Examples
    --------
    >>> holding_state(Path("debug")) is None
    True
    """
    if not path.name.startswith(HOLDING_PREFIX):
        return None
    try:
        if not stat.S_ISDIR(path.lstat().st_mode):
            return None
        return _marker_state(path)
    except OSError:
        return None


def _marker_state(path: Path) -> str | None:
    """Read what the marker inside a directory with our prefix says.

    Returns
    -------
    str | None
        As :func:`holding_state`.

    Raises
    ------
    OSError
        If the directory or the marker cannot be read.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise it.
    names = [entry.name for entry in path.iterdir()]
    generated = _GENERATED.fullmatch(path.name) is not None
    if not names:
        return DEBRIS if generated else None
    marker = path / MARKER_NAME
    if not stat.S_ISREG(marker.lstat().st_mode):
        return None
    expected = marker_text(path)
    with marker.open("rb") as stream:
        found = stream.read(len(expected) + 1)
    if found == expected:
        return HELD
    unfinished = generated and names == [MARKER_NAME] and expected.startswith(found)
    return DEBRIS if unfinished else None


def walk_outside_holdings(
    root_path: Path,
    onerror: cabc.Callable[[OSError], None],
    leftovers: list[Path],
) -> cabc.Iterator[tuple[Path, list[str], list[str]]]:
    """Walk the tree, setting holding directories aside instead of entering them.

    Parameters
    ----------
    root_path : pathlib.Path
        Directory walked.
    onerror : collections.abc.Callable[[OSError], None]
        Receives each traversal failure.
    leftovers : list[pathlib.Path]
        Holding directories met are appended here.

    Yields
    ------
    tuple[pathlib.Path, list[str], list[str]]
        Each directory with its subdirectories, which the caller may prune,
        and its files.

    Examples
    --------
    >>> list(walk_outside_holdings(Path("/nonexistent"), lambda error: None, []))
    []
    """
    for root, dirs, files in os.walk(root_path, onerror=onerror):
        here = Path(root)
        held = {name for name in dirs if holding_state(here / name) is not None}
        leftovers.extend(here / name for name in held)
        dirs[:] = [name for name in dirs if name not in held]
        yield here, dirs, files
