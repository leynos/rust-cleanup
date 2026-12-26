"""Find the ``mountinfo`` entry of the mount that holds a directory.

The entry is matched by mount ID. A device number does not work: a btrfs
subvolume reports one of its own, which no entry lists.
"""

import os
from pathlib import Path

MOUNTINFO = Path("/proc/self/mountinfo")


def mount_id(descriptor: int) -> int:
    """Read the ID of the mount an open descriptor is on.

    Returns
    -------
    int
        The first field of that mount's ``mountinfo`` entry.
    """
    info = Path(f"/proc/self/fdinfo/{descriptor}").read_text("utf-8")
    return int(info.split("mnt_id:")[1].split()[0])


def entry(wanted: int, mountinfo: str) -> list[str] | None:
    """Pick the one entry with a mount ID.

    Returns
    -------
    list[str] | None
        Its fields, or ``None`` unless exactly one entry has the ID.
    """
    fields = [line.split() for line in mountinfo.splitlines()]
    matched = [found for found in fields if found and found[0] == str(wanted)]
    return matched[0] if len(matched) == 1 else None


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
        wanted = mount_id(descriptor)
    finally:
        os.close(descriptor)
    found = entry(wanted, MOUNTINFO.read_text("utf-8"))
    if found is None:
        msg = f"no single mountinfo entry for mount {wanted}"
        raise ValueError(msg)
    return found[found.index("-") + 1]
