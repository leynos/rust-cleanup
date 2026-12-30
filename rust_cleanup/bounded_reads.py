"""Bounded, no-follow reads of untrusted directory entries.

Discovery and its fallback walk directory trees this tool does not own. Every
read here therefore refuses a symbolic link, opens without blocking so a FIFO
cannot stall a scan, and caps how many bytes are consumed. A file that cannot be
inspected yields ``None`` rather than an exception: an unreadable member is
absent evidence, which declines a candidate. A directory that cannot be listed
does raise, because that means part of the tree was never seen and the caller
must treat the scan as incomplete.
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


class ReadNotices(typ.NamedTuple):
    """What the reader of evidence whose access time matters is told.

    Attributes
    ----------
    renewed : collections.abc.Callable[[], object]
        Called when ``O_NOATIME`` is refused, before the plain open.
    unread : collections.abc.Callable[[pathlib.Path], object]
        Given each file that could not be opened or read for another reason,
        so that the evidence it might have held is known to be missing.
    """

    renewed: cabc.Callable[[], object]
    unread: cabc.Callable[[Path], object]


def unheeded(*_: object) -> None:
    """Take no notice of what reading a file cost."""


# For a caller that has nothing to report either way.
DISCARD = ReadNotices(renewed=unheeded, unread=unheeded)


class UnreadEvidence:
    """Gather, over one sweep, each target's files of evidence that went unread.

    Examples
    --------
    >>> from pathlib import Path
    >>> found = UnreadEvidence()
    >>> found(Path("t"), Path("t/a"))
    >>> found(Path("t"), Path("t/a"))
    >>> found.warn_of_unread(print)
    Warning: could not read 1 file(s) of Cargo output under t; they are no evidence
    """

    def __init__(self) -> None:
        """Start with nothing missed."""
        self._missed: dict[Path, set[Path]] = {}

    def __call__(self, target: Path, record: Path) -> None:
        """Note that ``record``, a file of ``target``, could not be read."""
        self._missed.setdefault(target, set()).add(record)

    def warn_of_unread(self, warn: cabc.Callable[[str], object]) -> None:
        """Warn once for each target, with how many of its files went unread."""
        for target, records in sorted(self._missed.items()):
            warn(
                f"Warning: could not read {len(records)} file(s) of Cargo output "
                f"under {target}; they are no evidence"
            )


@contextlib.contextmanager
def opened_regular(path: Path, notices: ReadNotices) -> cabc.Generator[int | None]:
    """Open ``path`` as a bounded, no-follow regular-file descriptor.

    A link, an absent entry, a special file, or an unreadable file all yield
    ``None``. The caller's body runs either way, so a read site does not have to
    repeat the open/fstat/close sequence.

    Parameters
    ----------
    path : pathlib.Path
        File whose descriptor is opened.
    notices : ReadNotices
        Told what leaving the access time alone cost, and of a file not read;
        see :func:`open_read`.

    Yields
    ------
    int | None
        A read-only descriptor for a regular file, or ``None``.
    """
    try:
        descriptor = open_read(path, notices.renewed)
    except OSError:
        notices.unread(path)
        yield None
        return
    try:
        try:
            is_regular = stat.S_ISREG(os.fstat(descriptor).st_mode)
        except OSError:
            # An inspection failure is an unreadable entry, not an exception:
            # every caller treats ``None`` as absent evidence.
            notices.unread(path)
            is_regular = False
        yield descriptor if is_regular else None
    finally:
        _close_quietly(descriptor)


def open_without_renewal(
    path: Path, flags: int, on_atime_renewed: cabc.Callable[[], object]
) -> int:
    """Open a file without renewing its access time, or plainly if refused.

    This is the open strategy for evidence whose access time is itself evidence.
    Linux allows ``O_NOATIME`` to the file's owner and to a privileged process,
    and refuses it to others with ``EPERM``. ``on_atime_renewed`` is then called
    and the file is opened once more without the flag. Any other error is raised
    without a retry. A filesystem that accepts the flag and ignores it is not
    detected: a read there can set a time to the present. That keeps longer what
    had a past time, but can bring a future one back, so its group can age out
    sooner.

    Parameters
    ----------
    path : pathlib.Path
        File to open; a link is not followed.
    on_atime_renewed : collections.abc.Callable[[], object]
        Called when the kernel refuses the flag. A caller to whom the time
        means nothing passes :func:`unheeded`.

    Returns
    -------
    int
        The descriptor.

    Raises
    ------
    OSError
        If the file cannot be opened.
    """
    try:
        return os.open(path, flags | os.O_NOATIME)
    except OSError as error:
        if error.errno != errno.EPERM:
            raise
        on_atime_renewed()
    return os.open(path, flags)


def open_read(path: Path, on_atime_renewed: cabc.Callable[[], object]) -> int:
    """Open a file for reading without renewing its access time.

    Parameters
    ----------
    path : pathlib.Path
        File to open; a link is not followed.
    on_atime_renewed : collections.abc.Callable[[], object]
        Called when the kernel refuses that. A caller to whom the time means
        nothing passes :func:`unheeded`.

    Returns
    -------
    int
        The descriptor.

    Raises
    ------
    OSError
        If the file cannot be opened.
    """  # ruff: ignore[extraneous-docstring-exception] - os.open raises it.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    return open_without_renewal(path, flags, on_atime_renewed)


def read_prefix(
    path: Path,
    limit: int,
    notices: ReadNotices,
) -> bytes | None:
    """Read at most ``limit`` bytes from a regular file without following links.

    Parameters
    ----------
    path : pathlib.Path
        File whose opening bytes are read.
    limit : int
        Maximum number of bytes to read.
    notices : ReadNotices
        As for :func:`opened_regular`.

    Returns
    -------
    bytes | None
        The file's prefix, or ``None`` when it is absent, a symbolic link, not
        a regular file, or unreadable. A file that cannot be read supplies no
        evidence rather than failing the scan.
    """
    with opened_regular(path, notices) as descriptor:
        if descriptor is None:
            return None
        try:
            return _read_at_most(descriptor, limit)
        except OSError:
            notices.unread(path)
            return None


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
