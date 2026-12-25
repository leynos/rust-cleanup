"""Stable unit digests and advisory sidecar publication.

The registry names each lock file by a digest of its managed unit. A ``.unit``
sidecar records the readable path beside that digest so an operator can
resolve the identifier without recomputing hashes. Publication reads it, to
leave a right one alone; no lock or deletion decision may depend on it, and
they use the digest alone. The sidecar is advisory: publishing it is
best-effort, something in its place such as a directory stops it, and a failure
never makes the lock unsafe.

Every acquisition publishes, including that of each build started under a
lease, so a sidecar already there and exactly right is left alone, without a
write or a sync. One that another process has just put in place may not have its
name on the disk yet. That is harmless: its bytes were synced before it was
given the name, so after a crash it is either whole or absent. An absent one is
written by the next lease taken on the unit, and until then a sweep locks and
deletes exactly as before.
"""

import contextlib
import enum
import hashlib
import os
import secrets
import stat
import typing as typ

from rust_cleanup.atomic_publish import open_temporary, write_all

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

UNIT_SUFFIX = ".unit"


class Publication(enum.Enum):
    """What became of one publication.

    Attributes
    ----------
    UNCHANGED
        The sidecar was already right, and nothing was written.
    PUBLISHED
        It was written and renamed into place.
    FAILED
        It could not be put in place.
    """

    UNCHANGED = "unchanged"
    PUBLISHED = "published"
    FAILED = "failed"


def digest(unit: Path) -> str:
    """Return the stable digest naming one managed unit.

    Returns
    -------
    str
        Hex-encoded SHA-256 of the canonical unit path bytes.
    """
    return hashlib.sha256(os.fsencode(str(unit))).hexdigest()


def _is_published(
    name: Path | str, content: bytes, *, directory_fd: int | None
) -> bool:
    """Return whether ``name`` is our regular file holding exactly ``content``.

    A link is not followed, and a FIFO is not waited on.

    Returns
    -------
    bool
        ``False`` for anything else, including what cannot be read.
    """
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    try:
        descriptor = os.open(name, flags, dir_fd=directory_fd)
    except OSError:
        return False
    try:
        status = os.fstat(descriptor)
        return (
            stat.S_ISREG(status.st_mode)
            and status.st_uid == os.geteuid()
            # The size too: a read may stop short of the end.
            and status.st_size == len(content)
            and os.read(descriptor, len(content) + 1) == content
        )
    except OSError:
        return False
    finally:
        with contextlib.suppress(OSError):
            os.close(descriptor)


def _replace_with(
    source: Path | str, final: Path | str, content: bytes, directory_fd: int | None
) -> str | None:
    """Write ``content`` to ``source``, sync it, and rename it to ``final``.

    Returns
    -------
    str | None
        ``None`` on success, else the step that failed: ``create``, ``write``,
        ``sync`` or ``replace``. No temporary is left behind.
    """
    descriptor = open_temporary(directory_fd, source)
    if descriptor is None:
        return "create"
    failed: str | None = "write"
    try:
        if write_all(descriptor, content):
            failed = "sync"
            os.fsync(descriptor)
            failed = None
    except OSError:
        pass
    finally:
        # A close failure says nothing about the lock's safety, and it must
        # not escape to the caller, which has just opened the lock descriptor.
        with contextlib.suppress(OSError):
            os.close(descriptor)
    if failed is None:
        try:
            os.replace(source, final, src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
        except OSError:
            failed = "replace"
    if failed is not None:
        with contextlib.suppress(OSError):
            os.unlink(source, dir_fd=directory_fd)
    return failed


def publish_unit(
    directory: Path,
    unit: Path,
    *,
    directory_fd: int | None = None,
    on_failure: cabc.Callable[[str, str], None] | None = None,
) -> Publication:
    """Record ``unit`` beside its digest, unless it is recorded already.

    Publication is advisory and best-effort: no ``OSError`` escapes, because the
    lock remains safe without a resolvable sidecar. When ``directory_fd`` is
    supplied, every entry is named relative to that validated descriptor. A
    sidecar that is not exactly right is replaced in one rename, so a reader
    sees the old file or the whole new one.

    Parameters
    ----------
    directory : pathlib.Path
        Registry directory.
    unit : pathlib.Path
        Managed unit to record.
    directory_fd : int | None, default=None
        Validated descriptor of ``directory``.
    on_failure : collections.abc.Callable[[str, str], None] | None, default=None
        Told the unit's digest and the step that failed, never the path.

    Returns
    -------
    Publication
        Whether the sidecar was left, written, or could not be put in place.
    """
    sidecar = directory / f"{digest(unit)}{UNIT_SUFFIX}"
    content = os.fsencode(str(unit)) + b"\n"
    temporary = sidecar.with_name(
        f".{sidecar.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp"
    )
    # Names relative to the descriptor when there is one, else whole paths.
    source, final = (
        (temporary, sidecar) if directory_fd is None else (temporary.name, sidecar.name)
    )
    if _is_published(final, content, directory_fd=directory_fd):
        return Publication.UNCHANGED
    failed = _replace_with(source, final, content, directory_fd)
    if failed is None:
        return Publication.PUBLISHED
    if on_failure is not None:
        on_failure(digest(unit), failed)
    return Publication.FAILED
