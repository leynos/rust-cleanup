"""Contracts for publishing bounded sweep telemetry to a StatsD collector.

The sink is an adapter over the existing ``EventSink`` port, so these tests pin
its failure behaviour and the wiring that decides whether it is used at all: a
send failure warns once and never raises, the journal transcript is kept beside
the export, and an unconfigured or malformed endpoint leaves the process
exactly as it was. The series themselves are pinned in
:mod:`test_statsd_lines`, and the endpoint parsing in
:mod:`test_statsd_endpoint`.
"""

import socket
import typing as typ
from unittest import mock

import pytest
from conftest import (
    InactiveBuilds,
    RecordingSink,
    build_run,
    synthetic_identity,
)
from metrics_support import (
    FailingSender,
    RecordingSender,
    arrange_stale_target,
)

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.metrics import (
    StatsdEndpoint,
    StatsdEventSink,
    configured_event_sink,
    datagram_sender,
)
from rust_cleanup.observability import (
    OPERATIONS,
    EventEmitter,
    FanoutEventSink,
    LoggingEventSink,
)
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from pathlib import Path

_ENDPOINT = StatsdEndpoint("127.0.0.1")


@pytest.fixture
def sender() -> RecordingSender:
    """Provide a fresh capturing sender for one test.

    Returns
    -------
    RecordingSender
        A sender with no captured lines.
    """
    return RecordingSender()


def test_the_sink_sends_one_datagram_per_rendered_line(
    sender: RecordingSender,
) -> None:
    """A finish record reaches the collector as its rendered series."""
    StatsdEventSink(_ENDPOINT, send=sender).emit({
        "operation": "deletion",
        "lifecycle": "finish",
        "outcome": "completed",
        "deleted": 3,
    })

    assert sender.lines == [
        "rust_cleanup.deletion.span:1|c|#outcome:completed,mode:unset,dry_run:unset",
        (
            "rust_cleanup.deletion.deleted:3|c"
            "|#outcome:completed,mode:unset,dry_run:unset"
        ),
    ], "the sink sent a different series"


def test_a_start_boundary_sends_nothing(sender: RecordingSender) -> None:
    """A start boundary is not a completed measurement."""
    StatsdEventSink(_ENDPOINT, send=sender).emit({
        "operation": "sweep",
        "lifecycle": "start",
    })

    assert not sender.lines, "a start boundary was sent"


def test_an_unreachable_exporter_is_reported_once_and_never_raised(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A send failure warns once and the sweep is left to continue."""
    sender = FailingSender()

    sink = StatsdEventSink(_ENDPOINT, send=sender)

    with caplog.at_level("WARNING", logger="rust_cleanup.metrics"):
        sink.emit({"operation": "sweep", "lifecycle": "finish", "deleted": 2})
        sink.emit({"operation": "lock", "lifecycle": "finish"})

    # Three lines across two records: the sink keeps publishing after a failure
    # and only the warning is suppressed.
    assert len(sender.attempts) == 3, "the sink stopped trying after the first failure"
    warnings = [record for record in caplog.records if "StatsD endpoint" in record.msg]
    assert len(warnings) == 1, f"the failure was reported {len(warnings)} times"
    assert "connection refused" in caplog.text, "the cause was not reported"


def test_a_successful_send_reports_nothing(
    sender: RecordingSender, caplog: pytest.LogCaptureFixture
) -> None:
    """A reachable exporter leaves the journal untouched."""
    with caplog.at_level("WARNING", logger="rust_cleanup.metrics"):
        StatsdEventSink(_ENDPOINT, send=sender).emit({
            "operation": "sweep",
            "lifecycle": "finish",
        })

    assert sender.lines, "nothing was sent"
    assert not caplog.records, "a success was reported as a warning"


def test_fanout_delivers_the_same_record_to_every_sink() -> None:
    """The journal transcript is kept beside the export, not replaced by it."""
    journal = RecordingSink()
    export = RecordingSink()
    fanout = FanoutEventSink((journal, export))
    record = {"operation": "sweep", "lifecycle": "finish", "deleted": 1}

    fanout.emit(record)

    assert journal.records == [record], "the journal saw a different record"
    assert export.records == [record], "the exporter saw a different record"


def test_fanout_keeps_the_emitters_validation_in_front_of_both_sinks() -> None:
    """A field the vocabulary refuses reaches neither destination."""
    journal = RecordingSink()
    export = RecordingSink()
    emitter = EventEmitter(sink=FanoutEventSink((journal, export)))

    emitter.emit("sweep", "finish", target_path="/home/user/secret")

    assert journal.records == export.records, "the sinks saw different records"
    assert "target_path" not in journal.serialized(), (
        "an unbounded field reached a destination"
    )


def test_an_unconfigured_environment_keeps_only_the_logging_sink() -> None:
    """An unconfigured host publishes nothing beyond its journal."""
    assert isinstance(configured_event_sink({}), LoggingEventSink), (
        "an unconfigured host gained a second sink"
    )


def test_a_malformed_endpoint_keeps_only_the_logging_sink(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A typo in deployment configuration costs metrics, not cleanups."""
    with caplog.at_level("WARNING", logger="rust_cleanup.statsd_endpoint"):
        sink = configured_event_sink({"RUST_CLEANUP_STATSD_ENDPOINT": "host:notaport"})

    assert isinstance(sink, LoggingEventSink), "a malformed endpoint was wired"
    assert "RUST_CLEANUP_STATSD_ENDPOINT" in caplog.text, (
        "the disabled export was not reported"
    )


def test_a_configured_endpoint_adds_the_export_beside_the_journal() -> None:
    """A configured endpoint publishes through both sinks, journal first."""
    sink = configured_event_sink({"RUST_CLEANUP_STATSD_ENDPOINT": "127.0.0.1:9125"})

    assert isinstance(sink, FanoutEventSink), "the export was not added"
    assert isinstance(sink.sinks[0], LoggingEventSink), "the journal was dropped"
    assert isinstance(sink.sinks[1], StatsdEventSink), "the export was not added"


def test_the_default_sender_reaches_a_local_udp_listener() -> None:
    """The real adapter resolves loopback and delivers the datagram it is given.

    A socket bound on the loopback interface stands in for the collector, so
    this exercises the production sender rather than a recording double: an
    address the resolver rejects, or a payload the encoder mangles, would fail
    here and nowhere else.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as collector:
        collector.bind(("127.0.0.1", 0))
        collector.settimeout(5)
        host, port = collector.getsockname()[:2]
        sender = datagram_sender(StatsdEndpoint(host, port))

        StatsdEventSink(StatsdEndpoint(host, port), send=sender).emit({
            "operation": "sweep",
            "lifecycle": "finish",
            "outcome": "completed",
        })

        received = collector.recvfrom(4096)[0]

    assert received == (
        b"rust_cleanup.sweep.span:1|c|#outcome:completed,mode:unset,dry_run:unset"
    ), "the datagram the collector received is not the rendered line"


def test_the_endpoint_is_resolved_when_the_sink_is_wired() -> None:
    """Resolution happens at composition, not on the first send inside the lock.

    The first exported record is the lock outcome, emitted while the invocation
    lock is held just before the sweep. A resolver consulted then would delay
    reclamation for its own timeout, so the wiring resolves the endpoint
    first and hands the sender an address it already has.
    """
    resolved: list[str] = []

    def recording_resolver(
        host: str, port: int, **kwargs: object
    ) -> list[tuple[int, int, int, str, tuple[str, int]]]:
        """Record the host the composition asks the resolver to resolve.

        Returns
        -------
        list[tuple[int, int, int, str, tuple[str, int]]]
            The one address the lookup resolves to, in the shape
            :func:`socket.getaddrinfo` returns.
        """
        resolved.append(host)
        assert kwargs["type"] == socket.SOCK_DGRAM, "the lookup changed socket type"
        return [(socket.AF_INET, socket.SOCK_DGRAM, 0, "", ("127.0.0.1", port))]

    with mock.patch.object(socket, "getaddrinfo", recording_resolver):
        sink = configured_event_sink({"RUST_CLEANUP_STATSD_ENDPOINT": "collector:9125"})

    assert isinstance(sink, FanoutEventSink), "the export was not wired"
    assert resolved == ["collector"], "the endpoint was not resolved at wiring time"


def test_an_unresolvable_endpoint_leaves_only_the_journal(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A name that cannot be resolved disables the export before any sweep."""
    with caplog.at_level("WARNING", logger="rust_cleanup.metrics"):
        sink = configured_event_sink({
            "RUST_CLEANUP_STATSD_ENDPOINT": "collector..local"
        })

    assert isinstance(sink, LoggingEventSink), "an unresolvable export was wired"
    assert "disabling the export" in caplog.text, "the disabled export was not reported"


def test_an_unencodable_host_is_a_warning_not_a_failed_sweep(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A host the resolver refuses costs metrics, never an exception.

    ``socket.getaddrinfo`` raises ``UnicodeError`` for a name that cannot be
    IDNA-encoded, which is not an ``OSError``. If that escaped, it would leave
    the sink and abandon the sweep from inside a telemetry call.
    """
    sender = datagram_sender(StatsdEndpoint("collector..local", 9125))
    sink = StatsdEventSink(StatsdEndpoint("collector..local", 9125), send=sender)

    with caplog.at_level("WARNING", logger="rust_cleanup.metrics"):
        sink.emit({"operation": "sweep", "lifecycle": "finish"})
        sink.emit({"operation": "lock", "lifecycle": "finish"})

    warnings = [record for record in caplog.records if "StatsD endpoint" in record.msg]
    assert len(warnings) == 1, "the failure was not reported exactly once"


def test_a_complete_sweep_publishes_only_bounded_values(
    tmp_path: Path, sender: RecordingSender
) -> None:
    """A whole sweep publishes its series without its root or its token."""
    journal = RecordingSink()
    export = StatsdEventSink(_ENDPOINT, send=sender)
    arrange_stale_target(tmp_path)
    run = build_run(
        events=EventEmitter(sink=FanoutEventSink((journal, export))),
        state_store=StateStore(tmp_path / "state.json"),
        usage_getter=lambda _path: 1.0,
        identity_getter=lambda _path: synthetic_identity(tmp_path),
        now=10000,
        dry_run=True,
    )

    cleanup_scan_roots((tmp_path,), run)

    assert journal.records, "the sweep emitted no telemetry at all"
    assert sender.lines, "the export published nothing for a real sweep"
    published = "\n".join(sender.lines)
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

    arrange_stale_target(tmp_path)
    run = build_run(
        events=EventEmitter(
            sink=FanoutEventSink((
                RecordingSink(),
                StatsdEventSink(_ENDPOINT, send=sender),
            ))
        ),
        state_store=StateStore(tmp_path / "state.json"),
        # The host's process table must not decide whether the deleter runs:
        # an uncertain snapshot would protect the target and skip the failure
        # this contract is about.
        active_build_detector=InactiveBuilds(),
        delete_directory=FailingDeleter("disk on fire"),
    )

    cleanup_scan_roots((tmp_path,), run)

    published = "\n".join(sender.lines)
    assert "disk on fire" not in published, "raw error text reached the exporter"
    assert "rust_cleanup.deletion.failed:1" in published, (
        "the deletion failure was not counted"
    )


def _swept_lines(tmp_path: Path, *, dry_run: bool) -> list[str]:
    """Run one sweep with the export captured and return the published lines.

    Returns
    -------
    list[str]
        Every metric line the sink sent for that sweep.
    """
    sender = RecordingSender()
    arrange_stale_target(tmp_path)
    run = build_run(
        events=EventEmitter(
            sink=FanoutEventSink((
                RecordingSink(),
                StatsdEventSink(_ENDPOINT, send=sender),
            ))
        ),
        state_store=StateStore(tmp_path / "state.json"),
        active_build_detector=InactiveBuilds(),
        usage_getter=lambda _path: 1.0,
        identity_getter=lambda _path: synthetic_identity(tmp_path),
        now=10000,
        dry_run=dry_run,
    )

    cleanup_scan_roots((tmp_path,), run)

    return sender.lines


def test_only_a_real_sweep_publishes_the_reclaimed_count(tmp_path: Path) -> None:
    """The reclamation series counts real deletions, never a dry run's plan.

    A dashboard that answered "is space being freed?" from the
    filesystem-decision `deleted` counter would report a dry run as a
    reclamation, because that record carries planned deletions and no dry-run
    label. The `deletion` operation is emitted only on the real path, so its
    `deleted` counter is the one that means space was freed.
    """
    dry_run = _swept_lines(tmp_path / "dry", dry_run=True)
    real_run = _swept_lines(tmp_path / "real", dry_run=False)

    assert any(
        line.startswith("rust_cleanup.filesystem_decision.deleted:1|c")
        for line in dry_run
    ), "the dry run did not report its planned deletion"
    assert not any(
        line.startswith("rust_cleanup.deletion.deleted:") for line in dry_run
    ), "a dry run published a reclamation count"
    assert any(
        line.startswith("rust_cleanup.deletion.deleted:1|c") for line in real_run
    ), "a real sweep did not publish its reclaimed count"
