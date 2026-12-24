"""Remove one target so that stopping partway leaves Cargo able to build.

``shutil.rmtree`` can stop with a build script's saved output still present and
the files it generated gone; Cargo then never runs the script again. Each entry
of the target is therefore renamed into a holding directory first, which hides
it from Cargo whole, and only held content is deleted. The files that identify
the target as Cargo output go last, so a stopped removal is still recognized.
Nothing Cargo could still be reading as whole build script output is ever
deleted, even when the disk is too full to hold it.
"""

import errno
import os
import secrets
import shutil
import typing as typ

from rust_cleanup.cargo_layout import CACHEDIR_TAG, CARGO_INFO, is_profile_tree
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

# What Cargo rebuilds once its fingerprint is gone and that holds no build
# script output: incremental state, and the legacy layout's ``deps``.
_BULK = tuple(
    triple + pattern for triple in ("", "*/") for pattern in ("*/incremental", "*/deps")
)


def delete_directory(directory: Path) -> bool:
    """Remove a target directory or raise :class:`CleanupError`.

    Parameters
    ----------
    directory : pathlib.Path
        Target directory to remove.

    Returns
    -------
    bool
        ``True`` when the directory was removed.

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
        if not finish_target(directory, _hold_or_free(directory)):
            msg = f"failed to delete {directory}: new output appeared during removal"
            raise CleanupError(msg)
    except (OSError, shutil.Error) as error:
        msg = f"failed to delete {directory}: {error}"
        raise CleanupError(msg) from error
    return True


def discard(holding: Path) -> None:
    """Delete a holding directory, its marker last.

    Parameters
    ----------
    holding : pathlib.Path
        A directory :func:`~rust_cleanup.holding.holding_state` recognizes.

    Raises
    ------
    CleanupError
        If the moves cannot be synced, which deletes nothing.
    OSError
        If an entry cannot be removed.
    shutil.Error
        If a held tree cannot be removed.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise them.
    _empty(holding)
    _remove_emptied(holding, (MARKER_NAME,))


def finish_target(target: Path, holding: Path) -> bool:
    """Delete what is held, then the target if nothing new appeared in it.

    The marked holding directory outlasts the identity files, so that a stop
    at any point leaves something a later sweep recognizes.

    Parameters
    ----------
    target : pathlib.Path
        Target that was moved into ``holding``.
    holding : pathlib.Path
        Its holding directory, with a complete marker.

    Returns
    -------
    bool
        Whether the target was removed. New output keeps it and its identity
        files; the holding directory goes either way.

    Raises
    ------
    CleanupError
        If the moves cannot be synced, which deletes nothing.
    OSError
        If an entry cannot be removed.
    shutil.Error
        If a held tree cannot be removed.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise them.
    _empty(holding)
    names = {path.name for path in target.iterdir()}
    is_finished = not names - IDENTITY_FILES - {holding.name}
    if is_finished:
        for name in IDENTITY_FILES:
            (target / name).unlink(missing_ok=True)
    _remove_emptied(holding, (MARKER_NAME,))
    if is_finished:
        target.rmdir()
    return is_finished


def _empty(holding: Path) -> None:
    """Sync the renames, then delete everything held but the marker.

    Without the sync a power loss could keep the deletions and lose the
    renames, leaving a half-deleted entry under its old name. The process that
    moved the entries may have died before syncing them.
    """
    for directory in (holding.parent, holding):
        _sync(directory)
    for entry in list(holding.iterdir()):
        if entry.name == MARKER_NAME:
            continue
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()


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
    CleanupError
        If the marker or an entry ends the removal.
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
    except OSError, CleanupError:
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
    """Write the whole marker and sync it before anything is moved in.

    Raises
    ------
    CleanupError
        If a write makes no progress.
    OSError
        With the reason the creation, a write or the sync failed.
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
        # Nothing has moved yet, and delayed allocation may report a full disk
        # only here, so the number is kept for the full-disk route.
        try:
            os.fsync(descriptor)
        except OSError as error:
            msg = f"cannot sync the marker: {error.strerror}"
            raise OSError(error.errno, msg) from error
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


def _sync(directory: Path) -> None:
    """Flush a directory's entries, so that the moves in or out of it last.

    Raises
    ------
    CleanupError
        If it fails, whatever the number: a failed sync of moves is never taken
        for a full disk that another route could work around.
    OSError
        If the directory cannot be opened.
    """  # ruff: ignore[extraneous-docstring-exception] - os.open raises it.
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    except OSError as error:
        msg = f"failed to delete {directory}: cannot sync: {error}"
        raise CleanupError(msg) from error
    finally:
        os.close(descriptor)


def _hold_or_free(target: Path) -> Path:
    """Hold the target's entries, freeing rebuildable space if there is no room.

    Returns
    -------
    pathlib.Path
        The holding directory.

    Raises
    ------
    CleanupError
        If there is still no room once that space is freed.
    OSError
        If a step fails for any reason but a full disk.
    """
    try:
        return _hold(target)
    except OSError as error:
        if error.errno not in _FULL:
            raise
    _free_space(target)
    try:
        return _hold(target)
    except OSError as error:
        if error.errno not in _FULL:
            raise
        msg = (
            f"failed to delete {target}: space was freed but the target remains, "
            f"with no room to hold it: {error}"
        )
        raise CleanupError(msg) from error


def _free_space(target: Path) -> None:
    """Delete fingerprints, then what Cargo rebuilds without them.

    A build script whose fingerprint is gone is run again on both layouts, and
    ``OUT_DIR`` is never touched, so a stop anywhere here leaves a target that
    builds. The fingerprints' removal is synced before anything relies on it.

    Raises
    ------
    CleanupError
        If a sync fails.
    OSError
        If something cannot be listed or removed.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise them.
    canonical = target.resolve(strict=True)
    _sync(canonical)
    for entry in canonical.iterdir():
        if holding_state(entry) is not None:
            _sync(entry)
    for parent in _remove_matching(canonical, _FINGERPRINTS):
        _sync(parent)
    _remove_matching(canonical, _BULK)


def _is_own_directory(path: Path) -> bool:
    """Return whether ``path`` is a directory reached without any link.

    Returns
    -------
    bool
        Whether it is one.
    """
    return path.is_dir() and path.resolve() == path


def _remove_matching(root: Path, patterns: tuple[str, ...]) -> set[Path]:
    """Remove the directories that match, without following links.

    Returns
    -------
    set[pathlib.Path]
        The directories they were in.
    """
    parents: set[Path] = set()
    for pattern in patterns:
        for found in list(root.glob(pattern)):
            # ``build/<name>`` is a package's own directory, whatever its name.
            is_package = found.parent.name == "build"
            # A wildcard follows links; a resolved path that differs used one.
            if not is_package and _is_own_directory(found):
                shutil.rmtree(found)
                parents.add(found.parent)
    return parents
