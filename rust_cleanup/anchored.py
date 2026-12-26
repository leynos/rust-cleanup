"""Open and list directories by handle, following no symbolic link.

A path checked once and used later can be swapped for a link in between. Here
a directory is opened below an already open one, a component at a time, and
names are read and interrogated relative to that handle.

Every descriptor opened goes into a list the caller owns, so that the caller
closes it on any way out, an interrupt included. One interrupt cannot be
covered: one delivered after ``os.open`` returns and before the descriptor is
in the list.
"""

import errno
import os
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path, PurePosixPath

_DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def open_directory(path: Path, opened: list[int]) -> int:
    """Open a directory, refusing a symbolic link as its final component.

    Parameters
    ----------
    path : pathlib.Path
        The directory. Links above its final component are followed.
    opened : list[int]
        Receives the descriptor, for the caller to close.

    Returns
    -------
    int
        The descriptor.

    Raises
    ------
    OSError
        If it cannot be opened as a directory.
    """  # ruff: ignore[extraneous-docstring-exception] - os.open raises it.
    opened.append(os.open(path, _DIRECTORY_FLAGS))
    return opened[-1]


def open_below(parent: int, relative: PurePosixPath, opened: list[int]) -> int:
    """Open a directory below another, one component at a time.

    No component may be a symbolic link, and each must be on the parent's
    device, so that no mount is crossed which a device number shows.

    Parameters
    ----------
    parent : int
        An open directory.
    relative : pathlib.PurePosixPath
        A path below it, without ``..``.
    opened : list[int]
        Receives every descriptor opened, for the caller to close.

    Returns
    -------
    int
        The descriptor of the last component.

    Raises
    ------
    ValueError
        If the path is empty, absolute, or holds ``..``.
    OSError
        If a component cannot be opened as a directory, or is on another
        device (``EXDEV``).
    """
    unnamed = not relative.parts or ".." in relative.parts
    if unnamed or relative.is_absolute():
        msg = f"not a path below a directory: {relative}"
        raise ValueError(msg)
    device = os.fstat(parent).st_dev
    for name in relative.parts:
        opened.append(os.open(name, _DIRECTORY_FLAGS, dir_fd=parent))
        parent = opened[-1]
        if os.fstat(parent).st_dev != device:
            raise OSError(errno.EXDEV, "on another device", name)
    return parent


def names_at(directory: int) -> frozenset[str]:
    """List the names in an open directory.

    Parameters
    ----------
    directory : int
        The directory's descriptor.

    Returns
    -------
    frozenset[str]
        Every name but ``.`` and ``..``.
    """
    return frozenset(os.listdir(directory))


def stat_at(directory: int, name: str) -> os.stat_result:
    """Interrogate one name in an open directory, without following a link.

    Parameters
    ----------
    directory : int
        The directory's descriptor.
    name : str
        A name in it.

    Returns
    -------
    os.stat_result
        What the name is now.
    """
    return os.stat(name, dir_fd=directory, follow_symlinks=False)
