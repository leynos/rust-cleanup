"""Compose the StatsD export over the existing telemetry sink port.

:class:`~rust_cleanup.observability.EventEmitter` validates every record against
a fixed vocabulary; :class:`StatsdEventSink` turns each accepted record into
lines and hands them to a transport. It is an adapter over the existing
``EventSink`` port: the sweep still depends on ``EventPort``, the vocabulary
stays owned by :mod:`rust_cleanup.observability`, and the names are derived from
it by :mod:`rust_cleanup.statsd_lines` rather than restated here.

The backend is decided in
[ADR 003](../docs/adr-003-statsd-metrics-export.md): a host-local
``statsd_exporter`` accumulates the series for Prometheus, and the endpoint is
deployment configuration read from
:data:`~rust_cleanup.statsd_endpoint.STATSD_ENDPOINT_VARIABLE`, so the TOML
schema, the command-line surface, and the library API are unchanged.

Three parts stay separate, each with one job:

- :mod:`rust_cleanup.statsd_endpoint` parses the deployment setting and reports
  an unset value, a malformed value, and a usable endpoint as distinct outcomes.
- :mod:`rust_cleanup.statsd_transport` resolves the endpoint and sends datagrams.
- This module turns records into lines, applies the warn-once policy, and wires
  the export beside the journal transcript.

A send failure is reported once per invocation and then ignored, and the
composition resolves the endpoint while the command line starts, before the
invocation lock. The export sits beside the journal transcript, never in front
of it: a stopped collector costs metrics, never a sweep.
"""

import collections.abc as cabc
import logging

from rust_cleanup.observability import (
    EventSink,
    FanoutEventSink,
    LoggingEventSink,
)
from rust_cleanup.statsd_endpoint import (
    STATSD_ENDPOINT_VARIABLE,
    MalformedSetting,
    StatsdEndpoint,
    statsd_endpoint_setting,
)
from rust_cleanup.statsd_lines import render_statsd_lines
from rust_cleanup.statsd_transport import DatagramSender, datagram_sender

__all__ = [
    "STATSD_ENDPOINT_VARIABLE",
    "DatagramSender",
    "Resolver",
    "StatsdEndpoint",
    "StatsdEventSink",
    "configured_event_sink",
    "datagram_sender",
]

_LOGGER = logging.getLogger(__name__)

# Turn one endpoint into a sender, or return ``None`` when its name cannot be
# resolved. Injecting this keeps the composition free of name lookup, so the
# command line performs it explicitly.
type Resolver = cabc.Callable[[StatsdEndpoint], DatagramSender | None]


def resolve_endpoint(endpoint: StatsdEndpoint) -> DatagramSender | None:
    """Resolve ``endpoint`` now and return a sender, or ``None`` if it fails.

    Resolution happens at composition time rather than on the first send. The
    first exported record is the lock outcome, emitted while the invocation
    lock is held just before the sweep, so resolving there would delay
    reclamation for the resolver's own timeout. A name that cannot be resolved
    is reported once and the export is skipped; the journal transcript and the
    cleanup are unaffected.

    Parameters
    ----------
    endpoint : StatsdEndpoint
        Collecting exporter to resolve.

    Returns
    -------
    DatagramSender | None
        A sender bound to the resolved address, or ``None`` when the endpoint
        cannot be resolved.

    Examples
    --------
    A loopback endpoint resolves without contacting a collector:
    >>> resolve_endpoint(StatsdEndpoint("127.0.0.1")) is not None
    True
    """
    try:
        return datagram_sender(endpoint)
    except OSError as error:
        _LOGGER.warning(
            "cannot resolve the StatsD endpoint at %s:%d; disabling the export: %s",
            endpoint.host,
            endpoint.port,
            error,
        )
        return None


class StatsdEventSink:
    """Publish each accepted record as StatsD metric lines."""

    def __init__(self, endpoint: StatsdEndpoint, sender: DatagramSender) -> None:
        """Bind the sink to the endpoint it describes and a resolved sender.

        Parameters
        ----------
        endpoint : StatsdEndpoint
            Collecting exporter this sink publishes to, named in a warning.
        sender : DatagramSender
            Transport already bound to the endpoint's address.

        Examples
        --------
        >>> sent = []
        >>> class Capture:
        ...     def send(self, payload, /):
        ...         sent.append(payload)
        >>> sink = StatsdEventSink(StatsdEndpoint("127.0.0.1"), Capture())
        >>> sink.emit({"operation": "sweep", "lifecycle": "start"})
        >>> sent
        []
        >>> sink.emit({"operation": "sweep", "lifecycle": "finish"})
        >>> sent
        [b'rust_cleanup.sweep.span:1|c|#outcome:unset,mode:unset,dry_run:unset']
        """
        self._endpoint = endpoint
        self._sender = sender
        self._reported_failure = False

    def emit(self, record: cabc.Mapping[str, object]) -> None:
        """Publish one bounded record as StatsD metric lines.

        Parameters
        ----------
        record : collections.abc.Mapping[str, object]
            Record already validated against the telemetry vocabulary.
        """
        for line in render_statsd_lines(record):
            try:
                self._sender.send(line.encode("utf-8"))
            except OSError as error:
                self._report_failure(error)

    def _report_failure(self, error: OSError) -> None:
        """Warn once about an unreachable exporter, then stay quiet.

        The timer runs every few minutes, so reporting each of a sweep's
        datagrams would fill the journal with the same explanation. One warning
        per invocation is enough to show the export is not working.
        """
        if self._reported_failure:
            return
        self._reported_failure = True
        _LOGGER.warning(
            "cannot publish telemetry to the StatsD endpoint at %s:%d: %s",
            self._endpoint.host,
            self._endpoint.port,
            error,
        )


def configured_event_sink(
    environment: cabc.Mapping[str, str] | None = None,
    *,
    resolve: Resolver = resolve_endpoint,
) -> EventSink:
    """Return the telemetry sink one invocation should publish through.

    The journal transcript is always kept; the StatsD export is added beside it
    only when the environment names a usable endpoint and that endpoint
    resolves. A malformed value is reported and treated as unconfigured, which
    keeps the failure out of the sweep.

    Parameters
    ----------
    environment : collections.abc.Mapping[str, str] | None, default=None
        Environment the endpoint is read from. ``None`` reads the process
        environment.
    resolve : Resolver, default=resolve_endpoint
        Turns an endpoint into a sender, or ``None`` when it cannot be
        resolved, so a caller can supply the transport and a test can inject
        one.

    Returns
    -------
    EventSink
        The logging sink alone, or the logging and StatsD sinks together.

    Examples
    --------
    An unconfigured host keeps only the journal transcript:
    >>> type(configured_event_sink({})).__name__
    'LoggingEventSink'

    A configured one publishes through the journal and the export together:
    >>> sink = configured_event_sink({"RUST_CLEANUP_STATSD_ENDPOINT": "127.0.0.1"})
    >>> type(sink).__name__
    'FanoutEventSink'
    """
    logging_sink = LoggingEventSink()
    setting = statsd_endpoint_setting(environment)
    if setting is None:
        return logging_sink
    if isinstance(setting, MalformedSetting):
        _report_malformed(setting)
        return logging_sink
    sender = resolve(setting)
    if sender is None:
        return logging_sink
    return FanoutEventSink((logging_sink, StatsdEventSink(setting, sender)))


def _report_malformed(setting: MalformedSetting) -> None:
    """Report a malformed endpoint without naming the value that failed.

    The warning names the variable and the parse reason, never the value
    itself: it is deployment input, and this package keeps configuration
    content out of its diagnostics.
    """
    _LOGGER.warning(
        "disabling telemetry export; %s is invalid: %s",
        STATSD_ENDPOINT_VARIABLE,
        setting.error,
    )
