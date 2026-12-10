"""Fault-injection contracts for bounded local receipts.

A failed write, an unusable directory, a full byte budget, and an
unencodable value must all degrade to one bounded warning or a clean stop.
"""

import errno
import os
import typing as typ
from pathlib import Path

import pytest
from receipts_support import decode_receipts

from rust_cleanup import receipts
from rust_cleanup.receipts import LocalReceipts

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@pytest.mark.parametrize(
    "max_bytes",
    [
        pytest.param(None, id="record-line"),
        pytest.param(100, id="truncation-marker"),
    ],
)
def test_a_receipt_write_failure_warns_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    max_bytes: int | None,
) -> None:
    """A failed line or truncation write disables receipts with one warning."""
    warnings: list[str] = []
    options = {} if max_bytes is None else {"max_bytes": max_bytes}
    sink = LocalReceipts(tmp_path / "receipts", warn=warnings.append, **options)

    def refuse_write(*_arguments: object, **_keywords: object) -> int:
        """Fail the way a full disk does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.ENOSPC, "no space")

    monkeypatch.setattr(receipts.os, "write", refuse_write)
    sink.record(
        sweep_id="run_abc123",
        mode="normal",
        decision="deleted",
        path=tmp_path / "target",
    )
    warnings_before = len(warnings)

    sink.record(
        sweep_id="run_abc123",
        mode="normal",
        decision="deleted",
        path=tmp_path / "other",
    )

    assert warnings_before == 1, f"the failure warned {warnings_before} times"
    assert len(warnings) == 1, "a disabled receipt warned again"


def test_a_truncation_marker_that_cannot_fit_stops_cleanly(
    tmp_path: Path,
) -> None:
    """A receipt too small for its marker writes nothing."""
    sink = LocalReceipts(
        tmp_path / "receipts", warn=lambda _message: None, max_bytes=10
    )

    sink.record(
        sweep_id="run_abc123",
        mode="normal",
        decision="deleted",
        path=tmp_path / "target",
    )

    assert not (tmp_path / "receipts").exists(), "a truncation marker was written"


def test_a_receipt_open_failure_warns(tmp_path: Path) -> None:
    """A receipt file replaced by a directory is reported once."""
    warnings: list[str] = []
    sink = LocalReceipts(tmp_path / "receipts", warn=warnings.append)
    directory = tmp_path / "receipts"
    directory.mkdir()
    (directory / "run_abc123.jsonl").mkdir()

    sink.record(
        sweep_id="run_abc123",
        mode="normal",
        decision="deleted",
        path=tmp_path / "target",
    )

    assert len(warnings) == 1, f"the failure warned {len(warnings)} times"


def test_receipt_retention_tolerates_an_unremovable_entry(tmp_path: Path) -> None:
    """A directory named like a receipt is left alone without failing."""
    directory = tmp_path / "receipts"
    directory.mkdir()
    (directory / "run_old.jsonl").mkdir()
    sink = LocalReceipts(
        directory, warn=lambda _message: None, keep_files=1, max_bytes=1 << 20
    )

    sink.record(
        sweep_id="run_new",
        mode="normal",
        decision="deleted",
        path=tmp_path / "target",
    )

    assert (directory / "run_new.jsonl").is_file(), "the new receipt was not written"


def test_receipt_pruning_survives_a_glob_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory listing failure does not stop the current receipt."""
    sink = LocalReceipts(tmp_path / "receipts", warn=lambda _message: None)

    def refuse_glob(
        self: Path, *_arguments: object, **_kwargs: object
    ) -> cabc.Iterator[Path]:
        """Fail the way an unreadable directory does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.EACCES, "cannot list")

    monkeypatch.setattr(Path, "glob", refuse_glob)

    sink.record(
        sweep_id="run_new",
        mode="normal",
        decision="deleted",
        path=tmp_path / "target",
    )

    assert (tmp_path / "receipts" / "run_new.jsonl").is_file(), (
        "a glob failure stopped the receipt"
    )


def test_truncation_with_an_unusable_directory_warns(tmp_path: Path) -> None:
    """A truncation marker cannot be written when the directory is unusable."""
    blocker = tmp_path / "receipts"
    blocker.write_text("not a directory", encoding="utf-8")
    warnings: list[str] = []
    sink = LocalReceipts(blocker, warn=warnings.append, max_bytes=100)

    sink.record(
        sweep_id="run_abc123",
        mode="normal",
        decision="deleted",
        path=tmp_path / "target",
    )

    assert len(warnings) == 1, f"the failure warned {len(warnings)} times"


def test_a_receipt_path_that_cannot_be_encoded_is_dropped(tmp_path: Path) -> None:
    """An unprintable path is not written or raised."""

    class Unprintable:
        """A path-like value whose string form fails."""

        def __str__(self) -> str:
            """Fail the way an unencodable value does.

            Raises
            ------
            TypeError
                Always.
            """
            raise TypeError("unprintable")

    sink = LocalReceipts(tmp_path / "receipts", warn=lambda _message: None)
    bad_path = typ.cast("Path", Unprintable())

    assert sink._encode("run_abc123", "normal", "deleted", bad_path) is None, (
        "an unencodable path was encoded"
    )
    sink.record(
        sweep_id="run_abc123",
        mode="normal",
        decision="deleted",
        path=bad_path,
    )
    assert not (tmp_path / "receipts").exists(), "an unencodable receipt was written"


def test_a_short_write_completes_the_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A partial ``os.write`` is resumed rather than accepted as complete."""
    sink = LocalReceipts(tmp_path / "receipts", warn=lambda _message: None)
    real_write = os.write

    def write_one_byte(descriptor: int, data: bytes) -> int:
        """Write at most one byte, as a nearly full disk may.

        Returns
        -------
        int
            The number of bytes written.
        """
        return real_write(descriptor, data[:1])

    monkeypatch.setattr(receipts.os, "write", write_one_byte)
    sink.record(
        sweep_id="run_abc123",
        mode="normal",
        decision="deleted",
        path=tmp_path / "target",
    )

    records = decode_receipts(tmp_path / "receipts")
    assert len(records) == 1, f"the short write produced {len(records)} records"
    assert records[0]["decision"] == "deleted", "the short write corrupted the line"


def test_close_releases_the_descriptor_and_stops_writes(tmp_path: Path) -> None:
    """A completed sweep closes its descriptor and reopens nothing."""
    sink = LocalReceipts(tmp_path / "receipts", warn=lambda _message: None)
    sink.record(
        sweep_id="run_abc123",
        mode="normal",
        decision="deleted",
        path=tmp_path / "target",
    )
    descriptor = sink._descriptor
    assert descriptor >= 0, "the receipt was never opened"

    sink.close()
    sink.record(
        sweep_id="run_abc123",
        mode="normal",
        decision="deleted",
        path=tmp_path / "other",
    )

    assert sink._descriptor == -1, "the receipt descriptor was not released"
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(descriptor)
    assert len(decode_receipts(tmp_path / "receipts")) == 1, (
        "a closed receipt accepted another record"
    )


def test_repeated_receipt_failures_warn_once(tmp_path: Path) -> None:
    """The second failure path is the same bounded warning."""
    warnings: list[str] = []
    sink = LocalReceipts(tmp_path / "receipts", warn=warnings.append)

    sink._fail()
    sink._fail()

    assert len(warnings) == 1, f"the failure warned {len(warnings)} times"
