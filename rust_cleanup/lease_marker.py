"""Version marker for the build-tree lease registry.

The marker distinguishes a compatible registry from one written by another
version or another tool. It is published atomically and read through a
non-blocking, no-follow descriptor, so a concurrent creator or a substituted
special file cannot block or mislead a cleanup or launch.
"""

import contextlib
import os
import stat
import tempfile
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

MARKER_NAME = "registry-v1"
MARKER_CONTENT = "rust-cleanup lease registry version 1\n"


def open_regular_file(
    path: Path, *, require_owner: bool = False
) -> tuple[int, os.stat_result] | None:
    """Open a regular file without following links or blocking.

    Returns
    -------
    tuple[int, os.stat_result] | None
        The descriptor and its status, or ``None`` when the entry is unsafe.

    Raises
    ------
    FileNotFoundError
        If the entry does not exist.
    """
    try:
        descriptor = os.open(
            path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        )
    except FileNotFoundError:
        raise
    except OSError:
        return None
    try:
        status = os.fstat(descriptor)
    except OSError:
        os.close(descriptor)
        return None
    is_regular = stat.S_ISREG(status.st_mode)
    owned = not require_owner or status.st_uid == os.geteuid()
    if not is_regular or not owned:
        os.close(descriptor)
        return None
    return descriptor, status


def read_marker(marker: Path) -> str | None:
    """Read the version marker without following links or blocking.

    A FIFO or device at the marker path can block an ordinary open. The
    non-blocking, no-follow descriptor is validated as a regular file before
    anything is read.

    Returns
    -------
    str | None
        The marker content, or ``None`` when it is absent or unusable.
    """
    try:
        opened = open_regular_file(marker)
    except FileNotFoundError:
        return None
    if opened is None:
        return None
    descriptor, _status = opened
    try:
        data = os.read(descriptor, len(MARKER_CONTENT.encode()) + 1)
    except OSError:
        return None
    finally:
        os.close(descriptor)
    try:
        return data.decode("utf-8")
    except UnicodeError:
        return None


def create_marker(marker: Path) -> bool:
    """Publish the version marker atomically, accepting a concurrent creator.

    The content is written and synchronized in a private temporary file, then
    linked into place only if no marker exists. A concurrent creator therefore
    either sees a complete marker or wins the link itself; a partially written
    marker is never visible.

    Returns
    -------
    bool
        Whether the marker now has this version's content.
    """
    try:
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{marker.name}.", dir=marker.parent
        )
    except OSError:
        return False
    try:
        try:
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as marker_file:
                descriptor = -1
                marker_file.write(MARKER_CONTENT)
                marker_file.flush()
                os.fsync(marker_file.fileno())
        except OSError:
            return False
        try:
            os.link(temporary_name, marker)
        except FileExistsError:
            pass
        except OSError:
            return False
    finally:
        if descriptor >= 0:
            with contextlib.suppress(OSError):
                os.close(descriptor)
        with contextlib.suppress(FileNotFoundError):
            (marker.parent / temporary_name).unlink()
    return read_marker(marker) == MARKER_CONTENT
