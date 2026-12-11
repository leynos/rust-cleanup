"""Stable unit digests and advisory sidecar publication.

The registry names each lock file by a digest of its managed unit. A ``.unit``
sidecar records the readable path beside that digest so an operator can
resolve the identifier without recomputing hashes. The sidecar is advisory:
publishing it atomically either exposes the complete path or nothing, and a
failure never makes the lock unsafe.
"""

import contextlib
import hashlib
import os
import secrets
import typing as typ

from rust_cleanup.atomic_publish import (
    link_into_place,
    open_temporary,
    write_all,
)

if typ.TYPE_CHECKING:
    from pathlib import Path

UNIT_SUFFIX = ".unit"


def digest(unit: Path) -> str:
    """Return the stable digest naming one managed unit.

    Returns
    -------
    str
        Hex-encoded SHA-256 of the canonical unit path bytes.
    """
    return hashlib.sha256(os.fsencode(str(unit))).hexdigest()


def publish_unit(
    directory: Path, unit: Path, *, directory_fd: int | None = None
) -> bool:
    """Record ``unit`` beside its digest, once and never round-robin.

    Publication is advisory and best-effort: no failure escapes, because the
    lock remains safe without a resolvable sidecar. When ``directory_fd`` is
    supplied, every entry is created relative to that validated descriptor.

    Returns
    -------
    bool
        Whether the sidecar is present after the call, either newly linked or
        already published by an earlier holder.
    """
    sidecar = directory / f"{digest(unit)}{UNIT_SUFFIX}"
    temporary = sidecar.with_name(
        f".{sidecar.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp"
    )
    descriptor = open_temporary(directory_fd, temporary)
    if descriptor is None:
        return False
    written = False
    published = False
    try:
        written = write_all(descriptor, os.fsencode(str(unit)) + b"\n")
        if written:
            os.fsync(descriptor)
    except OSError:
        written = False
    finally:
        # A close failure says nothing about the lock's safety, and it must
        # not escape to the caller, which has just opened the lock descriptor.
        with contextlib.suppress(OSError):
            os.close(descriptor)
        if written:
            published = link_into_place(temporary, sidecar, directory_fd)
        with contextlib.suppress(OSError):
            if directory_fd is None:
                temporary.unlink()
            else:
                os.unlink(temporary, dir_fd=directory_fd)
    return published
