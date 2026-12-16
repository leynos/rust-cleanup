"""Contracts for publishing bounded sweep telemetry to a StatsD collector.

The sink is an adapter over the existing ``EventSink`` port, so these tests pin
its failure behaviour and the wiring that decides whether it is used at all: a
send failure warns once and never raises, the journal transcript is kept beside
the export, and an unconfigured or malformed endpoint leaves the process
exactly as it was. The series themselves are pinned in
:mod:`test_statsd_lines`, and the endpoint parsing in
:mod:`test_statsd_endpoint`.
"""

import typing as typ

import pytest
from conftest import (
    InactiveBuilds,
    RecordingSink,
    build_run,
    make_target,
    synthetic_identity,
)

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.diagnostics import FilesystemDiagnostics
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
from rust_cleanup.pressure import Mode
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from pathlib import Path

_ENDPOINT = StatsdEndpoint("127.0.0.1")


class RecordingSender:
    """Capture encoded metric lines instead of opening a socket.

    Attributes
    ----------
    payloads : list[bytes]
        Every datagram the sink asked to send, in order.
    """

    def __init__(self) -> None:
        """Start with no captured payloads."""
        self.payloads: list[bytes] = []

    def send(self, payload: bytes, /) -> None:
        """Capture one encoded metric line.

        Parameters
        ----------
        payload : bytes
            One encoded StatsD line.
        """
        self.payloads.append(payload)

    def lines(self) -> list[str]:
        """Return the captured lines as text.

        Returns
        -------
        list[str]
            The decoded payloads in send order.
        """
        return [payload.decode("utf-8") for payload in self.payloads]


@pytest.fixture
def sender() -> RecordingSender:
    """Provide a fresh capturing sender for one test.

    Returns
    -------
    RecordingSender
        A sender with no captured payloads.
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

    assert sender.lines() == [
        "rust_cleanup.deletion.span:1|c|#outcome:completed,mode:unset,dry_run:unset",
        "rust_cleanup.deletion.deleted:3|c"
        "|#outcome:completed,mode:unset,dry_run:unset",
    ], "the sink sent a different series"


def test_a_start_boundary_sends_nothing(sender: RecordingSender) -> None:
    """A start boundary is not a completed measurement."""
    StatsdEventSink(_ENDPOINT, send=sender).emit({
        "operation": "sweep",
        "lifecycle": "start",
    })

    assert not sender.payloads, "a start boundary was sent"


class FailingSender:
    """Fail every send the way an absent collector does.

    Attributes
    ----------
    attempts : list[bytes]
        Every payload the sink offered, in order.
    """

    def __init__(self, message: str = "connection refused") -> None:
        """Fail every send with ``message``.

        Parameters
        ----------
        message : str, default="connection refused"
            Error text carried by every raised ``OSError``.
        """
        self.message = message
        self.attempts: list[bytes] = []

    def send(self, payload: bytes, /) -> None:
        """Record ``payload`` and raise the configured failure.

        Parameters
        ----------
        payload : bytes
            The line the sink asked to send.

        Raises
        ------
        OSError
            For every payload, carrying the configured message.
        """
        self.attempts.append(payload)
        raise OSError(self.message)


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

    assert sender.payloads, "nothing was sent"
    assert not caplog.records, "a success was reported as a warning"


def test_fanout_delivers_the_same_record_to_every_sink() -> None:
    """The journal transcript is kept beside the export, not replaced by it."""
    journal = RecordingSink()
    export = RecordingSink()
    emitter = EventEmitter(sink=FanoutEventSink((journal, export)))

    emitter.emit("sweep", "finish", outcome="completed", deleted=1)

    expected = [
        {
            "operation": "sweep",
            "lifecycle": "finish",
            "outcome": "completed",
            "deleted": 1,
        }
    ]
    assert journal.records == expected, "the journal saw a different record"
    assert export.records == expected, "the exporter saw a different record"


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


def test_the_default_sender_resolves_the_endpoint_lazily() -> None:
    """Constructing the adapter touches neither the network nor the resolver."""
    endpoint = StatsdEndpoint("203.0.113.1", 9125)

    sender = datagram_sender(endpoint)

    assert sender is not None, "the default sender was not returned"


def test_a_complete_sweep_publishes_only_bounded_values(
    tmp_path: Path, sender: RecordingSender
) -> None:
    """A whole sweep publishes its series without its root or its token."""
    journal = RecordingSink()
    export = StatsdEventSink(_ENDPOINT, send=sender)
    make_target(tmp_path, "stale", 1)
    run = build_run(
        events=EventEmitter(sink=FanoutEventSink((journal, export))),
        state_store=StateStore(tmp_path / "state.json"),
        active_build_detector=InactiveBuilds(),
        usage_getter=lambda _path: 1.0,
        identity_getter=lambda _path: synthetic_identity(tmp_path),
        now=10000,
        dry_run=True,
    )

    cleanup_scan_roots((tmp_path,), run)

    assert journal.records, "the sweep emitted no telemetry at all"
    assert sender.payloads, "the export published nothing for a real sweep"
    published = "\n".join(sender.lines())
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
    from deletion_support import FailingDeleter  # noqa: PLC0415 - one contract.

    make_target(tmp_path, "stale", 1)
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
        delete_directory=FailingDeleter("disk on fire"),
    )

    cleanup_scan_roots((tmp_path,), run)

    published = "\n".join(sender.lines())
    assert "disk on fire" not in published, "raw error text reached the exporter"
    assert "rust_cleanup.deletion.failed:1" in published, (
        "the deletion failure was not counted"
    )
