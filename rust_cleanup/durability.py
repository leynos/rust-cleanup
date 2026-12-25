"""Move entries into a holding directory, and delete them only once that lasts.

A power loss could otherwise keep the deletions and lose the renames, leaving a
half-deleted entry under its old name. The marker goes last, so whatever is
still held stays recognized.
"""

import contextlib
import os
import shutil
import typing as typ

from rust_cleanup.errors import CleanupError
from rust_cleanup.holding import MARKER_NAME, marker_text

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def write_marker(holding: Path) -> None:
    """Write the whole marker, and make it and both names above it durable.

    Nothing has moved yet, so a failure keeps its number: a full disk may first
    show at any of the syncs, and then there is another route to take.

    Parameters
    ----------
    holding : pathlib.Path
        A new, empty holding directory.

    Raises
    ------
    CleanupError
        If a write makes no progress.
    OSError
        With the reason the creation, a write or a sync failed.
    """
    descriptor = os.open(
        holding / MARKER_NAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
    )
    try:
        rest = memoryview(marker_text(holding))
        while rest:
            # A short marker would never be recognized with content behind it.
            written = os.write(descriptor, rest)
            if written <= 0:
                msg = f"failed to delete {holding.parent}: cannot write the marker"
                raise CleanupError(msg)
            rest = rest[written:]
        _sync_before_moves(descriptor, "the marker")
    finally:
        os.close(descriptor)
    # A synced file can still be lost with its name, and a synced directory
    # with its own: a power loss must not keep a move and lose either.
    for named, what in (
        (holding, "the marker's directory"),
        (holding.parent, "the marker's target"),
    ):
        try:
            directory = os.open(named, os.O_RDONLY | os.O_DIRECTORY)
        except OSError as error:
            msg = f"cannot open {what} to sync it: {error.strerror}"
            raise OSError(error.errno, msg) from error
        try:
            _sync_before_moves(directory, what)
        finally:
            os.close(directory)


def _sync_before_moves(descriptor: int, what: str) -> None:
    """Sync what recognizes a holding directory, keeping the failure's number.

    Raises
    ------
    OSError
        If the sync fails.
    """
    try:
        os.fsync(descriptor)
    except OSError as error:
        msg = f"cannot sync {what}: {error.strerror}"
        raise OSError(error.errno, msg) from error


def move_into(entry: Path, holding: Path) -> None:
    """Rename one entry into ``holding``. An entry already gone is left so.

    Parameters
    ----------
    entry : pathlib.Path
        Entry of the target.
    holding : pathlib.Path
        Its holding directory.

    Raises
    ------
    OSError
        If it cannot be moved.
    """  # ruff: ignore[extraneous-docstring-exception] - the rename raises it.
    # An entry with the marker's name would replace it. It goes in under one
    # that nothing listed before the holding directory existed can have.
    name = entry.name
    if name == MARKER_NAME:
        name = f"{name}.{holding.name}"
    with contextlib.suppress(FileNotFoundError):
        entry.rename(holding / name)


def sync_directory(directory: Path) -> None:
    """Flush a directory's entries, so that the moves in or out of it last.

    Parameters
    ----------
    directory : pathlib.Path
        Directory to sync.

    Raises
    ------
    CleanupError
        If it cannot be opened or synced, whatever the number: a failed sync of
        moves is never taken for a full disk that another route could work
        around.
    """
    try:
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as error:
        msg = f"failed to delete {directory}: cannot sync: {error}"
        raise CleanupError(msg) from error


def empty_holding(holding: Path) -> None:
    """Sync the renames, delete everything held but the marker, and sync that.

    The process that moved the entries may have died before syncing them. The
    deletions are synced before the caller removes the marker, so that a power
    loss cannot keep that removal and bring held content back unrecognized.

    Parameters
    ----------
    holding : pathlib.Path
        A holding directory.

    Raises
    ------
    CleanupError
        If the moves cannot be synced, which deletes nothing, or the deletions
        cannot, which leaves the marker.
    OSError
        If an entry cannot be removed.
    shutil.Error
        If a held tree cannot be removed.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise them.
    for directory in (holding.parent, holding):
        sync_directory(directory)
    for entry in list(holding.iterdir()):
        if entry.name == MARKER_NAME:
            continue
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()
    sync_directory(holding)


def remove_emptied(directory: Path, names: cabc.Iterable[str]) -> None:
    """Unlink the files named, then the directory they leave empty.

    Parameters
    ----------
    directory : pathlib.Path
        Directory to remove.
    names : collections.abc.Iterable[str]
        The only files left in it.

    Raises
    ------
    OSError
        If it, or one of them, cannot be removed.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise it.
    for name in names:
        (directory / name).unlink(missing_ok=True)
    directory.rmdir()


def discard(holding: Path) -> None:
    """Delete a holding directory, its marker last.

    Parameters
    ----------
    holding : pathlib.Path
        A directory :func:`~rust_cleanup.holding.is_holding` recognizes.

    Raises
    ------
    CleanupError
        If the moves cannot be synced, which deletes nothing.
    OSError
        If an entry cannot be removed.
    shutil.Error
        If a held tree cannot be removed.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise them.
    empty_holding(holding)
    remove_emptied(holding, (MARKER_NAME,))
