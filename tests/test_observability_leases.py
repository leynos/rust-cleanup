"""Telemetry contracts for lease and replacement protection counters.

The boundary-set suite checks that a decision span closes. These cases check
that the counters it carries are populated from the reasons the reclaimer
actually recorded, rather than only carrying zeroes.
"""

import contextlib
import typing as typ

from conftest import (
    InactiveBuilds,
    RecordingSink,
    build_run,
    build_sink_run,
    make_target,
    synthetic_identity,
)
from lease_support import GrantedLease
from receipts_support import decode_receipts
from test_observability import wired_sink_logger as wired_sink_logger

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.filesystem import path_identity
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.observability import LoggingEventSink
from rust_cleanup.reclaim import FileIdentity, LeaseStatus
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import io
    import logging
    from pathlib import Path

    import pytest


class _ScriptedLeases:
    """Report a fixed exclusive status for selected candidate parents."""

    def __init__(self, statuses: dict[str, LeaseStatus]) -> None:
        """Bind the status keyed by the candidate's parent directory name."""
        self.statuses = statuses

    @contextlib.contextmanager
    def inspection_pass(self) -> cabc.Generator[None]:
        """Scope a planning pass; this fake keeps no cache.

        Yields
        ------
        None
            While the pass is active.
        """
        yield

    def inspect(self, path: Path) -> LeaseStatus:
        """Report every unit free during planning.

        Returns
        -------
        LeaseStatus
            Always ``ACQUIRED``.
        """
        return LeaseStatus.ACQUIRED

    def try_exclusive(self, path: Path) -> tuple[LeaseStatus, GrantedLease | None]:
        """Report the scripted status for ``path``'s parent.

        Returns
        -------
        tuple[LeaseStatus, GrantedLease | None]
            The scripted status and a disposable lease when acquired.
        """
        status = self.statuses.get(path.parent.name, LeaseStatus.ACQUIRED)
        lease = GrantedLease() if status is LeaseStatus.ACQUIRED else None
        return status, lease


def _replacement_identity(path: Path) -> FileIdentity | None:
    """Return a changed identity for the candidate named ``replaced``.

    Returns
    -------
    FileIdentity | None
        The live identity, changed for the replacement candidate.
    """
    identity = path_identity(path)
    if identity is None or path.parent.name != "replaced":
        return identity
    return FileIdentity(identity.device, identity.inode + 1)


def test_lease_and_replacement_counters_are_not_vacuous(tmp_path: Path) -> None:
    """Non-zero lease and replacement reasons reach the telemetry boundary."""
    make_target(tmp_path, "held", 1)
    make_target(tmp_path, "held-too", 1)
    make_target(tmp_path, "fenced", 1)
    make_target(tmp_path, "unknown", 1)
    make_target(tmp_path, "replaced", 1)
    sink = RecordingSink()
    identity = synthetic_identity(tmp_path)

    cleanup_scan_roots(
        (tmp_path,),
        build_sink_run(
            sink,
            state_store=StateStore(tmp_path / "state.json"),
            active_build_detector=InactiveBuilds(),
            usage_getter=lambda _path: 1.0,
            identity_getter=lambda _path: identity,
            lease_guard=_ScriptedLeases({
                "held": LeaseStatus.BUSY,
                "held-too": LeaseStatus.BUSY,
                "fenced": LeaseStatus.FENCED,
                "unknown": LeaseStatus.UNKNOWN,
            }),
            file_identity=_replacement_identity,
            now=10000,
        ),
    )

    finishes = [
        record
        for record in sink.for_operation("filesystem_decision")
        if record["lifecycle"] == "finish"
    ]
    assert finishes, "the sweep emitted no filesystem decision"
    counters = finishes[-1]
    assert counters["protected_lease_held"] == 2, (
        "the lease-held counter did not count both busy candidates"
    )
    assert counters["protected_lease_custody_pending"] == 1, (
        "the custody-fence counter did not identify stranded protection"
    )
    assert counters["protected_lease_unknown"] == 1, (
        "the lease-unknown counter did not count the unanswerable candidate"
    )
    assert counters["protected_path_replaced"] == 1, (
        "the path-replaced counter did not count the replacement"
    )
    receipts = decode_receipts(tmp_path / "receipts")
    assert any(
        record["decision"] == "path-replaced"
        and record["path"] == str((tmp_path / "replaced" / "target").resolve())
        for record in receipts
    ), "the replaced path did not receive a path-replaced receipt"


def test_nonzero_custody_pending_counter_has_an_exact_transcript(
    wired_sink_logger: tuple[logging.Logger, io.StringIO],
) -> None:
    """The log transport preserves the non-zero custody protection vocabulary."""
    logger, stream = wired_sink_logger
    LoggingEventSink(logger).emit({
        "operation": "filesystem_decision",
        "lifecycle": "finish",
        "protected_lease_custody_pending": 1,
    })
    assert stream.getvalue() == (
        'rust-cleanup-event {"lifecycle": "finish", "operation": '
        '"filesystem_decision", "protected_lease_custody_pending": 1}\n'
    ), "non-zero custody count survives the telemetry transcript"


def _strand_custody_fence(registry: LeaseRegistry, target: Path) -> None:
    """Leave the pending link a lost custodian would, with no live holder."""
    status, holder = registry.acquire_shared(target)
    assert status is LeaseStatus.ACQUIRED, "the fixture leases the tree"
    assert holder is not None, "the fixture holds its lease"
    (lock,) = registry.directory.glob("*.lock")
    lock.with_suffix(".pending").hardlink_to(lock)
    holder.release()


def test_diagnostics_count_a_tree_held_by_a_custody_fence(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A pending custody link is reported under its own operator counter."""
    target = make_target(tmp_path, "fenced", 1)
    registry = LeaseRegistry(tmp_path / "registry")
    _strand_custody_fence(registry, target)
    run = build_run(
        lease_guard=registry,
        usage_getter=lambda _path: 85.0,
        identity_getter=lambda _path: synthetic_identity(tmp_path),
        active_build_detector=InactiveBuilds(),
        state_store=StateStore(tmp_path / "state.json"),
        now=10000,
    )

    with caplog.at_level("INFO", logger="rust_cleanup.diagnostics"):
        cleanup_scan_roots((tmp_path,), run)

    (summary,) = [line for line in caplog.messages if "lease-custody-pending" in line]
    assert "lease-held=0 lease-custody-pending=1 lease-unknown=0" in summary, (
        f"the custody fence was not counted: {summary}"
    )
    assert target.exists(), "a fenced tree was deleted"
