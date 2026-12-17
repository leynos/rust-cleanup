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
import threading
import typing as typ

__all__ = ["DatagramSender", "UdpSender", "datagram_sender"]

from rust_cleanup.statsd_endpoint import StatsdEndpoint  # ruff: ignore[typing-only-first-party-import] - used at run time.

# The socket family and address a datagram is sent to, as ``getaddrinfo``
# returns them.
type Address = tuple[int, tuple[object, ...]]

# How long a name lookup may delay startup. A numeric host skips the lookup
# entirely; a name that overruns this budget disables the export rather than
# delaying cleanup.
RESOLVE_BUDGET_SECONDS = 2.0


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
        self._budget_seconds = RESOLVE_BUDGET_SECONDS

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
        self.resolve()
        family, address = self.address
        with socket.socket(family, socket.SOCK_DGRAM) as datagram:
            datagram.sendto(payload, address)  # type: ignore[arg-type] - resolved.

    def resolve(self) -> None:
        """Resolve the endpoint now, if it has not been resolved already.

        A command rather than an accessor, because it performs the name lookup
        and its budget wait. :attr:`address` is the pure accessor that reports
        the result.

        Raises
        ------
        OSError
            If the endpoint cannot be resolved.
        """  # ruff: ignore[docstring-extraneous-exception] - raised by _resolve.
        if self._address is None and not self._resolution_failed:
            self._address = self._resolve()

    @property
    def address(self) -> Address:
        """The resolved address, resolving the endpoint if it is not resolved yet.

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
        """Resolve the endpoint within a bounded budget, or fail as ``OSError``.

        A numeric host needs no lookup, so an IP literal resolves immediately
        and cannot be delayed by a slow or absent resolver. A name is resolved
        in a daemon thread and awaited only until the budget expires; a lookup
        that overruns is abandoned rather than waited for, and the export is
        disabled by the raised ``OSError``. The thread is a daemon so a resolver
        the standard library cannot cancel never keeps the process alive.

        Returns
        -------
        tuple[int, tuple[object, ...]]
            The resolved family and address on success.

        Raises
        ------
        OSError
            If the host cannot be resolved within the budget, including a name
            that cannot be encoded.
        """
        try:
            self._address = _resolve_within(self._endpoint, self._budget_seconds)
        except OSError:
            self._resolution_failed = True
            raise
        return self._address


def _resolve_within(endpoint: StatsdEndpoint, budget_seconds: float) -> Address:
    """Resolve ``endpoint`` now, waiting at most ``budget_seconds`` for a name.

    A numeric host is resolved without any thread, so an IP literal never
    depends on the system resolver. A name runs in a daemon thread that the
    caller waits for only up to the budget; an overrunning lookup is abandoned,
    because the standard library's resolver cannot be cancelled and waiting for
    it would delay cleanup.

    Returns
    -------
    tuple[int, tuple[object, ...]]
        The resolved family and the address a datagram is sent to.

    Raises
    ------
    OSError
        If the host cannot be resolved within the budget, including a name that
        cannot be encoded.
    """  # ruff: ignore[docstring-extraneous-exception] - raised by the helpers.
    if _is_numeric_host(endpoint.host):
        # A dotted-quad literal becomes an address directly; no resolver, and
        # so no lookup that could stall startup, is involved.
        return socket.AF_INET, (endpoint.host, endpoint.port)
    return _resolve_or_abandon(endpoint, budget_seconds)


def _is_numeric_host(host: str) -> bool:
    """Return whether ``host`` is an IPv4 literal, which needs no resolver.

    Returns
    -------
    bool
        ``True`` for a dotted-quad address, ``False`` for a name.
    """
    try:
        socket.inet_pton(socket.AF_INET, host)
    except OSError:
        return False
    return True


def _lookup(endpoint: StatsdEndpoint) -> Address:
    """Resolve ``endpoint`` in the calling thread.

    Returns
    -------
    tuple[int, tuple[object, ...]]
        The resolved family and address.

    Raises
    ------
    OSError
        If the host cannot be resolved, including a name that cannot be
        encoded.
    """
    try:
        family, _, _, _, sockaddr = socket.getaddrinfo(
            endpoint.host, endpoint.port, type=socket.SOCK_DGRAM
        )[0]
    except UnicodeError as error:
        msg = f"cannot encode the StatsD endpoint host {endpoint.host!r}"
        raise OSError(msg) from error
    return family, sockaddr


def _resolve_or_abandon(endpoint: StatsdEndpoint, budget_seconds: float) -> Address:
    """Resolve a name in a daemon thread, abandoning it past the budget.

    Returns
    -------
    tuple[int, tuple[object, ...]]
        The resolved family and address on success.

    Raises
    ------
    OSError
        If the lookup fails, or does not finish within ``budget_seconds``.
    """
    outcome: list[object] = []

    def lookup() -> None:
        """Record the resolved address or the raised failure."""
        try:
            outcome.append(_lookup(endpoint))
        except BaseException as error:  # ruff: ignore[blind-except] - reported below.
            outcome.append(error)

    worker = threading.Thread(target=lookup, name="statsd-resolve", daemon=True)
    worker.start()
    worker.join(budget_seconds)
    if worker.is_alive():
        msg = f"resolving the StatsD endpoint host timed out after {budget_seconds:g}s"
        raise OSError(msg)
    if not outcome:
        msg = "the StatsD resolver returned no result"
        raise OSError(msg)
    match outcome[0]:
        case OSError() as error:
            raise error
        case (int() as family, tuple() as sockaddr):
            return family, sockaddr
        case _:
            msg = "the StatsD resolver returned an unexpected result"
            raise OSError(msg)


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
    sender.resolve()
    return sender
