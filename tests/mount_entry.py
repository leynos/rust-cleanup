"""Name the filesystem of the mount that holds a directory, by mount ID."""

import os
import typing as typ

from rust_cleanup import atime_mounts
from rust_cleanup.atime_mounts import MOUNTINFO

if typ.TYPE_CHECKING:
    from pathlib import Path


def filesystem_type(directory: Path) -> str:
    """Name the filesystem of the mount that holds a directory.

    Returns
    -------
    str
        The type that the mount's entry gives after its ``-`` field.

    Raises
    ------
    ValueError
        If no single entry has the directory's mount ID.
    """
    descriptor = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        wanted = atime_mounts.mount_id(descriptor)
    finally:
        os.close(descriptor)
    found = atime_mounts.mount_entry(wanted, MOUNTINFO.read_text("utf-8"))
    if found is None:
        msg = f"no single mountinfo entry for mount {wanted}"
        raise ValueError(msg)
    return found[found.index("-") + 1]
