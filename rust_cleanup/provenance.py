"""Durable records of positively verified Cargo output directories.

A partially cleaned directory may retain only one validated artefact family, and
a directory that is *known* to have been Cargo output when it was verified is a
stronger claim than a layout heuristic. This module stores that claim.

A record is not a deletion permit. It is consulted only as one evidence unit,
and only after revalidation proves the recorded directory is still the live one:

1. The recorded canonical path must equal the live canonical path, so a record
   for ``/work/target`` cannot authorize deleting ``/work/target`` after that
   path is replaced by a link to somewhere else.
2. The live generation-bearing identity must equal the recorded identity, so a
   recreated directory - even one that reuses the inode number - is a mismatch.
3. The live tree must still carry at least one validated family, so a record
   whose output has been wiped does not keep a path alive by itself.
4. Every fallback veto and the Git rule still apply; the record supplements the
   classifier and bypasses no safeguard.

Records live in a private, owner-only directory beside the persisted mode state,
one file per canonical path digest, and are written atomically so a failed
enrollment leaves nothing behind. A record is retired when it is stale: an
unreadable or malformed record is ignored, and a record whose directory is gone
or has been replaced is no longer matched and is rewritten by the next
successful verification.
"""

import dataclasses
import typing as typ

from rust_cleanup.provenance_identity import DirectoryIdentity, directory_identity

if typ.TYPE_CHECKING:
    from pathlib import Path


@dataclasses.dataclass(frozen=True, slots=True)
class OutputRecord:
    """One positively verified Cargo output directory.

    Attributes
    ----------
    path : Path
        Canonical path of the verified directory.
    device : int
        Device the directory resides on.
    inode : int
        Inode number recorded when the directory was verified.
    generation : int
        Inode generation recorded when the directory was verified. Together
        with ``inode`` this detects a replaced directory even when the inode
        number is reused.
    """

    path: Path
    device: int
    inode: int
    generation: int


@dataclasses.dataclass(frozen=True, slots=True)
class RecordCheck:
    """Outcome of revalidating a record against its live directory.

    Attributes
    ----------
    matched : bool
        Whether the record still describes the live directory.
    reason : str | None
        ``None`` when matched, otherwise a fixed reason: ``absent``,
        ``missing``, ``path-changed``, ``identity-changed``, or ``unreadable``.
    """

    matched: bool
    reason: str | None = None


RECORD_ABSENT = "absent"
RECORD_MISSING = "missing"
RECORD_PATH_CHANGED = "path-changed"
RECORD_IDENTITY_CHANGED = "identity-changed"
RECORD_UNREADABLE = "unreadable"


def record_for(
    directory: Path, identity: DirectoryIdentity | None = None
) -> OutputRecord | None:
    """Return a record for ``directory``, or ``None`` when it cannot be made.

    Parameters
    ----------
    directory : pathlib.Path
        Directory that has just been verified as Cargo output.
    identity : DirectoryIdentity | None, default=None
        Identity already read by the caller, or ``None`` to read it here.

    Returns
    -------
    OutputRecord | None
        The record, or ``None`` when the path cannot be canonicalized or the
        filesystem cannot supply a generation-bearing identity. ``None`` means
        "cannot be recorded", never "matches anything".
    """
    try:
        canonical = directory.resolve(strict=True)
    except OSError, RuntimeError:
        return None
    found = identity or directory_identity(canonical)
    if found is None:
        return None
    return OutputRecord(canonical, found.device, found.inode, found.generation)


def resolve_strict(path: Path) -> Path | None:
    """Return the canonical form of ``path``, or ``None`` when it cannot resolve.

    This is the seam the revalidation contracts script, so the rule's precedence
    can be exercised without constructing a filesystem that fails in a
    particular way.

    Parameters
    ----------
    path : pathlib.Path
        Path to canonicalize.

    Returns
    -------
    pathlib.Path | None
        The canonical path, or ``None`` when it does not resolve.
    """
    try:
        return path.resolve(strict=True)
    except OSError, RuntimeError:
        return None


def revalidate(record: OutputRecord | None, directory: Path) -> RecordCheck:
    """Revalidate ``record`` against the live ``directory``.

    A record is only usable while every recorded fact still holds: the canonical
    path is the same, the device matches, and the generation-bearing identity
    matches. A recreated directory that reuses the inode number has a different
    generation, so it is a mismatch rather than a match.

    Parameters
    ----------
    record : OutputRecord | None
        Stored record, or ``None`` when none exists.
    directory : pathlib.Path
        Live candidate directory.

    Returns
    -------
    RecordCheck
        Whether the record still describes the live directory, and if not why.

    Examples
    --------
    >>> revalidate(None, Path("/nonexistent")).reason
    'absent'
    """
    if record is None:
        return RecordCheck(matched=False, reason=RECORD_ABSENT)
    canonical = resolve_strict(directory)
    if canonical is None:
        return RecordCheck(matched=False, reason=RECORD_MISSING)
    if canonical != record.path:
        return RecordCheck(matched=False, reason=RECORD_PATH_CHANGED)
    live = directory_identity(canonical)
    if live is None:
        return RecordCheck(matched=False, reason=RECORD_UNREADABLE)
    if (live.device, live.inode, live.generation) != (
        record.device,
        record.inode,
        record.generation,
    ):
        return RecordCheck(matched=False, reason=RECORD_IDENTITY_CHANGED)
    return RecordCheck(matched=True)
