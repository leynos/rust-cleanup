"""Send rendered metric lines to one StatsD endpoint over UDP.

This is the transport half of the export. It owns address resolution and the
UDP socket, and nothing else: no record is interpreted here, and no failure is
reported here. :mod:`rust_cleanup.metrics` composes it with the sink that
decides which lines to send and when to warn.

Resolution is a separate, explicit step rather than something the first send
triggers. The first exported record is the lock outcome, emitted while the
invocation lock is held just before the sweep, so a resolver consulted then
would delay reclamation for its own timeout. The composition root resolves
first, inside the lock-free startup, and hands the sender an address it already
has.
"""

import socket
import typing as typ

__all__ = ["DatagramSender", "UdpSender", "datagram_sender"]

if typ.TYPE_CHECKING:
    from rust_cleanup.statsd_endpoint import StatsdEndpoint

# The socket family and address a datagram is sent to, as ``getaddrinfo``
# returns them.
type Address = tuple[int, tuple[object, ...]]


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
            If the datagram cannot be sent.

        Examples
        --------
        Any object with this method is a sender, so a test can record lines:
        >>> class Capture:
        ...     def send(self, payload, /):
        ...         print(payload.decode())
        >>> Capture().send(b"rust_cleanup.sweep.span:1|c")
        rust_cleanup.sweep.span:1|c
        """


class UdpSender:
    """Send datagrams to one endpoint whose address is already resolved."""

    def __init__(
        self,
        endpoint: StatsdEndpoint,
        address: Address | None = None,
    ) -> None:
        """Bind the sender to ``endpoint`` and an optional resolved address.

        Parameters
        ----------
        endpoint : StatsdEndpoint
            Collecting exporter this sender publishes to.
        address : tuple[int, tuple[object, ...]] | None, default=None
            The family and address to send to, or ``None`` to resolve on the
            first send. :func:`datagram_sender` always supplies one, so the
            no-argument path exists only for a caller that resolves late on
            purpose.
        """
        self._endpoint = endpoint
        self._address = address
        self._resolution_failed = False

    def send(self, payload: bytes, /) -> None:
        """Send one datagram, opening and closing its socket for the send.

        The socket is opened and closed around each datagram, so no descriptor
        outlives the call and the sender needs no close contract.

        Raises
        ------
        OSError
            If the endpoint has not been resolved and cannot be, or the
            datagram cannot be sent.
        """  # ruff: ignore[docstring-extraneous-exception] - raised by socket calls.
        family, address = self.resolved()
        with socket.socket(family, socket.SOCK_DGRAM) as datagram:
            datagram.sendto(payload, address)  # type: ignore[arg-type] - resolved.

    def resolved(self) -> Address:
        """Return the resolved address, resolving the endpoint if needed.

        A failed resolution is remembered for the rest of the invocation. A
        sweep emits one datagram per series, so retrying a name the resolver
        has already rejected would repeat the lookup, and its latency, for
        every remaining line. Each later send still raises, which is what lets
        the sink keep one warning per invocation without sending silently.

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
        if self._address is None and not self._resolution_failed:
            self._address = self._resolve()
        if self._address is None:
            msg = f"cannot resolve the StatsD endpoint host {self._endpoint.host!r}"
            raise OSError(msg)
        return self._address

    def _resolve(self) -> Address:
        """Resolve the endpoint, reporting every failure as an ``OSError``.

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
    """Return a UDP sender whose endpoint is already resolved.

    Parameters
    ----------
    endpoint : StatsdEndpoint
        Collecting exporter to send metric lines to.

    Returns
    -------
    DatagramSender
        A sender bound to the resolved address, sending one datagram per call.

    Raises
    ------
    OSError
        If the endpoint cannot be resolved.

    Examples
    --------
    The endpoint is resolved here, so the call raises if its name cannot be
    resolved, and the socket opens only on the first send:
    >>> from rust_cleanup.statsd_endpoint import StatsdEndpoint
    >>> sender = datagram_sender(StatsdEndpoint("127.0.0.1", 9125))
    >>> callable(sender.send)
    True
    """  # ruff: ignore[docstring-extraneous-exception] - raised by UdpSender.resolved.
    sender = UdpSender(endpoint)
    sender.resolved()
    return sender
