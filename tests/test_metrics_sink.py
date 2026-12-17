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

from conftest import RecordingSink
from metrics_support import FailingSender, RecordingSender

from rust_cleanup.metrics import (
    StatsdEndpoint,
    StatsdEventSink,
    configured_event_sink,
    datagram_sender,
)
from rust_cleanup.observability import (
    EventEmitter,
    FanoutEventSink,
    LoggingEventSink,
)
from rust_cleanup.statsd_transport import UdpSender

if typ.TYPE_CHECKING:
    import pytest

_ENDPOINT = StatsdEndpoint("127.0.0.1")


def test_the_sink_sends_one_datagram_per_rendered_line(
    sender: RecordingSender,
) -> None:
    """A finish record reaches the collector as its rendered series."""
    StatsdEventSink(_ENDPOINT, sender).emit({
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
    StatsdEventSink(_ENDPOINT, sender).emit({
        "operation": "sweep",
        "lifecycle": "start",
    })

    assert not sender.lines, "a start boundary was sent"


def test_an_unreachable_exporter_is_reported_once_and_never_raised(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A send failure warns once and the sweep is left to continue."""
    sender = FailingSender()

    sink = StatsdEventSink(_ENDPOINT, sender)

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
        StatsdEventSink(_ENDPOINT, sender).emit({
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

    emitter.emit(
        "sweep", "finish", outcome="completed", target_path="/home/user/secret"
    )

    assert journal.records, "no record reached the journal"
    assert journal.records == export.records, "the sinks saw different records"
    assert journal.records[0]["outcome"] == "completed", (
        "the bounded field did not reach the destination"
    )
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

        StatsdEventSink(StatsdEndpoint(host, port), sender).emit({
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
    endpoint = StatsdEndpoint("collector..local", 9125)
    sender = UdpSender(endpoint)
    sink = StatsdEventSink(endpoint, sender)

    with caplog.at_level("WARNING", logger="rust_cleanup.metrics"):
        sink.emit({"operation": "sweep", "lifecycle": "finish"})
        sink.emit({"operation": "lock", "lifecycle": "finish"})

    warnings = [record for record in caplog.records if "StatsD endpoint" in record.msg]
    assert len(warnings) == 1, "the failure was not reported exactly once"


def test_a_numeric_host_is_resolved_without_a_lookup() -> None:
    """An IP literal never waits on the system resolver."""
    lookups: list[str] = []

    def forbid_resolver(*_args: object, **_kwargs: object) -> list[object]:
        """Fail the test if the resolver is consulted for a numeric host.

        Raises
        ------
        AssertionError
            Whenever the resolver is called, because a literal needs none.
        """
        lookups.append("lookup")
        message = "the resolver must not be consulted"
        raise AssertionError(message)

    with mock.patch.object(socket, "getaddrinfo", forbid_resolver):
        sender = datagram_sender(StatsdEndpoint("127.0.0.1", 9125))

    assert not lookups, "a numeric host contacted the resolver"
    assert sender is not None, "the numeric endpoint did not resolve"


def test_a_slow_resolution_is_abandoned_within_the_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A resolver that overruns the budget disables the export, not the sweep.

    ``getaddrinfo`` has no timeout, so a slow resolver would otherwise delay
    startup. The bounded wait abandons the lookup and the composition falls
    back to the journal sink, without waiting for the unfinished thread.
    """
    import time

    import rust_cleanup.statsd_transport as transport

    def slow_resolver(*_args: object, **_kwargs: object) -> list[object]:
        """Block past the budget, then return nothing useful.

        Returns
        -------
        list[object]
            An empty result, after the delay that exceeds the budget.
        """
        time.sleep(transport.RESOLVE_BUDGET_SECONDS + 5)
        return []

    monkeypatch.setattr(transport, "RESOLVE_BUDGET_SECONDS", 0.05)
    with mock.patch.object(socket, "getaddrinfo", slow_resolver):
        started = time.monotonic()
        sink = configured_event_sink({
            "RUST_CLEANUP_STATSD_ENDPOINT": "collector.example:9125"
        })
        elapsed = time.monotonic() - started

    assert isinstance(sink, LoggingEventSink), "a slow resolver kept the export"
    assert elapsed < transport.RESOLVE_BUDGET_SECONDS + 2, (
        f"resolution overran its budget by {elapsed:.2f}s"
    )
