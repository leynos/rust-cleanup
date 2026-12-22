"""Preparation and validation of private, owner-controlled directories.

The lease registry and the local receipt directory are both per-user state
that must not be readable or writable by another account. They share one
rule: the directory is created with mode ``0o700``, must be a real directory
owned by the effective user, and is tightened if an earlier run left it more
permissive.
"""

import os
import stat
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path


def is_private_directory(directory: Path) -> bool:
    """Report whether an existing directory is private and owned.

    Returns
    -------
    bool
        Whether the entry is a real directory owned by this user with no group
        or other permissions.
    """
    try:
        status = directory.lstat()
    except OSError:
        return False
    return (
        stat.S_ISDIR(status.st_mode)
        and status.st_uid == os.geteuid()
        and not status.st_mode & 0o077
    )


def prepare_private_directory(directory: Path) -> bool:
    """Create or tighten one private directory, reporting whether it is usable.

    Parameters
    ----------
    directory : pathlib.Path
        Directory to create or validate.

    Returns
    -------
    bool
        Whether the directory is a real directory owned by this user with no
        group or other permissions, beneath ancestors another account cannot
        rename.
    """
    try:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        status = directory.lstat()
    except OSError:
        return False
    if not stat.S_ISDIR(status.st_mode) or status.st_uid != os.geteuid():
        return False
    if not ancestors_are_trusted(directory):
        return False
    if is_private_directory(directory):
        return True
    try:
        directory.chmod(0o700)
    except OSError:
        return False
    return is_private_directory(directory)


def open_private_directory(directory: Path) -> int | None:
    """Prepare and open one private directory, returning its descriptor.

    Returns
    -------
    int | None
        An ``O_DIRECTORY`` descriptor, or ``None`` when the directory or an
        ancestor is unsafe.
    """
    if not prepare_private_directory(directory):
        return None
    try:
        descriptor = os.open(
            directory,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
        )
    except OSError:
        return None
    status = _owned_directory_status(descriptor)
    if status is None:
        os.close(descriptor)
        return None
    if status.st_mode & 0o077:
        # Another worker may have created the directory before tightening it,
        # so tighten the opened descriptor rather than failing the lease.
        try:
            os.fchmod(descriptor, 0o700)
            status = os.fstat(descriptor)
        except OSError:
            os.close(descriptor)
            return None
    if not _is_private_status(status):
        os.close(descriptor)
        return None
    return descriptor


def _owned_directory_status(descriptor: int) -> os.stat_result | None:
    """Return the status of an open directory this user owns.

    Returns
    -------
    os.stat_result | None
        The status, or ``None`` when it cannot be read or does not qualify.
    """
    try:
        status = os.fstat(descriptor)
    except OSError:
        return None
    owned = stat.S_ISDIR(status.st_mode) and status.st_uid == os.geteuid()
    return status if owned else None


def _is_private_status(status: os.stat_result) -> bool:
    """Report whether an open entry is a private, owner-controlled directory.

    Returns
    -------
    bool
        Whether the entry is a real directory owned by this user with no group
        or other permissions.
    """
    if not stat.S_ISDIR(status.st_mode) or status.st_uid != os.geteuid():
        return False
    return not status.st_mode & 0o077


def ancestors_are_trusted(directory: Path) -> bool:
    """Report whether no ancestor can be renamed by another account.

    An ancestor that others may write to, and that is not sticky, lets a local
    account move the validated registry aside before its lock is opened. Root
    and this user may own the trusted ancestors; a sticky directory such as
    ``/tmp`` is safe because entries there can be renamed only by their owner.

    Returns
    -------
    bool
        Whether every ancestor is owned by root or this user and cannot be
        written by group or other accounts unless it is sticky.
    """
    try:
        resolved = directory.resolve()
    except OSError:
        return False
    for ancestor in resolved.parents:
        try:
            status = ancestor.stat()
        except OSError:
            return False
        if status.st_uid not in {0, os.geteuid()}:
            return False
        writable = status.st_mode & 0o022
        sticky = status.st_mode & stat.S_ISVTX
        if writable and not sticky:
            return False
    return True


def is_trusted_private_directory(directory: Path) -> bool:
    """Report whether a directory is private and no ancestor can rename it.

    This is the read-side counterpart to :func:`prepare_private_directory`: a
    reader that trusts a record must apply both the owner-only rule and the
    ancestor check, so a record cannot be read from a directory another account
    could have swapped into place.

    Returns
    -------
    bool
        Whether the directory is private, owned, and beneath trusted ancestors.
    """
    return is_private_directory(directory) and ancestors_are_trusted(directory)
