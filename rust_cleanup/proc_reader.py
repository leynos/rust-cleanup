"""The port through which a process's entry under ``/proc`` is read.

Every read of an entry's files and links goes through a :class:`ProcReader`, so
a test can refuse one, or change a process between one read and the next. The
judgement of exited processes reads through open descriptors, which stay bound
to one task. The inspection of a live build reads by path: each of its reads is
judged on its own failure.
"""

import functools
import os
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _open_directory(path: str | Path, parent: int | None) -> int:
    """Open a directory for reading, relative to ``parent`` when given.

    Returns
    -------
    int
        The descriptor.
    """
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC
    return os.open(path, flags, dir_fd=parent)


def _read_file(directory: int, name: str) -> bytes:
    """Read the file ``name`` of an open directory.

    Returns
    -------
    bytes
        Its content.
    """
    opener = functools.partial(os.open, dir_fd=directory)
    with open(name, "rb", opener=opener) as entry:
        return entry.read()


def _read_link(directory: int, name: str) -> str:
    """Read, without following, the link ``name`` of an open directory.

    Returns
    -------
    str
        What it points at.
    """
    return os.readlink(name, dir_fd=directory)


def _resolve_program(path: Path) -> Path:
    """Follow program aliases even when the executable has been unlinked.

    Returns
    -------
    Path
        The canonical name, including a missing final component.
    """
    return Path(os.path.realpath(path, strict=os.path.ALLOW_MISSING))


class ProcReader(typ.NamedTuple):
    """The reads of a process's entry under ``/proc``.

    Attributes
    ----------
    open_directory : collections.abc.Callable
        Opens a process or thread directory.
    read_file : collections.abc.Callable
        Reads a file of an open directory.
    read_link : collections.abc.Callable
        Reads a link of an open directory.
    list_directory : collections.abc.Callable
        Lists an open directory.
    look_up : collections.abc.Callable
        Looks an entry up by path, needing no descriptor.
    read_path : collections.abc.Callable
        Reads a file by path, needing no descriptor.
    resolve_path : collections.abc.Callable
        Follows a link by path to the canonical place it names, which must be
        there.
    resolve_program : collections.abc.Callable
        Resolve an absolute program argument, permitting missing components.
    close_directory : collections.abc.Callable
        Release the process directory used by the running-program query.
    """

    open_directory: cabc.Callable[[str | Path, int | None], int] = _open_directory
    read_file: cabc.Callable[[int, str], bytes] = _read_file
    read_link: cabc.Callable[[int, str], str] = _read_link
    list_directory: cabc.Callable[[int], list[str]] = os.listdir
    look_up: cabc.Callable[[Path], object] = Path.stat
    read_path: cabc.Callable[[Path], bytes] = Path.read_bytes
    resolve_path: cabc.Callable[[Path], Path] = functools.partial(
        Path.resolve, strict=True
    )
    resolve_program: cabc.Callable[[Path], Path] = _resolve_program
    close_directory: cabc.Callable[[int], None] = os.close


KERNEL = ProcReader()
