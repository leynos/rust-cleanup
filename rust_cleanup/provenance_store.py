"""Atomic storage of provenance records in one private directory.

Records are one small JSON document per canonical path digest, written to a
private temporary file and linked into place, so a reader observes either the
previous record or a complete new one. The directory is owner-only, like the
lease registry and the receipt directory, and the record file name is a digest
so the directory listing never carries a candidate path.

The store is the I/O half of provenance. The record value, its encoding, and the
revalidation rule live in :mod:`rust_cleanup.provenance`, which this module
imports rather than reimplements.
"""

import contextlib
import json
import os
import secrets
import typing as typ
from pathlib import Path

from rust_cleanup.atomic_publish import open_temporary, write_all
from rust_cleanup.bounded_reads import opened_regular, unheeded
from rust_cleanup.lease_sidecar import digest
from rust_cleanup.private_directory import (
    is_trusted_private_directory,
    open_private_directory,
    prepare_private_directory,
)
from rust_cleanup.provenance import (
    RECORD_IDENTITY_CHANGED,
    RECORD_MISSING,
    OutputRecord,
    record_for,
    revalidate,
)
from rust_cleanup.provenance_identity import directory_identity
from rust_cleanup.state import default_state_path

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.provenance_identity import DirectoryIdentity

PROVENANCE_DIR_NAME = "provenance"
RECORD_SUFFIX = ".json"
_RECORD_VERSION = 1
_MAX_RECORD_BYTES = 8 << 10


def default_provenance_path() -> Path:
    """Return the provenance directory beside the persisted cleanup state.

    Returns
    -------
    pathlib.Path
        A per-user directory outside the default scan roots.
    """
    return default_state_path().parent / PROVENANCE_DIR_NAME


def _record_name(canonical: Path) -> str:
    """Return the file name holding ``canonical``'s record.

    Returns
    -------
    str
        A digest-derived name, so a path never appears in the directory listing.
    """
    return f"{digest(canonical)}{RECORD_SUFFIX}"


def _encode(record: OutputRecord) -> bytes:
    """Return the JSON bytes for one record.

    Returns
    -------
    bytes
        A newline-terminated UTF-8 document.
    """
    document = {
        "version": _RECORD_VERSION,
        "path": str(record.path),
        "device": record.device,
        "inode": record.inode,
        "generation": record.generation,
    }
    return (json.dumps(document, sort_keys=True) + "\n").encode("utf-8")


def _decoded_document(data: bytes) -> object | None:
    """Return the decoded JSON document, or ``None`` when it cannot be read.

    Returns
    -------
    object | None
        The decoded document, or ``None`` for malformed UTF-8 or JSON. The
        value may still be of any JSON type; callers check its shape.
    """
    try:
        return json.loads(data.decode("utf-8"))
    except UnicodeError, ValueError, RecursionError:
        # RecursionError covers a record nested deeply enough to trip the
        # decoder while staying under the byte cap; it is as malformed as any
        # other unparsable document.
        return None


def _record_fields(document: object) -> dict[str, str | int] | None:
    """Return the validated fields of a record document, or ``None``.

    Returns
    -------
    dict[str, str | int] | None
        The document as a typed mapping of path, device, inode, and generation
        when it is a current-version object carrying a non-empty path and three
        non-boolean integers, otherwise ``None``.
    """
    if not isinstance(document, dict):
        return None
    if document.get("version") != _RECORD_VERSION:
        return None
    path = document.get("path")
    if not isinstance(path, str) or not path:
        return None
    fields: dict[str, str | int] = {"path": path}
    for name in ("device", "inode", "generation"):
        value = document.get(name)
        if isinstance(value, bool) or not isinstance(value, int):
            return None
        fields[name] = value
    return fields


def _decode(data: bytes) -> OutputRecord | None:
    """Return the record in ``data``, or ``None`` when it is not valid.

    Returns
    -------
    OutputRecord | None
        The decoded record, or ``None`` for a malformed document. A record is
        rejected whole, never partially applied.
    """
    fields = _record_fields(_decoded_document(data))
    if fields is None:
        return None
    return OutputRecord(
        Path(typ.cast("str", fields["path"])),
        typ.cast("int", fields["device"]),
        typ.cast("int", fields["inode"]),
        typ.cast("int", fields["generation"]),
    )


class ProvenanceStore:
    """Read, write, and retire provenance records in one private directory.

    Attributes
    ----------
    directory : pathlib.Path
        Private directory holding one record file per canonical path digest.
    """

    def __init__(self, directory: Path | None = None) -> None:
        """Bind the provenance directory, defaulting beside the mode state.

        Parameters
        ----------
        directory : pathlib.Path | None, default=None
            Provenance directory. ``None`` selects
            :func:`default_provenance_path`.
        """
        self.directory = directory or default_provenance_path()

    def read(self, directory: Path) -> OutputRecord | None:
        """Return the stored record for ``directory``, if any.

        Parameters
        ----------
        directory : pathlib.Path
            Candidate whose record is looked up.

        Returns
        -------
        OutputRecord | None
            The record, or ``None`` when it is absent, unreadable, or malformed.
            A malformed record is ignored rather than raising, because a stale
            file must never block a sweep.
        """
        if not is_trusted_private_directory(self.directory):
            # A record in a directory another account can write is not evidence:
            # it could have been planted. The write path already refuses such a
            # directory, so read applies the same rule.
            return None
        try:
            canonical = directory.resolve(strict=False)
        except OSError, RuntimeError:
            return None
        path = self.directory / _record_name(canonical)
        with opened_regular(path, unheeded) as descriptor:
            if descriptor is None:
                return None
            try:
                data = os.read(descriptor, _MAX_RECORD_BYTES + 1)
            except OSError:
                return None
        if len(data) > _MAX_RECORD_BYTES:
            return None
        return _decode(data)

    def enrol(
        self, directory: Path, identity: DirectoryIdentity | None = None
    ) -> OutputRecord | None:
        """Record ``directory`` as verified output, if it can be identified.

        Enrolment is idempotent: a matching record is left untouched, and a
        mismatched one is replaced only by a complete successful write. A failed
        write leaves the previous record, and never a partial one, because the
        content is written to a private temporary file and linked into place.

        Parameters
        ----------
        directory : pathlib.Path
            Directory just verified as Cargo output.
        identity : DirectoryIdentity | None, default=None
            The identity a caller already verified, or ``None`` to read it now.
            Passing it ties the record to the directory the caller checked, so
            a replacement between the check and this call is not recorded.

        Returns
        -------
        OutputRecord | None
            The record now stored, or ``None`` when the directory cannot be
            identified or the record cannot be written.
        """
        record = record_for(directory, identity)
        if record is None:
            return None
        if identity is not None:
            # The caller verified this identity, but ``record_for`` resolved the
            # path again. Refuse when the live directory no longer matches, so a
            # swap during the read never becomes a record.
            live = directory_identity(record.path)
            if live is None or (
                live.device,
                live.inode,
                live.generation,
            ) != (identity.device, identity.inode, identity.generation):
                return None
        existing = self.read(record.path)
        if existing == record:
            return record
        return record if self._write(record) else None

    def _write(self, record: OutputRecord) -> bool:
        """Publish one record atomically inside the private directory.

        Returns
        -------
        bool
            Whether the record is present with the intended content afterwards.
        """
        if not prepare_private_directory(self.directory):
            return False
        descriptor = open_private_directory(self.directory)
        if descriptor is None:
            return False
        temporary = f".{_record_name(record.path)}.{secrets.token_hex(8)}.tmp"
        try:
            return self._publish(descriptor, temporary, record)
        finally:
            with contextlib.suppress(OSError):
                os.close(descriptor)

    def _publish(self, descriptor: int, temporary: str, record: OutputRecord) -> bool:
        """Write ``record`` to a temporary file and replace the final name.

        Returns
        -------
        bool
            Whether the final record now holds the intended content.
        """
        encoded = _encode(record)
        if len(encoded) > _MAX_RECORD_BYTES:
            # A path long enough to exceed the cap after JSON escaping cannot
            # round-trip through ``read``, so it is never published.
            return False
        handle = open_temporary(descriptor, temporary)
        if handle is None:
            return False
        written = False
        try:
            written = write_all(handle, encoded)
            if written:
                os.fsync(handle)
        except OSError:
            written = False
        finally:
            with contextlib.suppress(OSError):
                os.close(handle)
        final = _record_name(record.path)
        replaced = written and self._replace(temporary, final, descriptor)
        with contextlib.suppress(OSError):
            os.unlink(temporary, dir_fd=descriptor)
        return replaced and self.read(record.path) == record

    @staticmethod
    def _replace(temporary: str, final: str, descriptor: int) -> bool:
        """Atomically replace the final record with the complete temporary file.

        A stale record for a recreated directory occupies the same digest name.
        ``os.replace`` swaps the complete temporary file over it, so the store
        records the new identity rather than leaving the old record to fail
        every later comparison. If the replacement fails, the previous record is
        left in place.

        Returns
        -------
        bool
            Whether the final name now holds the new record.
        """
        try:
            os.replace(temporary, final, src_dir_fd=descriptor, dst_dir_fd=descriptor)
        except OSError:
            return False
        return True

    def retire(self, directory: Path) -> bool:
        """Remove the record for ``directory``, if one exists.

        Retirement is best-effort and silent: a record that cannot be removed
        is stale rather than dangerous, because revalidation rejects it. The
        return value reports whether a removal actually succeeded, so a caller
        counting retirements does not count a failed unlink.

        Parameters
        ----------
        directory : pathlib.Path
            Candidate whose record is retired.

        Returns
        -------
        bool
            Whether the record file was removed (or was already absent).
        """
        try:
            canonical = directory.resolve(strict=False)
        except OSError, RuntimeError:
            return False
        try:
            (self.directory / _record_name(canonical)).unlink()
        except FileNotFoundError:
            return True
        except OSError:
            return False
        return True


def retire_stale(store: ProvenanceStore, directories: cabc.Iterable[Path]) -> int:
    """Retire records whose directories are gone or no longer match.

    Parameters
    ----------
    store : ProvenanceStore
        Store holding the records.
    directories : collections.abc.Iterable[pathlib.Path]
        Candidate directories whose records are retired.

    Returns
    -------
    int
        How many records were retired.
    """
    retired = 0
    for directory in directories:
        check = revalidate(store.read(directory), directory)
        reason = check.reason
        if reason in {RECORD_MISSING, RECORD_IDENTITY_CHANGED} and store.retire(
            directory
        ):
            retired += 1
    return retired
