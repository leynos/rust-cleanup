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

from rust_cleanup.artefact_vocabulary import HOLDING_PREFIX
from rust_cleanup.bounded_reads import open_read, unheeded

if typ.TYPE_CHECKING:
    import collections.abc as cabc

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


def is_holding(path: Path, renewed: cabc.Callable[[], object]) -> bool:
    """Return whether ``path`` is one of our holding directories.

    Parameters
    ----------
    path : pathlib.Path
        Entry to inspect. Links are never followed.
    renewed : collections.abc.Callable[[], object]
        Called if the marker needed a plain open; see :func:`open_read`. Only
        the fallback survey listens, and others pass :func:`unheeded`: it reads
        the marker of every directory of a candidate it admits, its own
        included, so a refusal that another reader of that candidate meets, it
        meets too. A target the base rule admits is not surveyed, and no such
        promise is made of it.

    Returns
    -------
    bool
        Whether it carries our prefix and a complete marker. An empty or
        half-marked directory is not ours, nor one whose marker is no file.

    Raises
    ------
    OSError
        If an entry with our prefix, or its marker, cannot be read, or the
        marker stops being a regular file between that check and its open.

    Examples
    --------
    >>> is_holding(Path("debug"), unheeded)
    False
    """
    if not path.name.startswith(HOLDING_PREFIX):
        return False
    expected = marker_text(path)
    marker = path / MARKER_NAME
    try:
        if not stat.S_ISDIR(path.lstat().st_mode):
            return False
        if not stat.S_ISREG(marker.lstat().st_mode):
            return False
        descriptor = open_read(marker, renewed)
        # A link swapped in fails the open; anything else swapped in fails here.
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            os.close(descriptor)
            raise OSError(errno.EINVAL, "the marker is no longer a file", str(marker))
        with os.fdopen(descriptor, "rb") as stream:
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
            held = is_holding(here / name, unheeded)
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
