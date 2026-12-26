"""Name the filesystem of the mount that holds a directory, by mount ID."""

import os
import typing as typ

from rust_cleanup import atime_mounts
from rust_cleanup.atime_mounts import MOUNTINFO
from rust_cleanup.mount_table import parse_mount_entries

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
    entries = parse_mount_entries(MOUNTINFO.read_bytes()) or ()
    found = [entry for entry in entries if entry.mount_id == wanted]
    if len(found) != 1:
        msg = f"no single mountinfo entry for mount {wanted}"
        raise ValueError(msg)
    return found[0].filesystem_type.decode()
