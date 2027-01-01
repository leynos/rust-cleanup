"""Recognize the directory a removal holds a target's entries in.

A removal renames each entry of a target into a holding directory before it
deletes anything, so Cargo never reads a half-deleted entry. The name alone
does not identify one: a complete marker inside it repeats that name, and only
such a directory is ever deleted for what it is. Everything that reads a target
as build output skips what is recognized here.
"""

import errno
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


def entered_directories(
    here: Path,
    names: list[str],
    onerror: cabc.Callable[[OSError], None],
    on_holding: cabc.Callable[[Path], None],
) -> list[str]:
    """Return the subdirectories of ``here`` a walk may enter.

    A holding directory is set aside. One that cannot be read may hold anything,
    so it is reported and not entered either.

    Parameters
    ----------
    here : pathlib.Path
        Directory being walked.
    names : list[str]
        Its subdirectories.
    onerror : collections.abc.Callable[[OSError], None]
        Receives each failure to recognize one.
    on_holding : collections.abc.Callable[[pathlib.Path], None]
        Receives each holding directory.

    Returns
    -------
    list[str]
        The names left to enter.

    Examples
    --------
    >>> entered_directories(Path("."), ["debug"], print, print)
    ['debug']
    """
    entered: list[str] = []
    for name in names:
        try:
            held = is_holding(here / name)
        except OSError as error:
            onerror(error)
            continue
        if held:
            on_holding(here / name)
        else:
            entered.append(name)
    return entered


def walk_outside_holdings(
    root_path: Path,
    onerror: cabc.Callable[[OSError], None],
    on_holding: cabc.Callable[[Path], None],
) -> cabc.Iterator[tuple[Path, list[str], list[str]]]:
    """Walk the tree, setting holding directories aside instead of entering them.

    The root is recognized like any directory below it.

    Parameters
    ----------
    root_path : pathlib.Path
        Directory walked.
    onerror : collections.abc.Callable[[OSError], None]
        Receives each traversal failure.
    on_holding : collections.abc.Callable[[pathlib.Path], None]
        Receives each holding directory met.

    Yields
    ------
    tuple[pathlib.Path, list[str], list[str]]
        Each directory with its subdirectories, which the caller may prune,
        and its files.

    Examples
    --------
    >>> list(walk_outside_holdings(Path("/nonexistent"), print, print))
    []
    """
    if not entered_directories(root_path.parent, [root_path.name], onerror, on_holding):
        return
    for root, dirs, files in os.walk(root_path, onerror=onerror):
        here = Path(root)
        dirs[:] = entered_directories(here, dirs, onerror, on_holding)
        yield here, dirs, files


def listed_outside_holdings(
    here: Path,
    onerror: cabc.Callable[[OSError], None],
    on_holding: cabc.Callable[[Path], None],
) -> tuple[list[str], list[str]]:
    """List ``here`` afresh, as :func:`walk_outside_holdings` would yield it.

    Parameters
    ----------
    here : pathlib.Path
        Directory to list.
    onerror : collections.abc.Callable[[OSError], None]
        Receives each failure to recognize a holding directory.
    on_holding : collections.abc.Callable[[pathlib.Path], None]
        Receives each holding directory.

    Returns
    -------
    tuple[list[str], list[str]]
        The subdirectories to enter, links to directories among them, and the
        other entries.

    Raises
    ------
    OSError
        If ``here`` cannot be listed, or an entry's kind cannot be asked.
    NotADirectoryError
        If ``here`` is no longer a directory itself. A link put in its place
        would otherwise be listed through, and the walk would follow what it
        found.

    Examples
    --------
    >>> listed_outside_holdings(Path("/proc/self/fdinfo"), print, print)[0]
    []
    """  # ruff: ignore[extraneous-docstring-exception] - scandir raises it.
    dirs: list[str] = []
    files: list[str] = []
    # Opened without following, so a link put in its place is never listed.
    descriptor = os.open(here, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with os.scandir(descriptor) as entries:
            for entry in entries:
                (dirs if entry.is_dir() else files).append(entry.name)
    finally:
        os.close(descriptor)
    # A swap made during the listing would lead the walk astray all the same.
    if not stat.S_ISDIR(here.lstat().st_mode):
        raise NotADirectoryError(errno.ENOTDIR, os.strerror(errno.ENOTDIR), str(here))
    return entered_directories(here, dirs, onerror, on_holding), files
