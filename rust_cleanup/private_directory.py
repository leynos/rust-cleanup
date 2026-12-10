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
        group or other permissions.
    """
    try:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        status = directory.lstat()
    except OSError:
        return False
    if not stat.S_ISDIR(status.st_mode) or status.st_uid != os.geteuid():
        return False
    if is_private_directory(directory):
        return True
    try:
        directory.chmod(0o700)
    except OSError:
        return False
    return is_private_directory(directory)
