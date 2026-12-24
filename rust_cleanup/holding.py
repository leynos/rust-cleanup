"""Recognize the directory a removal holds a target's entries in.

A removal renames each entry of a target into a holding directory before it
deletes anything, so Cargo never reads a half-deleted entry. The name alone
does not identify one: a complete marker inside it repeats that name, and only
such a directory is ever deleted for what it is. Everything that reads a target
as build output skips what is recognized here.
"""

import os
import stat
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc

HOLDING_PREFIX = ".rust-cleanup-removing-"
MARKER_NAME = ".rust-cleanup-holding"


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


def is_holding(path: Path) -> bool:
    """Return whether ``path`` is one of our holding directories.

    Parameters
    ----------
    path : pathlib.Path
        Entry to inspect. Links are never followed.

    Returns
    -------
    bool
        Whether it carries our prefix and a complete marker. An empty or
        half-marked directory is not ours.

    Raises
    ------
    OSError
        If an entry with our prefix, or its marker, cannot be read.

    Examples
    --------
    >>> is_holding(Path("debug"))
    False
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise it.
    if not path.name.startswith(HOLDING_PREFIX):
        return False
    expected = marker_text(path)
    marker = path / MARKER_NAME
    try:
        if not stat.S_ISDIR(path.lstat().st_mode):
            return False
        if not stat.S_ISREG(marker.lstat().st_mode):
            return False
        with marker.open("rb") as stream:
            return stream.read(len(expected) + 1) == expected
    except FileNotFoundError, NotADirectoryError:
        return False


def is_readable_holding(path: Path) -> bool:
    """Return whether ``path`` can be read and shown to be a holding directory.

    For readers of build output: what cannot be read is treated as not ours, so
    it stays ordinary content and meets the reader's own handling of errors.

    Parameters
    ----------
    path : pathlib.Path
        Entry to inspect.

    Returns
    -------
    bool
        ``False`` also when reading it failed.

    Examples
    --------
    >>> is_readable_holding(Path("debug"))
    False
    """
    try:
        return is_holding(path)
    except OSError:
        return False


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
        held = {name for name in dirs if is_readable_holding(here / name)}
        leftovers.extend(here / name for name in held)
        dirs[:] = [name for name in dirs if name not in held]
        yield here, dirs, files
