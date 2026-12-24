"""Remove one target so that stopping partway leaves Cargo able to build.

``shutil.rmtree`` can stop with a build script's saved output still present and
the files it generated gone; Cargo then never runs the script again. Each entry
of the target is therefore renamed into a holding directory first, which hides
it from Cargo whole, and only held content is deleted. The files that identify
the target as Cargo output go last, so a stopped removal is still recognized.
"""

import errno
import os
import secrets
import shutil
import typing as typ

from rust_cleanup.cargo_layout import CACHEDIR_TAG, CARGO_INFO, is_profile_tree
from rust_cleanup.diagnostics import DECISION_DELETED_IN_PLACE
from rust_cleanup.errors import CleanupError
from rust_cleanup.holding import (
    HOLDING_PREFIX,
    MARKER_NAME,
    holding_state,
    marker_text,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

IDENTITY_FILES = frozenset({CACHEDIR_TAG, CARGO_INFO})

# Holding needs new directory entries, which a full disk or quota refuses
# although deleting would still work. Every other failure stops the removal.
_FULL = frozenset({errno.ENOSPC, errno.EDQUOT})

# Unit fingerprints, below a profile or a ``<triple>/<profile>``: the legacy
# layout's ``.fingerprint`` and the per-unit layout's ``fingerprint``.
_FINGERPRINTS = tuple(
    triple + pattern
    for triple in ("", "*/")
    for pattern in ("*/.fingerprint", "*/build/*/*/fingerprint")
)


def delete_directory(directory: Path) -> bool | str:
    """Remove a target directory or raise :class:`CleanupError`.

    Parameters
    ----------
    directory : pathlib.Path
        Target directory to remove.

    Returns
    -------
    bool | str
        ``True`` when it was removed through a holding directory, or
        ``DECISION_DELETED_IN_PLACE`` when a full disk forced deletion in place.

    Raises
    ------
    CleanupError
        If the directory cannot be removed.

    Examples
    --------
    >>> from pathlib import Path
    >>> delete_directory(Path("/nonexistent/target"))
    Traceback (most recent call last):
    ...
    rust_cleanup.errors.CleanupError: failed to delete /nonexistent/target: ...
    """
    try:
        return _remove(directory)
    except (OSError, shutil.Error) as error:
        msg = f"failed to delete {directory}: {error}"
        raise CleanupError(msg) from error


def _remove(directory: Path) -> bool | str:
    """Hold and delete, taking the full-disk route when holding has no room.

    Returns
    -------
    bool | str
        As :func:`delete_directory`.

    Raises
    ------
    OSError
        If a step fails for any reason but a full disk.
    """
    try:
        holding = _hold(directory)
    except OSError as error:
        if error.errno not in _FULL:
            raise
        return _delete_on_full_disk(directory)
    _finish(directory, holding)
    return True


def discard(holding: Path) -> None:
    """Sync the renames into a holding directory, then delete it, marker last.

    Without the sync a power loss could keep the deletions and lose the
    renames, leaving a half-deleted entry under its old name. The process that
    moved the entries may have died before syncing them. A deletion stopped
    partway leaves a directory that is still recognized. Debris holds at most
    the marker, so nothing is recursed into.

    Parameters
    ----------
    holding : pathlib.Path
        A directory :func:`~rust_cleanup.holding.holding_state` recognizes.

    Raises
    ------
    OSError
        If the moves cannot be synced, which deletes nothing, or if an entry
        cannot be removed.
    shutil.Error
        If a held tree cannot be removed.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise them.
    try:
        for directory in (holding.parent, holding):
            _sync(directory)
    except OSError as error:
        # The number is kept, so that a full disk is still seen as one.
        msg = f"cannot sync the moves: {error.strerror}"
        raise OSError(error.errno, msg) from error
    for entry in list(holding.iterdir()):
        if entry.name == MARKER_NAME:
            continue
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()
    _remove_emptied(holding, (MARKER_NAME,))


def _remove_emptied(directory: Path, names: cabc.Iterable[str]) -> None:
    """Unlink the files named, then the directory they leave empty."""
    for name in names:
        (directory / name).unlink(missing_ok=True)
    directory.rmdir()


def _hold(target: Path) -> Path:
    """Move every entry but the identity files into a new holding directory.

    Profiles go after everything else, so an unmarked target keeps its evidence
    while anything bulky is still visible.

    Returns
    -------
    pathlib.Path
        The holding directory.

    Raises
    ------
    OSError
        If the target cannot be listed or the holding directory made.
    """
    if target.is_symlink():
        msg = "the target is a symbolic link"
        raise OSError(errno.ELOOP, msg)
    entries = sorted(
        (path for path in target.iterdir() if path.name not in IDENTITY_FILES),
        key=lambda path: (is_profile_tree(path), path.name),
    )
    holding = target / f"{HOLDING_PREFIX}{secrets.token_hex(8)}"
    holding.mkdir(mode=0o700)
    try:
        _write_marker(holding)
    except OSError:
        (holding / MARKER_NAME).unlink(missing_ok=True)
        holding.rmdir()
        raise
    for entry in entries:
        # Another removal's holding directory is finished, never moved.
        if holding_state(entry) is not None:
            discard(entry)
        else:
            _move(entry, holding)
    return holding


def _write_marker(holding: Path) -> None:
    """Write and sync the marker before anything is moved in.

    Raises
    ------
    OSError
        If it cannot be written whole and synced.
    """
    descriptor = os.open(
        holding / MARKER_NAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
    )
    try:
        text = marker_text(holding)
        # A short marker would never be recognized with content behind it.
        if os.write(descriptor, text) != len(text):
            raise OSError(errno.ENOSPC, "the marker was written short")
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _move(entry: Path, holding: Path) -> None:
    """Rename one entry into ``holding``, or end the removal.

    Raises
    ------
    CleanupError
        If it cannot be moved. What was already held is deleted first: it was
        approved for deletion and each entry is whole.
    OSError
        If the disk is full.
    """
    try:
        entry.rename(holding / entry.name)
    except FileNotFoundError:
        return
    except OSError as error:
        if error.errno in _FULL:
            raise
        # Moving a directory needs write permission on it; removing an empty
        # one does not.
        try:
            entry.rmdir()
        except OSError:
            discard(holding)
            msg = f"failed to delete {entry.parent}: cannot move {entry.name}: {error}"
            raise CleanupError(msg) from error


def _finish(target: Path, holding: Path) -> None:
    """Delete what is held, then remove the target.

    Raises
    ------
    CleanupError
        If something new appeared in the target, which keeps it identified.
    """
    discard(holding)
    if {path.name for path in target.iterdir()} - IDENTITY_FILES:
        msg = f"failed to delete {target}: new output appeared during removal"
        raise CleanupError(msg)
    remove_identity(target)


def remove_identity(target: Path) -> None:
    """Remove a target that holds nothing but its identity files.

    Parameters
    ----------
    target : pathlib.Path
        The emptied target.

    Raises
    ------
    OSError
        If a file or the directory cannot be removed.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise it.
    _remove_emptied(target, IDENTITY_FILES)


def _sync(directory: Path) -> None:
    """Flush one directory's entries to disk."""
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _delete_on_full_disk(target: Path) -> bool | str:
    """Drop the fingerprints, retry the holding directory, else delete in place.

    A build script whose fingerprint is gone is run again on both layouts, so
    what is left stays buildable. That is not the normal route: the script
    would run over a half-deleted ``OUT_DIR``, and one that skips work when a
    directory exists could keep failing.

    Returns
    -------
    bool | str
        As :func:`delete_directory`.

    Raises
    ------
    OSError
        If the fallback fails too.
    """
    canonical = target.resolve(strict=True)
    for pattern in _FINGERPRINTS:
        for found in list(canonical.glob(pattern)):
            # A wildcard follows links; a resolved path that differs used one.
            if found.resolve() == found:
                shutil.rmtree(found)
    try:
        holding = _hold(target)
    except OSError as error:
        if error.errno not in _FULL:
            raise
        shutil.rmtree(target)
        return DECISION_DELETED_IN_PLACE
    _finish(target, holding)
    return True
