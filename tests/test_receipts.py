"""Contracts for bounded local decision receipts.

Receipts are the operator-resolvable counterpart to the aggregate telemetry:
they name the candidate, mode, and decision, never a command line or an
environment value. These cases pin the recorded shape, the vocabulary
boundary, the byte and retention bounds, and the decision projection a sweep
performs.
"""

import os
import typing as typ
from pathlib import Path

import pytest
from receipts_support import decode_receipts

from rust_cleanup.diagnostics import (
    PROTECT_LEASE_HELD,
    DeletionFailure,
    FilesystemDiagnostics,
    ProtectedTarget,
    UnprocessedTarget,
)
from rust_cleanup.pressure import FilesystemIdentity, Mode
from rust_cleanup.receipts import (
    DECISION_DELETED,
    DECISION_DELETION_FAILED,
    DECISION_RECOVERY_WATERMARK,
    DECISION_WOULD_DELETE,
    LocalReceipts,
)
from rust_cleanup.sweep_telemetry import (
    record_receipts,
    record_unresolved_receipts,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    type ReceiptFactory = cabc.Callable[..., tuple[LocalReceipts, list[str]]]


@pytest.fixture
def make_receipts(tmp_path: Path) -> cabc.Iterator[ReceiptFactory]:
    """Return a factory that closes every sink it creates at teardown.

    Yields
    ------
    ReceiptFactory
        A factory whose sinks are closed after the test.
    """
    created: list[LocalReceipts] = []

    def make(**options: int) -> tuple[LocalReceipts, list[str]]:
        """Create one receipt sink and register it for closing.

        Returns
        -------
        tuple[LocalReceipts, list[str]]
            The sink and its warning sink.
        """
        warnings: list[str] = []
        sink = LocalReceipts(tmp_path / "receipts", warn=warnings.append, **options)
        created.append(sink)
        return sink, warnings

    yield make
    for sink in created:
        sink.close()


def _diagnostics(tmp_path: Path) -> FilesystemDiagnostics:
    """Return one per-filesystem record with every decision kind.

    Returns
    -------
    FilesystemDiagnostics
        A record carrying protected, deleted, planned, and failed decisions.
    """
    diagnostics = FilesystemDiagnostics(
        identity=FilesystemIdentity(tmp_path, 1),
        usage_before=0.0,
        usage_after=0.0,
        previous_mode=None,
        selected_mode=Mode.PRESSURE,
        cutoff_seconds=600,
        scanned=4,
    )
    diagnostics.protected_details.append(
        ProtectedTarget(tmp_path / "kept", PROTECT_LEASE_HELD)
    )
    diagnostics.deleted_paths.append(tmp_path / "gone")
    diagnostics.planned_deletions.append(tmp_path / "planned")
    diagnostics.deletion_failures.append(
        DeletionFailure(tmp_path / "failed", "not disclosed")
    )
    diagnostics.unprocessed.append(
        UnprocessedTarget(tmp_path / "stopped", DECISION_RECOVERY_WATERMARK)
    )
    return diagnostics


def test_a_receipt_names_the_sweep_path_mode_and_decision(
    tmp_path: Path, make_receipts: ReceiptFactory
) -> None:
    """The local receipt is resolvable without carrying unrelated context."""
    receipts, warnings = make_receipts()
    receipts.record(
        sweep_id="run_abc123",
        mode="pressure",
        decision=DECISION_DELETED,
        path=tmp_path / "crate" / "target",
    )

    records = decode_receipts(tmp_path / "receipts")

    assert not warnings, f"a valid receipt produced warnings: {warnings!r}"
    assert len(records) == 1, f"the receipt wrote {len(records)} lines"
    record = records[0]
    assert record["version"] == 1, "the receipt version changed"
    assert record["sweep"] == "run_abc123", "the receipt lost its sweep token"
    assert record["mode"] == "pressure", "the receipt lost its mode"
    assert record["decision"] == "deleted", "the receipt lost its decision"
    assert record["path"] == str(tmp_path / "crate" / "target"), (
        "the receipt lost its candidate path"
    )
    assert set(record) == {"version", "sweep", "mode", "decision", "path"}, (
        "the receipt carried an unexpected field"
    )


def test_a_surrogate_escaped_path_round_trips(
    tmp_path: Path, make_receipts: ReceiptFactory
) -> None:
    """A filename with an undecodable byte is preserved as a JSON escape."""
    receipts, _warnings = make_receipts()
    path = Path(os.fsdecode(b"target-\xff"))

    receipts.record(
        sweep_id="run_abc123",
        mode="normal",
        decision=DECISION_DELETED,
        path=path,
    )

    records = decode_receipts(tmp_path / "receipts")
    assert records[0]["path"] == str(path), (
        "the surrogate-escaped path was not preserved"
    )


def test_a_receipt_rejects_values_outside_its_vocabulary(
    tmp_path: Path, make_receipts: ReceiptFactory
) -> None:
    """A path-like decision or an unbounded sweep token is never written."""
    receipts, _warnings = make_receipts()

    receipts.record(
        sweep_id="../../etc/passwd",
        mode="pressure",
        decision=DECISION_DELETED,
        path=tmp_path / "target",
    )
    receipts.record(
        sweep_id="run_abc123",
        mode="pressure",
        decision="../../delete-anything",
        path=tmp_path / "target",
    )

    assert not (tmp_path / "receipts").exists(), "an invalid receipt was written"


def test_receipts_are_private_to_the_owner(
    tmp_path: Path, make_receipts: ReceiptFactory
) -> None:
    """The directory and its files are owner-only."""
    receipts, _warnings = make_receipts()
    receipts.record(
        sweep_id="run_abc123",
        mode="normal",
        decision=DECISION_DELETED,
        path=tmp_path / "target",
    )

    directory = tmp_path / "receipts"
    receipt = next(directory.glob("*.jsonl"))

    assert directory.stat().st_mode & 0o777 == 0o700, "the directory was not private"
    assert receipt.stat().st_mode & 0o777 == 0o600, "the receipt was not private"


def test_receipts_stop_at_the_byte_bound_and_mark_truncation(
    tmp_path: Path, make_receipts: ReceiptFactory
) -> None:
    """A large sweep cannot grow its receipt without bound."""
    receipts, _warnings = make_receipts(max_bytes=600)

    for index in range(100):
        receipts.record(
            sweep_id="run_abc123",
            mode="pressure",
            decision=DECISION_DELETED,
            path=tmp_path / f"crate-{index}" / "target",
        )

    records = decode_receipts(tmp_path / "receipts")
    receipt = next((tmp_path / "receipts").glob("*.jsonl"))

    assert receipt.stat().st_size <= 600, "the receipt exceeded its byte budget"
    assert records[-1].get("truncated") is True, "the truncated receipt did not say so"


def test_receipts_retain_only_the_newest_sweeps(
    tmp_path: Path, make_receipts: ReceiptFactory
) -> None:
    """Old sweep files are removed rather than accumulating for ever."""
    directory = tmp_path / "receipts"
    directory.mkdir()
    for index in range(5):
        old = directory / f"run_old{index}.jsonl"
        old.write_text("{}\n", encoding="utf-8")
        os.utime(old, (index, index))
    receipts, _warnings = make_receipts(keep_files=2)

    receipts.record(
        sweep_id="run_new",
        mode="normal",
        decision=DECISION_DELETED,
        path=tmp_path / "target",
    )

    names = sorted(path.name for path in directory.glob("*.jsonl"))
    assert len(names) == 2, f"retention kept the wrong number of files: {names}"
    assert "run_new.jsonl" in names, "the current sweep's receipt was pruned"
    assert "run_old4.jsonl" in names, "the newest previous sweep was pruned"


def test_a_failed_receipt_warns_once_and_never_raises(tmp_path: Path) -> None:
    """A receipt failure cannot endanger the cleanup it describes."""
    blocker = tmp_path / "receipts"
    blocker.write_text("not a directory", encoding="utf-8")
    warnings: list[str] = []
    receipts = LocalReceipts(blocker, warn=warnings.append)

    receipts.record(
        sweep_id="run_abc123",
        mode="normal",
        decision=DECISION_DELETED,
        path=tmp_path / "target",
    )
    receipts.record(
        sweep_id="run_abc123",
        mode="normal",
        decision=DECISION_DELETED,
        path=tmp_path / "other",
    )

    assert len(warnings) == 1, f"the failure warned {len(warnings)} times"
    assert "receipt" in warnings[0], "the warning did not name receipts"


class _ProjectionCase(typ.NamedTuple):
    """One projection mode and the decisions it must include or omit.

    Attributes
    ----------
    dry_run : bool
        Whether the projection only plans its deletions.
    present : set[tuple[str, str]]
        Candidate names and decisions that must appear.
    absent : set[tuple[str, str]]
        Candidate names and decisions that must not appear.
    """

    dry_run: bool
    present: set[tuple[str, str]]
    absent: set[tuple[str, str]]


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            _ProjectionCase(
                dry_run=False,
                present={
                    ("kept", PROTECT_LEASE_HELD),
                    ("failed", DECISION_DELETION_FAILED),
                    ("stopped", DECISION_RECOVERY_WATERMARK),
                },
                absent={
                    ("planned", DECISION_WOULD_DELETE),
                    ("gone", DECISION_DELETED),
                },
            ),
            id="real-run",
        ),
        pytest.param(
            _ProjectionCase(
                dry_run=True,
                present={
                    ("kept", PROTECT_LEASE_HELD),
                    ("planned", DECISION_WOULD_DELETE),
                },
                absent={
                    ("gone", DECISION_DELETED),
                    ("failed", DECISION_DELETION_FAILED),
                    ("stopped", DECISION_RECOVERY_WATERMARK),
                },
            ),
            id="dry-run",
        ),
    ],
)
def test_the_sweep_projection_records_each_decision(
    tmp_path: Path, make_receipts: ReceiptFactory, case: _ProjectionCase
) -> None:
    """Protected, deleted, planned, and failed paths follow the run mode."""
    receipts, _warnings = make_receipts()
    diagnostics = _diagnostics(tmp_path)
    if case.dry_run:
        diagnostics.deleted_paths.clear()

    record_receipts(receipts, diagnostics, sweep_id="run_abc123", dry_run=case.dry_run)

    decisions = {
        (record["path"], record["decision"])
        for record in decode_receipts(tmp_path / "receipts")
    }
    for name, decision in case.present:
        assert (str(tmp_path / name), decision) in decisions, (
            f"the {decision} decision was not receipted"
        )
    for name, decision in case.absent:
        assert (str(tmp_path / name), decision) not in decisions, (
            f"the run receipted {decision} unexpectedly"
        )
    serialized = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (tmp_path / "receipts").glob("*.jsonl")
    )
    assert "not disclosed" not in serialized, (
        "a deletion failure message leaked into a receipt"
    )


def test_receipt_projection_tolerates_a_missing_sink(tmp_path: Path) -> None:
    """A run without a receipt directory skips both projections."""
    diagnostics = _diagnostics(tmp_path)

    record_receipts(None, diagnostics, sweep_id="run_abc123", dry_run=False)
    record_unresolved_receipts(None, [], sweep_id="run_abc123")
