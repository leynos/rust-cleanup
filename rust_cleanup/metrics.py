"""Publish bounded sweep telemetry as StatsD metrics.

:class:`~rust_cleanup.observability.EventEmitter` validates every record against
a fixed vocabulary; this module is the outbound adapter that sends the rendered
lines to a collector. It is an adapter over the existing ``EventSink`` port: the
sweep still depends on ``EventPort``, the vocabulary stays owned by
:mod:`rust_cleanup.observability`, and the names are derived from it by
:mod:`rust_cleanup.statsd_lines` rather than restated here.

The backend is decided in
[ADR 003](../docs/adr-003-statsd-metrics-export.md): a host-local
``statsd_exporter`` accumulates the series for Prometheus, and the endpoint is
deployment configuration read from
:data:`~rust_cleanup.statsd_endpoint.STATSD_ENDPOINT_VARIABLE`, so the TOML
schema, the command-line surface, and the library API are unchanged. An unset or
unusable endpoint disables the export and leaves the default logging sink
exactly as it was.

A send failure is reported once per invocation and then ignored. The export sits
beside the journal transcript, never in front of it: a stopped collector costs
metrics, never a sweep.
"""

import logging
import socket
import typing as typ

from rust_cleanup.observability import (
    EventSink,
    FanoutEventSink,
    LoggingEventSink,
)
from rust_cleanup.statsd_endpoint import (
    STATSD_ENDPOINT_VARIABLE,
    StatsdEndpoint,
    statsd_endpoint_from_environment,
)
from rust_cleanup.statsd_lines import render_statsd_lines

if typ.TYPE_CHECKING:
    import collections.abc as cabc

__all__ = [
    "STATSD_ENDPOINT_VARIABLE",
    "DatagramSender",
    "StatsdEndpoint",
    "StatsdEventSink",
    "configured_event_sink",
    "datagram_sender",
]

_LOGGER = logging.getLogger(__name__)


class DatagramSender(typ.Protocol):
    """Destination for one encoded metric line."""

    def send(self, payload: bytes, /) -> None:
        """Send one StatsD line.

        Parameters
        ----------
        payload : bytes
            One encoded metric line, without a trailing newline.

        Raises
        ------
        OSError
            If the datagram cannot be sent or the endpoint cannot be resolved.
        """


class _UdpSender:
    """Send datagrams to one endpoint, resolving its address at most once."""

    def __init__(self, endpoint: StatsdEndpoint) -> None:
        """Bind the sender to ``endpoint`` without contacting it."""
        self._endpoint = endpoint
        self._resolved: tuple[int, tuple[object, ...]] | None = None
        self._resolution_failed = False

    def send(self, payload: bytes, /) -> None:
        """Send one datagram, opening and closing its socket for the send.

        The socket is opened and closed around each datagram, so no descriptor
        outlives the call and the sink needs no close contract.

        Raises
        ------
        OSError
            If the endpoint cannot be resolved or the datagram cannot be sent.
        """  # ruff: ignore[docstring-extraneous-exception] - raised by socket calls.
        family, address = self._address()
        with socket.socket(family, socket.SOCK_DGRAM) as datagram:
            datagram.sendto(payload, address)  # type: ignore[arg-type] - resolved.

    def _address(self) -> tuple[int, tuple[object, ...]]:
        """Return the socket family and address, resolving them once.

        A failed resolution is remembered for the rest of the invocation. A
        sweep emits one datagram per series, so retrying a name the resolver
        has already rejected would repeat the lookup, and its latency, for
        every remaining line. Each later send still raises, which is what keeps
        the sink's warning once-per-invocation rather than silent.

        Returns
        -------
        tuple[int, tuple[object, ...]]
            The resolved family and the address a datagram is sent to.

        Raises
        ------
        OSError
            If the endpoint cannot be resolved, either now or earlier in this
            invocation.
        """
        if self._resolution_failed:
            msg = f"cannot resolve the StatsD endpoint host {self._endpoint.host!r}"
            raise OSError(msg)
        if self._resolved is None:
            self._resolved = self._resolve()
        return self._resolved

    def _resolve(self) -> tuple[int, tuple[object, ...]]:
        """Resolve the endpoint, reporting every failure as an ``OSError``.

        A host that fails IDNA encoding raises :class:`UnicodeError`, which is
        a :class:`ValueError` rather than an ``OSError``. Letting it escape
        would carry an export failure out of the sink and into the sweep's
        lock span, so it is converted here: the export is optional, and a bad
        hostname must cost metrics rather than a cleanup.

        Returns
        -------
        tuple[int, tuple[object, ...]]
            The resolved family and address on success.

        Raises
        ------
        OSError
            If the host cannot be resolved, including a name that cannot be
            encoded.
        """
        try:
            resolved = socket.getaddrinfo(
                self._endpoint.host,
                self._endpoint.port,
                type=socket.SOCK_DGRAM,
            )
        except UnicodeError as error:
            self._resolution_failed = True
            msg = f"cannot encode the StatsD endpoint host {self._endpoint.host!r}"
            raise OSError(msg) from error
        except OSError:
            self._resolution_failed = True
            raise
        family, _, _, _, sockaddr = resolved[0]
        return family, sockaddr


def datagram_sender(endpoint: StatsdEndpoint) -> DatagramSender:
    """Return the default UDP sender for ``endpoint``.

    Parameters
    ----------
    endpoint : StatsdEndpoint
        Collecting exporter to send metric lines to.

    Returns
    -------
    DatagramSender
        A sender that resolves the endpoint once and sends one datagram per
        call.
    """
    return _UdpSender(endpoint)


class StatsdEventSink:
    """Publish each accepted record as StatsD metric lines."""

    def __init__(
        self,
        endpoint: StatsdEndpoint,
        *,
        send: DatagramSender | None = None,
    ) -> None:
        """Bind the sink to ``endpoint`` and an injectable sender.

        Parameters
        ----------
        endpoint : StatsdEndpoint
            Collecting exporter this sink publishes to.
        send : DatagramSender | None, default=None
            Sender to use instead of the UDP adapter, so a test can capture
            encoded lines without opening a socket.
        """
        self._endpoint = endpoint
        self._send: DatagramSender = send or datagram_sender(endpoint)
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
                self._send.send(line.encode("utf-8"))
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
) -> EventSink:
    """Return the telemetry sink one invocation should publish through.

    The journal transcript is always kept; the StatsD export is added beside it
    only when an endpoint is configured. Keeping the composition here leaves
    the command line to wire one sink at its composition root.

    Parameters
    ----------
    environment : collections.abc.Mapping[str, str] | None, default=None
        Environment the endpoint is read from. ``None`` reads the process
        environment.

    Returns
    -------
    EventSink
        The logging sink alone, or the logging and StatsD sinks together.
    """
    logging_sink = LoggingEventSink()
    endpoint = statsd_endpoint_from_environment(environment)
    if endpoint is None:
        return logging_sink
    return FanoutEventSink((logging_sink, StatsdEventSink(endpoint)))
