"""Contracts for a whole sweep's exported series.

These drive the real sweep engine and the real sink composition, so what they
assert is the series an operator would receive for a dry run and for a real
run. They are separate from the sink's own contracts because the arrangement
is the sweep, not the adapter.
"""

import errno
import socket
import typing as typ
from unittest import mock

import pytest
from cargo_fixture_support import write_incremental_session
from conftest import (
    InactiveBuilds,
    RecordingSink,
    build_run,
    synthetic_identity,
)
from ext4_support import requires_git
from fallback_support import partial_target
from git_repo_support import init_repository
from metrics_support import RecordingSender, arrange_stale_target
from notice_support import inject_opener, scripted_opener
from sweep_support import inert_sweep

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.metrics import (
    StatsdEndpoint,
    StatsdEventSink,
    configured_event_sink,
)
from rust_cleanup.observability import OPERATIONS, EventEmitter, FanoutEventSink
from rust_cleanup.state import StateStore
from rust_cleanup.statsd_transport import UdpSender

if typ.TYPE_CHECKING:
    from pathlib import Path

    from conftest import RunOptions

    from rust_cleanup.filesystem import DirectoryDeleter

_ENDPOINT = StatsdEndpoint("127.0.0.1")


def _sweep(
    tmp_path: Path,
    *,
    dry_run: bool,
    delete_directory: DirectoryDeleter | None = None,
) -> tuple[RecordingSink, list[str]]:
    """Run one fully scripted sweep and return its journal and its export.

    Every host-dependent port is scripted so the sweep observes only the test's
    tree. ``dry_run`` selects the plan, and ``delete_directory`` replaces the
    deleter for a contract that needs a failure.

    Returns
    -------
    tuple[RecordingSink, list[str]]
        The journal's records and the exported metric lines.
    """
    journal = RecordingSink()
    captured = RecordingSender()
    arrange_stale_target(tmp_path)
    ports: RunOptions = {
        "events": EventEmitter(
            sink=FanoutEventSink((
                journal,
                StatsdEventSink(_ENDPOINT, captured),
            ))
        ),
        "state_store": StateStore(tmp_path / "state.json"),
        "active_build_detector": InactiveBuilds(),
        "usage_getter": lambda _path: 1.0,
        "identity_getter": lambda _path: synthetic_identity(tmp_path),
        "now": 10000,
        "dry_run": dry_run,
    }
    if delete_directory is not None:
        ports["delete_directory"] = delete_directory
    run = build_run(**ports)

    cleanup_scan_roots((tmp_path,), run)

    return journal, captured.lines


def test_a_complete_sweep_publishes_only_bounded_values(tmp_path: Path) -> None:
    """A whole sweep publishes its series without its root or its token."""
    journal, lines = _sweep(tmp_path, dry_run=True)

    assert journal.records, "the sweep emitted no telemetry at all"
    assert lines, "the export published nothing for a real sweep"
    published = "\n".join(lines)
    assert str(tmp_path) not in published, "the sweep root reached the exporter"
    tokens = {
        str(record["correlation"])
        for record in journal.records
        if "correlation" in record
    }
    for token in tokens:
        assert token not in published, "a correlation token reached the exporter"
    assert all(record["operation"] in OPERATIONS for record in journal.records), (
        "the journal saw a record outside the vocabulary"
    )


def test_a_failed_deletion_publishes_its_counter_without_its_error_text(
    tmp_path: Path, sender: RecordingSender
) -> None:
    """The exporter carries the failure count, never the failure message."""
    from deletion_support import FailingDeleter

    # The host's process table must not decide whether the deleter runs, so the
    # scripted inactive detector is supplied by the shared helper.
    published = "\n".join(
        _sweep(
            tmp_path, dry_run=False, delete_directory=FailingDeleter("disk on fire")
        )[1]
    )
    assert "disk on fire" not in published, "raw error text reached the exporter"
    assert "rust_cleanup.deletion.failed:1" in published, (
        "the deletion failure was not counted"
    )


def test_only_a_real_sweep_publishes_the_reclaimed_count(tmp_path: Path) -> None:
    """The reclamation series counts real deletions, never a dry run's plan.

    A dashboard that answered "is space being freed?" from the
    filesystem-decision `deleted` counter would report a dry run as a
    reclamation, because that record carries planned deletions and no dry-run
    label. The `deletion` operation is emitted only on the real path, so its
    `deleted` counter is the one that means space was freed.
    """
    dry_run = _sweep(tmp_path / "dry", dry_run=True)[1]
    real_run = _sweep(tmp_path / "real", dry_run=False)[1]

    assert any(
        line.startswith("rust_cleanup.filesystem_decision.deleted:1|c")
        for line in dry_run
    ), "the dry run did not report its planned deletion"
    assert not any(
        line.startswith("rust_cleanup.deletion.deleted:") for line in dry_run
    ), "a dry run published a reclamation count"
    reclaimed = [
        line for line in real_run if line.startswith("rust_cleanup.deletion.deleted:")
    ]
    assert reclaimed == [
        "rust_cleanup.deletion.deleted:1|c|#outcome:completed,mode:unset,dry_run:unset"
    ], "a real sweep did not publish its reclaimed count"


def test_a_failed_resolution_is_not_retried_for_later_lines(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A rejected name is looked up once, not once per series.

    The sender remembers the failure, so a sweep with many lines does not repeat
    the resolver's latency for each of them. Later sends still raise, which is
    what keeps the sink's warning single rather than silent.
    """
    endpoint = StatsdEndpoint("collector..local", 9125)
    lookups: list[str] = []

    def counting_resolver(host: str, port: int, **kwargs: object) -> list[object]:
        """Count the lookups and fail every one.

        Raises
        ------
        OSError
            For every call, so the sender records the failure.
        """
        lookups.append(host)
        message = "name rejected"
        raise OSError(message)

    sender = UdpSender(endpoint)
    sink = StatsdEventSink(endpoint, sender)

    with (
        caplog.at_level("WARNING", logger="rust_cleanup.metrics"),
        mock.patch.object(socket, "getaddrinfo", counting_resolver),
    ):
        for _ in range(5):
            sink.emit({"operation": "sweep", "lifecycle": "finish", "deleted": 1})

    assert lookups == ["collector..local"], (
        f"the resolver was consulted {len(lookups)} times for one name"
    )
    warnings = [
        record
        for record in caplog.records
        if record.name == "rust_cleanup.metrics" and record.levelname == "WARNING"
    ]
    assert len(warnings) == 1, "the sink did not warn exactly once for the batch"


@requires_git
@pytest.mark.parametrize(
    ("code", "outcome"),
    [(errno.EPERM, "refused"), (errno.EACCES, "failed")],
    ids=["refused", "unread"],
)
def test_a_sweep_exports_what_it_could_not_read_or_ask(
    code: int, outcome: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real sinks carry each series with its count, and no path."""
    repository = init_repository(tmp_path / "repo")
    write_incremental_session(partial_target(repository) / "debug")
    # Git finds the repository and then cannot answer for it.
    (repository / ".git" / "index").write_bytes(b"not an index")
    inject_opener(monkeypatch, scripted_opener(code))
    captured = RecordingSender()
    sink = configured_event_sink(
        {"RUST_CLEANUP_STATSD_ENDPOINT": "127.0.0.1"},
        resolve=lambda _endpoint: captured,
    )

    inert_sweep(repository, tmp_path, events=EventEmitter(sink=sink))

    exported = [
        line
        for line in captured.lines
        if line.startswith(("rust_cleanup.evidence_read.", "rust_cleanup.git_query."))
    ]
    tags = "mode:unset,dry_run:false"
    assert exported == [
        f"rust_cleanup.{operation}.{series}:1|c|#outcome:{result},{tags}"
        for operation, result in (("evidence_read", outcome), ("git_query", "failed"))
        for series in ("span", "count")
    ], "the exported series"
    assert str(tmp_path) not in "\n".join(captured.lines), "a path was exported"
