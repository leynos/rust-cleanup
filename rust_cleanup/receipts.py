"""Bounded local decision receipts for cleanup candidates.

The exported telemetry schema deliberately carries aggregate counters and no
target paths. An operator investigating a skip or a deletion still needs to
know which candidate was decided, in which mode, and why, so each sweep also
writes a private local receipt beside its persisted state. A receipt line
names the sweep, the candidate path, the selected mode, and one bounded
decision token. It never carries command lines, environment contents, or raw
exception text. Receipts are bounded in both directions: one file per sweep is
capped at a fixed number of bytes, and only a fixed number of sweep files is
retained. Writing one can fail without endangering cleanup, so a failure warns
once and disables receipts for that sweep rather than raising.
"""

import contextlib
import dataclasses
import json
import operator
import os
import re
import typing as typ

from rust_cleanup.diagnostics import (
    DECISION_DELETED,
    DECISION_DELETION_FAILED,
    DECISION_RECOVERY_WATERMARK,
    DECISION_TARGET_UNRESOLVED,
    DECISION_WOULD_DELETE,
    PROTECT_ACTIVE_BUILD,
    PROTECT_CARGO_LOCK,
    PROTECT_EVIDENCE_LOST,
    PROTECT_LEASE_HELD,
    PROTECT_LEASE_UNKNOWN,
    PROTECT_MOUNT_POINT,
    PROTECT_MOUNT_UNKNOWN,
    PROTECT_PATH_REPLACED,
    PROTECT_PATH_UNIDENTIFIED,
    PROTECT_RECENT,
    PROTECT_REVALIDATION_CHANGED,
    PROTECT_UNKNOWN_ACTIVITY,
    PROTECT_USAGE_UNAVAILABLE,
    REMOVAL_DECISIONS,
)
from rust_cleanup.private_directory import prepare_private_directory

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

RECEIPT_DIR_NAME = "receipts"
RECEIPT_SUFFIX = ".jsonl"
DEFAULT_MAX_BYTES = 1 << 20
DEFAULT_KEEP_FILES = 32
_MAX_RECEIPT_FILES = 100

DECISIONS = frozenset({
    *REMOVAL_DECISIONS,
    DECISION_DELETED,
    DECISION_WOULD_DELETE,
    DECISION_DELETION_FAILED,
    DECISION_TARGET_UNRESOLVED,
    DECISION_RECOVERY_WATERMARK,
    PROTECT_ACTIVE_BUILD,
    PROTECT_CARGO_LOCK,
    PROTECT_UNKNOWN_ACTIVITY,
    PROTECT_REVALIDATION_CHANGED,
    PROTECT_RECENT,
    PROTECT_EVIDENCE_LOST,
    PROTECT_USAGE_UNAVAILABLE,
    PROTECT_LEASE_HELD,
    PROTECT_LEASE_UNKNOWN,
    PROTECT_MOUNT_POINT,
    PROTECT_MOUNT_UNKNOWN,
    PROTECT_PATH_REPLACED,
    PROTECT_PATH_UNIDENTIFIED,
})

MODES = frozenset({"normal", "pressure", "critical", "unknown"})
_SWEEP_TOKEN = re.compile(r"\A[a-z][a-z0-9_]{0,31}\Z")
_RECEIPT_VERSION = 1


def _receipt_files(directory: Path) -> cabc.Iterable[Path]:
    """Return the receipt files in ``directory``.

    Returns
    -------
    collections.abc.Iterable[pathlib.Path]
        The matching ``.jsonl`` entries.
    """
    return directory.glob(f"*{RECEIPT_SUFFIX}")


def _prunable_receipts(directory: Path, keep_files: int) -> list[Path]:
    """Return the oldest receipt entries that pruning should remove.

    Unreadable entries, such as a dangling link, are skipped so one bad entry
    cannot disable retention for the whole directory. One slot is reserved for
    the file about to be opened, keeping the total within ``keep_files``.

    Returns
    -------
    list[pathlib.Path]
        Receipt paths beyond the retained newest files.
    """
    try:
        entries = list(_receipt_files(directory))
    except OSError:
        return []
    readable: list[tuple[float, Path]] = []
    for path in entries:
        try:
            readable.append((path.stat().st_mtime, path))
        except OSError:
            continue
    readable.sort(key=operator.itemgetter(0), reverse=True)
    return [path for _mtime, path in readable[max(keep_files - 1, 0) :]]


def _is_bounded(sweep_id: str, mode: str, decision: str) -> bool:
    """Report whether all fixed fields are inside their vocabularies.

    Returns
    -------
    bool
        Whether the values may be written.
    """
    return (
        bool(_SWEEP_TOKEN.fullmatch(sweep_id))
        and mode in MODES
        and decision in DECISIONS
    )


class ReceiptPort(typ.Protocol):
    """Record one bounded local decision receipt."""

    def record(self, *, sweep_id: str, mode: str, decision: str, path: Path) -> None:
        """Write one decision entry, or disable receipts after a failure.

        Parameters
        ----------
        sweep_id : str
            Bounded per-invocation token tying the entries to one sweep.
        mode : str
            Selected retention mode: ``normal``, ``pressure``, or ``critical``.
        decision : str
            One bounded decision token such as ``lease-held`` or ``deleted``.
        path : pathlib.Path
            Candidate the decision applies to.
        """


@dataclasses.dataclass(slots=True)
class LocalReceipts:
    """Write size- and retention-bounded private receipt files.

    Attributes
    ----------
    directory : pathlib.Path
        Private directory holding one ``.jsonl`` file per sweep.
    warn : collections.abc.Callable[[str], None]
        Sink for the one bounded warning a receipt failure produces.
    max_bytes : int
        Maximum bytes written to one sweep's receipt file.
    keep_files : int
        Number of newest sweep receipt files retained.
    """

    directory: Path
    warn: cabc.Callable[[str], None]
    max_bytes: int = DEFAULT_MAX_BYTES
    keep_files: int = DEFAULT_KEEP_FILES
    _descriptor: int = dataclasses.field(default=-1, init=False)
    _written: int = dataclasses.field(default=0, init=False)
    _truncated: bool = dataclasses.field(default=False, init=False)
    _failed: bool = dataclasses.field(default=False, init=False)
    _closed: bool = dataclasses.field(default=False, init=False)
    _pruned: bool = dataclasses.field(default=False, init=False)
    _sweep_id: str = dataclasses.field(default="", init=False)
    _seen: set[bytes] = dataclasses.field(default_factory=set, init=False)

    def record(self, *, sweep_id: str, mode: str, decision: str, path: Path) -> None:
        """Write one bounded receipt line.

        Parameters
        ----------
        sweep_id : str
            Bounded per-invocation token tying the entries to one sweep.
        mode : str
            Selected retention mode.
        decision : str
            One bounded decision token.
        path : pathlib.Path
            Candidate the decision applies to.
        """
        if self._failed or self._closed:
            return
        if not _is_bounded(sweep_id, mode, decision):
            return
        line = self._encode(sweep_id, mode, decision, path)
        if line is None or line in self._seen:
            return
        self._append(line, sweep_id)

    def _append(self, line: bytes, sweep_id: str) -> None:
        """Append one encoded line when it fits and the sink is usable."""
        self._sweep_id = sweep_id
        if not self._within_budget(len(line)):
            return
        if not self._ensure_open(sweep_id):
            return
        if self._write_line(line):
            self._written += len(line)
            self._seen.add(line)

    def close(self) -> None:
        """Close this sweep's receipt descriptor without failing the sweep.

        A sweep that wrote receipts would otherwise keep its descriptor open
        until the process exits, which leaks one descriptor per sweep in a
        long-running caller.
        """
        self._closed = True
        if self._descriptor < 0:
            return
        with contextlib.suppress(OSError):
            os.close(self._descriptor)
        self._descriptor = -1

    def _write_line(self, line: bytes) -> bool:
        """Write every byte of ``line``, failing receipts on a short write.

        ``os.write`` may write fewer bytes than requested without raising, so
        accepting its return value without checking would interleave a later
        document into an incomplete one.

        Returns
        -------
        bool
            Whether the complete line was written.
        """
        offset = 0
        while offset < len(line):
            try:
                written = os.write(self._descriptor, line[offset:])
            except OSError:
                self._fail()
                return False
            if written <= 0:
                # A zero-byte write is a stalled descriptor, not progress.
                self._fail()
                return False
            offset += written
        return True

    @staticmethod
    def _encode(sweep_id: str, mode: str, decision: str, path: Path) -> bytes | None:
        """Return one UTF-8 JSON line, or ``None`` when it cannot encode.

        Returns
        -------
        bytes | None
            The encoded line, including its newline.
        """
        try:
            document = {
                "version": _RECEIPT_VERSION,
                "sweep": sweep_id,
                "mode": mode,
                "decision": decision,
                "path": str(path),
            }
            return (
                json.dumps(document, ensure_ascii=True, sort_keys=True) + "\n"
            ).encode("utf-8")
        except TypeError, ValueError:
            return None

    def _within_budget(self, line_length: int) -> bool:
        """Account for the line, writing a truncation marker once at the cap.

        Returns
        -------
        bool
            Whether the caller may write its line.
        """
        if self._truncated:
            return False
        truncation = self._truncation_line()
        # Reserve room for the truncation marker, so a receipt that stops
        # early can always say that it did.
        if self._written + line_length + len(truncation) <= self.max_bytes:
            return True
        if self._written + len(truncation) > self.max_bytes:
            self._truncated = True
            return False
        if not self._ensure_open(self._sweep_id):
            return False
        if not self._write_line(truncation):
            return False
        self._written += len(truncation)
        self._truncated = True
        return False

    def _truncation_line(self) -> bytes:
        """Return the encoded marker that closes a truncated receipt.

        Returns
        -------
        bytes
            The marker line, including its newline.
        """
        return (
            json.dumps(
                {
                    "version": _RECEIPT_VERSION,
                    "sweep": self._sweep_id,
                    "truncated": True,
                },
                sort_keys=True,
            )
            + "\n"
        ).encode()

    def _ensure_open(self, sweep_id: str) -> bool:
        """Open this sweep's receipt file and prune older files once.

        Returns
        -------
        bool
            Whether a descriptor is ready for writing.
        """
        if self._closed:
            return False
        if self._descriptor >= 0:
            return True
        if not self._prepare_directory():
            self._fail()
            return False
        if not self._pruned:
            self._prune_old_files()
            self._pruned = True
        self._descriptor = self._open_receipt(sweep_id)
        if self._descriptor < 0:
            self._fail()
            return False
        return True

    def _open_receipt(self, sweep_id: str) -> int:
        """Open a fresh receipt file, suffixing a repeated sweep token.

        Returns
        -------
        int
            The opened descriptor, or ``-1`` when no file could be created.
        """
        for attempt in range(1, _MAX_RECEIPT_FILES + 1):
            suffix = "" if attempt == 1 else f"-{attempt}"
            path = self.directory / f"{sweep_id}{suffix}{RECEIPT_SUFFIX}"
            try:
                return os.open(
                    path,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                    0o600,
                )
            except FileExistsError:
                continue
            except OSError:
                return -1
        return -1

    def _prepare_directory(self) -> bool:
        """Create the private receipt directory and tighten its mode.

        Returns
        -------
        bool
            Whether the directory is usable.
        """
        return prepare_private_directory(self.directory)

    def _prune_old_files(self) -> None:
        """Unlink the oldest receipt files beyond the retention bound."""
        for stale in _prunable_receipts(self.directory, self.keep_files):
            try:
                stale.unlink()
            except OSError:
                continue

    def _fail(self) -> None:
        """Warn once and disable further receipt writes for this sweep."""
        if self._failed:
            return
        self._failed = True
        if self._descriptor >= 0:
            with contextlib.suppress(OSError):
                os.close(self._descriptor)
            self._descriptor = -1
        self.warn("Warning: cannot write a local cleanup receipt")
