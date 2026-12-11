"""Write one private file and link it into place atomically.

The lease registry, its version marker, and advisory sidecars publish small
files that either appear complete or not at all. This module owns the byte
loop and the exclusive link, with optional directory-relative operation so a
validated registry descriptor anchors every entry.
"""

import os
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path


def open_temporary(directory_fd: int | None, name: Path | str) -> int | None:
    """Create one exclusive private temporary file.

    Returns
    -------
    int | None
        The descriptor, or ``None`` when the entry cannot be created.
    """
    try:
        return os.open(
            name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=directory_fd,
        )
    except OSError:
        return None


def write_all(descriptor: int, data: bytes) -> bool:
    """Write every byte of ``data`` to ``descriptor``.

    Returns
    -------
    bool
        Whether the complete value was written.
    """
    offset = 0
    while offset < len(data):
        try:
            written = os.write(descriptor, data[offset:])
        except OSError:
            return False
        if written <= 0:
            return False
        offset += written
    return True


def link_into_place(temporary: Path, final: Path, directory_fd: int | None) -> bool:
    """Link the complete temporary file to ``final``.

    Returns
    -------
    bool
        Whether the final entry exists, including when an earlier publisher
        already created it.
    """
    try:
        if directory_fd is None:
            os.link(temporary, final)
        else:
            os.link(
                temporary.name,
                final.name,
                src_dir_fd=directory_fd,
                dst_dir_fd=directory_fd,
            )
    except FileExistsError:
        return True
    except OSError:
        return False
    return True
