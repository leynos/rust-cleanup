"""Bounded, no-follow reads of untrusted directory entries.

Discovery and its fallback walk directory trees this tool does not own. Every
read here therefore refuses a symbolic link, opens without blocking so a FIFO
cannot stall a scan, and caps how many bytes are consumed. A file that cannot be
inspected yields no evidence rather than an exception, which declines a
candidate; :func:`read_record` also says when a file was there and unread. A
directory that cannot be listed does raise, because that means part of the tree
was never seen and the caller must treat the scan as incomplete.
"""

import contextlib
import dataclasses
import errno
import os
import stat
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


@dataclasses.dataclass(frozen=True, slots=True)
class Entry:
    """One directory entry's name and kind, read without following links.

    Attributes
    ----------
    name : str
        Base name of the entry.
    is_dir : bool
        Whether the entry is a real directory rather than a link to one.
    is_symlink : bool
        Whether the entry is a symbolic link of any kind.
    """

    name: str
    is_dir: bool
    is_symlink: bool

    @property
    def is_regular(self) -> bool:
        """Whether the entry is a file that is neither a directory nor a link.

        Returns
        -------
        bool
            ``True`` for a non-directory, non-symlink entry. Special files such
            as sockets are reported as regular here; callers open them with
            ``O_NONBLOCK`` and validate the open descriptor instead.
        """
        return not self.is_dir and not self.is_symlink


class Evidence(typ.NamedTuple):
    """The opening bytes of a record.

    Attributes
    ----------
    data : bytes
        What was read.
    refused : bool
        The kernel refused to leave the access time alone, so the file was
        opened plainly.
    """

    data: bytes
    refused: bool = False


class Unreadable(typ.NamedTuple):
    """A record that is there and could not be read.

    Attributes
    ----------
    code : int
        The ``errno`` of the failure.
    refused : bool
        As for :class:`Evidence`, before the failure.
    """

    code: int
    refused: bool = False


# An absent entry is not a failure: there is no record to read.
_ABSENT_CODES = frozenset({errno.ENOENT, errno.ENOTDIR})
_READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


def scan_entries(directory: Path, limit: int | None = None) -> tuple[Entry, ...]:
    """Return up to ``limit`` entries directly inside ``directory``.

    ``DirEntry`` kinds come from the directory stream where the filesystem
    supplies them, so a whole tree is classified without one stat call per
    entry. A caller that bounds its walk passes ``limit`` so a directory with
    millions of children allocates only what it will inspect.

    Parameters
    ----------
    directory : pathlib.Path
        Directory whose direct children are read.
    limit : int | None, default=None
        Maximum entries to return, or ``None`` for every child.

    Returns
    -------
    tuple[Entry, ...]
        One record per direct child, up to ``limit``, in directory order.

    Raises
    ------
    OSError
        If the directory cannot be listed. Callers treat that as an incomplete
        scan rather than as an empty directory.
    """  # ruff: ignore[extraneous-docstring-exception] - scandir raises it.
    with os.scandir(directory) as entries:
        collected: list[Entry] = []
        for entry in entries:
            if limit is not None and len(collected) >= limit:
                break
            collected.append(
                Entry(
                    name=entry.name,
                    is_dir=entry.is_dir(follow_symlinks=False),
                    is_symlink=entry.is_symlink(),
                )
            )
        return tuple(collected)


@contextlib.contextmanager
def opened_regular(path: Path) -> cabc.Generator[int | None]:
    """Open ``path`` as a bounded, no-follow regular-file descriptor.

    A link, an absent entry, a special file, or an unreadable file all yield
    ``None``. The caller's body runs either way, so a read site does not have to
    repeat the open/fstat/close sequence.

    Parameters
    ----------
    path : pathlib.Path
        File whose descriptor is opened.

    Yields
    ------
    int | None
        A read-only descriptor for a regular file, or ``None``.
    """
    try:
        descriptor = os.open(path, _READ_FLAGS)
    except OSError:
        yield None
        return
    try:
        try:
            is_regular = stat.S_ISREG(os.fstat(descriptor).st_mode)
        except OSError:
            # An inspection failure is an unreadable entry, not an exception:
            # every caller treats ``None`` as absent evidence.
            is_regular = False
        yield descriptor if is_regular else None
    finally:
        _close_quietly(descriptor)


def read_prefix(path: Path, limit: int) -> bytes | None:
    """Read at most ``limit`` bytes from a regular file without following links.

    Parameters
    ----------
    path : pathlib.Path
        File whose opening bytes are read.
    limit : int
        Maximum number of bytes to read.

    Returns
    -------
    bytes | None
        The file's prefix, or ``None`` when it is absent, a symbolic link, not
        a regular file, or unreadable. A file that cannot be read supplies no
        evidence rather than failing the scan.
    """
    with opened_regular(path) as descriptor:
        if descriptor is None:
            return None
        try:
            return _read_at_most(descriptor, limit)
        except OSError:
            return None


def open_without_renewal(
    path: Path, opener: cabc.Callable[[Path, int], int] = os.open
) -> tuple[int | OSError, bool]:
    """Open a record without renewing its access time, or plainly if refused.

    This is the open strategy for evidence whose access time is itself evidence.
    Linux allows ``O_NOATIME`` to the file's owner and to a privileged process,
    and refuses it to others with ``EPERM``; the file is then opened once more
    without the flag. Any other error is returned without a retry. A filesystem
    that accepts the flag and ignores it is not detected: a read there can set
    a time to the present. That keeps longer what had a past time, but can
    bring a future one back, so its group can age out sooner.

    Parameters
    ----------
    path : pathlib.Path
        The record.
    opener : collections.abc.Callable[[pathlib.Path, int], int], default=os.open
        The system call.

    Returns
    -------
    tuple[int | OSError, bool]
        The descriptor or the failure, and whether the flag was refused.

    Examples
    --------
    >>> from pathlib import Path
    >>> descriptor, refused = open_without_renewal(Path("record"), lambda *_: 7)
    >>> descriptor, refused
    (7, False)
    """
    try:
        return opener(path, _READ_FLAGS | os.O_NOATIME), False
    except OSError as error:
        if error.errno != errno.EPERM:
            return error, False
    try:
        return opener(path, _READ_FLAGS), True
    except OSError as error:
        return error, True


def read_record(
    path: Path, limit: int, opener: cabc.Callable[[Path, int], int] = os.open
) -> Evidence | Unreadable | None:
    """Read the start of a record whose access time is evidence.

    Parameters
    ----------
    path : pathlib.Path
        The record.
    limit : int
        Maximum number of bytes to read.
    opener : collections.abc.Callable[[pathlib.Path, int], int], default=os.open
        As for :func:`open_without_renewal`.

    Returns
    -------
    Evidence | Unreadable | None
        The bytes, the failure, or ``None`` when there is no regular file. A
        refusal is never dropped: if the file is gone, or is no longer regular,
        once the flag has been refused, the result holds no bytes and says so.

    Examples
    --------
    >>> from pathlib import Path
    >>> read_record(Path("/nonexistent/record"), 16) is None
    True
    """
    opened, refused = open_without_renewal(path, opener)
    if isinstance(opened, OSError):
        return _unread(opened, refused=refused)
    try:
        if not stat.S_ISREG(os.fstat(opened).st_mode):
            return _absent(refused=refused)
        return Evidence(_read_at_most(opened, limit), refused)
    except OSError as error:
        return _unread(error, refused=refused)
    finally:
        _close_quietly(opened)


def _absent(*, refused: bool) -> Evidence | None:
    """Say that there is no record, without losing a refusal.

    Returns
    -------
    Evidence | None
        ``None``, or no bytes when the flag was refused.

    Examples
    --------
    >>> _absent(refused=False) is None
    True
    """
    return Evidence(b"", refused=True) if refused else None


def _unread(error: OSError, *, refused: bool) -> Evidence | Unreadable | None:
    """Tell an absent entry from one that could not be read.

    Returns
    -------
    Evidence | Unreadable | None
        As :func:`_absent` gives when there is no entry.
    """
    if error.errno in _ABSENT_CODES:
        return _absent(refused=refused)
    return Unreadable(error.errno or errno.EIO, refused)


def _read_at_most(descriptor: int, limit: int) -> bytes:
    """Return up to ``limit`` bytes from an open descriptor.

    Returns
    -------
    bytes
        The bytes read, which may be fewer than ``limit`` at end of file.
    """
    chunks: list[bytes] = []
    remaining = limit
    while remaining > 0:
        chunk = os.read(descriptor, remaining)
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _close_quietly(descriptor: int) -> None:
    """Close ``descriptor`` without letting a close failure escape a read."""
    with contextlib.suppress(OSError):
        os.close(descriptor)


def regular_files(
    directory: Path, suffix: str, limit: int | None = None
) -> tuple[Path, ...]:
    """Return the regular files below ``directory`` whose names end in ``suffix``.

    Parameters
    ----------
    directory : pathlib.Path
        Directory whose direct children are filtered.
    suffix : str
        Required file-name suffix.
    limit : int | None, default=None
        Maximum entries to enumerate, or ``None`` for every child.

    Returns
    -------
    tuple[pathlib.Path, ...]
        Matching regular files, or nothing when the directory is absent or not
        a directory.

    Raises
    ------
    OSError
        If the directory exists but cannot be listed.
    """  # ruff: ignore[extraneous-docstring-exception] - scan_entries raises it.
    try:
        entries = scan_entries(directory, limit=limit)
    except FileNotFoundError, NotADirectoryError:
        return ()
    return tuple(
        directory / entry.name
        for entry in entries
        if entry.name.endswith(suffix) and entry.is_regular
    )


def child_directories(directory: Path, limit: int | None = None) -> tuple[Path, ...]:
    """Return the real child directories of ``directory``, refusing links.

    A symbolic link is never returned, so a caller cannot follow one into a
    tree the survey never claimed to have seen.

    Parameters
    ----------
    directory : pathlib.Path
        Directory whose direct child directories are returned.
    limit : int | None, default=None
        Maximum entries to enumerate, or ``None`` for every child.

    Returns
    -------
    tuple[pathlib.Path, ...]
        Plain child directories, or nothing when ``directory`` is absent or not
        a directory.

    Raises
    ------
    OSError
        If ``directory`` exists but cannot be listed.
    """  # ruff: ignore[extraneous-docstring-exception] - scan_entries raises it.
    try:
        entries = scan_entries(directory, limit=limit)
    except FileNotFoundError, NotADirectoryError:
        return ()
    return tuple(
        directory / entry.name
        for entry in entries
        if entry.is_dir and not entry.is_symlink
    )
