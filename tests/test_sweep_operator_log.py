"""Operator-log and interruption contracts for a cleanup sweep.

The sweep reports per-filesystem counters through its log line and writes
local receipts as decisions complete. These cases check that a non-zero lease
counter reaches the log and that a cancellation does not discard receipts for
deletions that already finished.
"""

import typing as typ

import pytest
from conftest import (
    InactiveBuilds,
    build_run,
    make_target,
    synthetic_identity,
)
from deletion_support import RecordingDeleter
from lease_support import RefusingLeases
from receipts_support import decode_receipts

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from pathlib import Path


class _InterruptingDeleter(RecordingDeleter):
    """Delete one target, then interrupt the next deletion."""

    def __call__(self, directory: Path, /) -> bool:
        """Delete the first target and interrupt the second.

        Returns
        -------
        bool
            ``True`` for the first deletion.

        Raises
        ------
        KeyboardInterrupt
            For every later candidate.
        """
        if self.deleted:
            raise KeyboardInterrupt
        return super().__call__(directory)


def test_an_interrupted_pass_keeps_the_receipts_it_completed(tmp_path: Path) -> None:
    """A cancellation preserves receipts for deletions that already finished."""
    first = make_target(tmp_path, "a", 1)
    make_target(tmp_path, "b", 1)
    deleter = _InterruptingDeleter()

    with pytest.raises(KeyboardInterrupt):
        cleanup_scan_roots(
            (tmp_path,),
            build_run(
                state_store=StateStore(tmp_path / "state.json"),
                active_build_detector=InactiveBuilds(),
                usage_getter=lambda _path: 1.0,
                identity_getter=lambda _path: synthetic_identity(tmp_path),
                delete_directory=deleter,
                now=10000,
            ),
        )

    records = decode_receipts(tmp_path / "receipts")
    assert any(
        record["decision"] == "deleted" and record["path"] == str(first.resolve())
        for record in records
    ), "the completed deletion lost its receipt when the pass was interrupted"


def test_diagnostics_report_a_held_lease(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The operator line reports a non-zero lease-held counter."""
    make_target(tmp_path, "stale", 1)
    with caplog.at_level("INFO", logger="rust_cleanup.diagnostics"):
        cleanup_scan_roots(
            (tmp_path,),
            build_run(
                state_store=StateStore(tmp_path / "state.json"),
                active_build_detector=InactiveBuilds(),
                usage_getter=lambda _path: 1.0,
                identity_getter=lambda _path: synthetic_identity(tmp_path),
                lease_guard=RefusingLeases(LeaseStatus.BUSY),
                now=10000,
            ),
        )

    reported = [
        record.getMessage()
        for record in caplog.records
        if record.name == "rust_cleanup.diagnostics"
    ]
    assert len(reported) == 1, f"the diagnostics line count changed: {reported!r}"
    assert "protected=1" in reported[0], "the protected count was not reported"
    assert "lease-held=1" in reported[0], "the lease-held counter was not reported"
