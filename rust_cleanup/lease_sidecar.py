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


def publish_unit(directory: Path, unit: Path) -> None:
    """Record ``unit`` beside its digest, once and never round-robin."""
    sidecar = directory / f"{digest(unit)}{UNIT_SUFFIX}"
    temporary = sidecar.with_name(
        f".{sidecar.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp"
    )
    try:
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
        )
    except OSError:
        return
    published = False
    try:
        published = _write_bytes(descriptor, os.fsencode(str(unit)) + b"\n")
        if published:
            os.fsync(descriptor)
    except OSError:
        published = False
    finally:
        # A close failure says nothing about the lock's safety, and it must
        # not escape to the caller, which has just opened the lock descriptor.
        with contextlib.suppress(OSError):
            os.close(descriptor)
        if published:
            with contextlib.suppress(OSError):
                os.link(temporary, sidecar)
        with contextlib.suppress(OSError):
            temporary.unlink()


def _write_bytes(descriptor: int, data: bytes) -> bool:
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
