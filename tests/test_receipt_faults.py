"""Fault-injection contracts for bounded local receipts.

A failed write, an unusable directory, a full byte budget, and an
unencodable value must all degrade to one bounded warning or a clean stop.
"""

import errno
import os
import types
import typing as typ
from pathlib import Path

import pytest
from fault_support import fail_with_os_error
from io_support import write_one_byte
from receipts_support import decode_receipts

from rust_cleanup import receipts
from rust_cleanup.receipts import LocalReceipts

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _record(
    sink: LocalReceipts,
    path: Path,
    *,
    sweep_id: str = "run_abc123",
) -> None:
    """Record one deleted decision through ``sink``."""
    sink.record(
        sweep_id=sweep_id,
        mode="normal",
        decision="deleted",
        path=path,
    )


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

    monkeypatch.setattr(
        receipts,
        "os",
        types.SimpleNamespace(**{
            **vars(os),
            "write": fail_with_os_error("no space", errno.ENOSPC),
        }),
    )
    _record(sink, tmp_path / "target")
    warnings_before = len(warnings)

    _record(sink, tmp_path / "other")

    assert warnings_before == 1, f"the failure warned {warnings_before} times"
    assert len(warnings) == 1, "a disabled receipt warned again"


def test_a_truncation_marker_that_cannot_fit_stops_cleanly(
    tmp_path: Path,
) -> None:
    """A receipt too small for its marker writes nothing."""
    sink = LocalReceipts(
        tmp_path / "receipts", warn=lambda _message: None, max_bytes=10
    )

    _record(sink, tmp_path / "target")

    assert not (tmp_path / "receipts").exists(), "a truncation marker was written"


def test_a_receipt_entry_that_is_a_directory_falls_back(tmp_path: Path) -> None:
    """An occupied receipt name yields a fresh suffixed file without warning."""
    warnings: list[str] = []
    sink = LocalReceipts(tmp_path / "receipts", warn=warnings.append)
    directory = tmp_path / "receipts"
    directory.mkdir()
    (directory / "run_abc123.jsonl").mkdir()

    _record(sink, tmp_path / "target")
    sink.close()

    assert not warnings, f"the fallback warned: {warnings!r}"
    assert (directory / "run_abc123-2.jsonl").is_file(), (
        "the occupied receipt name did not fall back to a fresh file"
    )


def test_receipt_retention_tolerates_an_unremovable_entry(tmp_path: Path) -> None:
    """A directory named like a receipt is left alone without failing."""
    directory = tmp_path / "receipts"
    directory.mkdir()
    (directory / "run_old.jsonl").mkdir()
    sink = LocalReceipts(
        directory, warn=lambda _message: None, keep_files=1, max_bytes=1 << 20
    )

    try:
        _record(sink, tmp_path / "target", sweep_id="run_new")

        assert (directory / "run_new.jsonl").is_file(), (
            "the new receipt was not written"
        )
    finally:
        sink.close()


def test_a_writable_receipt_ancestor_disables_writes(tmp_path: Path) -> None:
    """A receipt directory below a writable ancestor is refused."""
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o777)
    warnings: list[str] = []
    sink = LocalReceipts(shared / "receipts", warn=warnings.append)

    try:
        _record(sink, tmp_path / "target")
    finally:
        sink.close()

    assert warnings, "an untrusted receipt directory produced no warning"
    assert not list((shared / "receipts").glob("*.jsonl")), (
        "a receipt was written below a writable ancestor"
    )


def test_a_dangling_receipt_link_does_not_stop_pruning(tmp_path: Path) -> None:
    """An unreadable entry is skipped while valid receipts are still pruned."""
    directory = tmp_path / "receipts"
    directory.mkdir()
    for index in range(4):
        old = directory / f"run_old{index}.jsonl"
        old.write_text("{}\n", encoding="utf-8")
        os.utime(old, (index, index))
    (directory / "broken.jsonl").symlink_to(directory / "missing")
    sink = LocalReceipts(directory, warn=lambda _message: None, keep_files=2)

    try:
        _record(sink, tmp_path / "target", sweep_id="run_new")
    finally:
        sink.close()

    names = sorted(path.name for path in directory.glob("*.jsonl"))
    assert names == ["broken.jsonl", "run_new.jsonl", "run_old3.jsonl"], (
        f"a dangling link disabled receipt pruning: {names!r}"
    )


def test_receipt_pruning_survives_a_glob_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory listing failure does not stop the current receipt."""
    sink = LocalReceipts(tmp_path / "receipts", warn=lambda _message: None)

    def refuse_glob(_directory: Path) -> cabc.Iterable[Path]:
        """Fail the way an unreadable directory does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.EACCES, "cannot list")

    monkeypatch.setattr(receipts, "_receipt_files", refuse_glob)

    try:
        _record(sink, tmp_path / "target", sweep_id="run_new")

        assert (tmp_path / "receipts" / "run_new.jsonl").is_file(), (
            "a glob failure stopped the receipt"
        )
    finally:
        sink.close()


def test_truncation_with_an_unusable_directory_warns(tmp_path: Path) -> None:
    """A truncation marker cannot be written when the directory is unusable."""
    blocker = tmp_path / "receipts"
    blocker.write_text("not a directory", encoding="utf-8")
    warnings: list[str] = []
    sink = LocalReceipts(blocker, warn=warnings.append, max_bytes=100)

    _record(sink, tmp_path / "target")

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
    _record(sink, bad_path)
    assert not (tmp_path / "receipts").exists(), "an unencodable receipt was written"


def test_a_zero_byte_write_disables_receipts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stalled descriptor fails once instead of spinning."""
    warnings: list[str] = []
    sink = LocalReceipts(tmp_path / "receipts", warn=warnings.append)

    monkeypatch.setattr(
        receipts,
        "os",
        types.SimpleNamespace(**{**vars(os), "write": lambda *_arguments: 0}),
    )
    try:
        _record(sink, tmp_path / "target")
    finally:
        monkeypatch.undo()
        sink.close()

    assert len(warnings) == 1, f"the stall warned {len(warnings)} times"


def test_a_short_write_completes_the_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A partial ``os.write`` is resumed rather than accepted as complete."""
    sink = LocalReceipts(tmp_path / "receipts", warn=lambda _message: None)
    monkeypatch.setattr(
        receipts,
        "os",
        types.SimpleNamespace(**{**vars(os), "write": write_one_byte}),
    )
    try:
        _record(sink, tmp_path / "target")

        records = decode_receipts(tmp_path / "receipts")
        assert len(records) == 1, f"the short write produced {len(records)} records"
        assert records[0]["decision"] == "deleted", "the short write corrupted the line"
    finally:
        sink.close()


def test_no_line_follows_the_truncation_marker(tmp_path: Path) -> None:
    """A shorter later record cannot reopen a truncated receipt."""
    sink = LocalReceipts(
        tmp_path / "receipts", warn=lambda _message: None, max_bytes=400
    )
    # Fixed path lengths keep the short second line inside the remaining
    # budget, so only the truncation guard can reject it.
    _record(sink, Path("/" + "x" * 300))
    _record(sink, Path("/short"))
    sink.close()

    records = decode_receipts(tmp_path / "receipts")
    assert len(records) == 1, f"a record followed the truncation marker: {records!r}"
    assert records[0]["truncated"] is True, "the truncation marker was not recorded"


def test_a_repeated_sweep_token_uses_a_fresh_file(tmp_path: Path) -> None:
    """A repeated sweep token cannot grow an existing file past the cap."""
    for _attempt in range(2):
        sink = LocalReceipts(
            tmp_path / "receipts", warn=lambda _message: None, max_bytes=200
        )
        _record(sink, tmp_path / "target")
        sink.close()

    names = sorted(path.name for path in (tmp_path / "receipts").glob("*.jsonl"))
    assert names == ["run_abc123-2.jsonl", "run_abc123.jsonl"], (
        f"a repeated sweep token reused a receipt file: {names!r}"
    )
    for path in (tmp_path / "receipts").glob("*.jsonl"):
        assert path.stat().st_size <= 200, "a receipt file exceeded its byte cap"


def test_a_close_failure_does_not_escape_the_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A close error during failure handling still emits one warning."""
    warnings: list[str] = []
    sink = LocalReceipts(tmp_path / "receipts", warn=warnings.append)
    real_close = os.close

    def close_then_fail(descriptor: int) -> None:
        """Release the descriptor, then report a close failure.

        Raises
        ------
        OSError
            Always, after the descriptor is closed.
        """
        real_close(descriptor)
        raise OSError(errno.EIO, "write and close failed")

    fail = fail_with_os_error("write failed", errno.EIO)
    monkeypatch.setattr(
        receipts,
        "os",
        types.SimpleNamespace(**{**vars(os), "write": fail, "close": close_then_fail}),
    )
    _record(sink, tmp_path / "target")

    assert len(warnings) == 1, f"the failure warned {len(warnings)} times"


def test_close_releases_the_descriptor_and_stops_writes(tmp_path: Path) -> None:
    """A completed sweep closes its descriptor and reopens nothing."""
    sink = LocalReceipts(tmp_path / "receipts", warn=lambda _message: None)
    _record(sink, tmp_path / "target")
    descriptor = sink._descriptor
    assert descriptor >= 0, "the receipt was never opened"

    sink.close()
    _record(sink, tmp_path / "other")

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
