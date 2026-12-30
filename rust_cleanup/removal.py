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
import logging
import secrets
import shutil
import typing as typ

from rust_cleanup.bounded_reads import unheeded
from rust_cleanup.cargo_layout import CACHEDIR_TAG, CARGO_INFO, is_profile_tree
from rust_cleanup.durability import (
    discard,
    empty_holding,
    move_into,
    remove_emptied,
    write_marker,
)
from rust_cleanup.errors import CleanupError
from rust_cleanup.freeing import free_rebuildable_space
from rust_cleanup.holding import HOLDING_PREFIX, MARKER_NAME, is_holding

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

_LOGGER = logging.getLogger(__name__)

IDENTITY_FILES = frozenset({CACHEDIR_TAG, CARGO_INFO})

# Holding needs new directory entries, which a full disk or quota refuses
# although deleting would still work. Every other failure stops the removal.
_FULL = frozenset({errno.ENOSPC, errno.EDQUOT})

# Moving order by what :func:`~rust_cleanup.cargo_layout.is_profile_tree` says.
_ORDER = {False: 0, True: 1, None: 2}


def delete_directory(
    directory: Path, *, warn: cabc.Callable[[str], None] = _LOGGER.warning
) -> bool:
    """Remove a target directory or raise :class:`CleanupError`.

    No lease or mount check is made; the caller must make them.

    Parameters
    ----------
    directory : pathlib.Path
        Target directory to remove.
    warn : collections.abc.Callable[[str], None]
        Told, before it happens, that a full disk means deleting in place.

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
        if not finish_target(directory, _hold_or_free(directory, warn)):
            msg = f"failed to delete {directory}: new output appeared during removal"
            raise CleanupError(msg)
    except (OSError, shutil.Error) as error:
        msg = f"failed to delete {directory}: {error}"
        raise CleanupError(msg) from error
    return True


def delete_leftover(holding: Path, *, take_target: bool) -> bool:
    """Delete what a stopped removal left held, without any check.

    This is the default :class:`~rust_cleanup.filesystem.LeftoverDeleter`. The
    caller must hold the target's exclusive lease, and must pass ``take_target``
    as false for a scan root.

    Parameters
    ----------
    holding : pathlib.Path
        Holding directory with a complete marker.
    take_target : bool
        Whether the target goes too, if nothing else is left in it.

    Returns
    -------
    bool
        Whether the target was removed.

    Raises
    ------
    CleanupError
        If what is held, or the target, cannot be removed.
    """
    try:
        if take_target:
            return finish_target(holding.parent, holding)
        discard(holding)
    except (OSError, shutil.Error) as error:
        msg = f"failed to delete {holding}: {error}"
        raise CleanupError(msg) from error
    return False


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
    empty_holding(holding)
    names = {path.name for path in target.iterdir()}
    is_finished = not names - IDENTITY_FILES - {holding.name}
    if is_finished:
        for name in IDENTITY_FILES:
            (target / name).unlink(missing_ok=True)
    remove_emptied(holding, (MARKER_NAME,))
    if is_finished:
        target.rmdir()
    return is_finished


def _hold(target: Path) -> Path:
    """Move every entry but the identity files into a new holding directory.

    Profiles go after everything else, so an unmarked target keeps its evidence
    while anything bulky is still visible. An entry that cannot be inspected may
    be a profile, so it goes last of all.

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
        key=lambda path: (_ORDER[is_profile_tree(path)], path.name),
    )
    holding = target / f"{HOLDING_PREFIX}{secrets.token_hex(8)}"
    holding.mkdir(mode=0o700)
    try:
        write_marker(holding)
    except OSError, CleanupError:
        (holding / MARKER_NAME).unlink(missing_ok=True)
        holding.rmdir()
        raise
    for entry in entries:
        # Another removal's holding directory is finished, never moved.
        if is_holding(entry, unheeded):
            discard(entry)
            continue
        try:
            move_into(entry, holding)
        except OSError as error:
            if error.errno in _FULL:
                raise
            _delete_held_and_fail(holding, entry, error)
    return holding


def _delete_held_and_fail(holding: Path, entry: Path, error: OSError) -> typ.NoReturn:
    """Delete what was already held, then fail naming the entry that stayed.

    What moved was approved for deletion and each entry is whole. The entry that
    could not move is left as it is, empty or not.

    Raises
    ------
    CleanupError
        Always, unless deleting what is held fails first.
    """
    discard(holding)
    msg = f"failed to delete {entry.parent}: cannot move {entry.name}: {error}"
    raise CleanupError(msg) from error


def _hold_or_free(target: Path, warn: cabc.Callable[[str], None]) -> Path:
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
    warn(f"Warning: no room to hold {target}; deleting rebuildable output in place")
    free_rebuildable_space(target)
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
