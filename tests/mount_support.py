"""Scripted mount tables shared by the mount-point suites.

The suites point the mount adapter at a file of their own, so they can describe
any mount arrangement without mounting anything.
"""

import os
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

_ESCAPED = {0x20: b"\\040", 0x09: b"\\011", 0x0A: b"\\012", 0x5C: b"\\134"}


def escape(path: bytes) -> bytes:
    r"""Escape ``path`` the way the kernel writes it in ``mountinfo``.

    Parameters
    ----------
    path : bytes
        Raw path.

    Returns
    -------
    bytes
        The path with space, tab, newline and backslash written in octal.

    Examples
    --------
    >>> escape(b"/a b")
    b'/a\\040b'
    """
    return b"".join(_ESCAPED.get(byte, bytes((byte,))) for byte in path)


def mount_line(point: Path | str | bytes, *, optional: bytes = b"shared:1 ") -> bytes:
    r"""Return one ``mountinfo`` line mounting a file system at ``point``.

    Parameters
    ----------
    point : pathlib.Path | str | bytes
        Mount point, unescaped.
    optional : bytes, default=b"shared:1 "
        Optional fields, each followed by one space; empty for none.

    Returns
    -------
    bytes
        The line, ending in a newline.

    Examples
    --------
    >>> mount_line("/mnt", optional=b"")
    b'36 35 8:1 / /mnt rw,relatime - ext4 /dev/sda1 rw\n'
    """
    return (
        b"36 35 8:1 / "
        + escape(os.fsencode(point))
        + b" rw,relatime "
        + optional
        + b"- ext4 /dev/sda1 rw\n"
    )


def write_table(path: Path, *points: Path | str | bytes) -> Path:
    """Write a table holding the root mount and one mount per point.

    Parameters
    ----------
    path : pathlib.Path
        File to write.
    *points : pathlib.Path | str | bytes
        Further mount points.

    Returns
    -------
    pathlib.Path
        ``path``.
    """
    path.write_bytes(b"".join(mount_line(point) for point in ("/", *points)))
    return path


def nothing_mounted(_directory: Path) -> str | None:
    """Report that nothing is mounted at or below any directory.

    Parameters
    ----------
    _directory : pathlib.Path
        Directory asked about.

    Returns
    -------
    str | None
        Always ``None``.

    Examples
    --------
    >>> from pathlib import Path
    >>> nothing_mounted(Path("/a")) is None
    True
    """
    return None
