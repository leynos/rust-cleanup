"""Parse the StatsD endpoint a deployment publishes telemetry to.

The endpoint is deployment configuration, not library configuration: it names a
host-local ``statsd_exporter`` listener and is read from the environment by
:func:`rust_cleanup.metrics.configured_event_sink`. Keeping the parser here
leaves the sink module to derive series from records and to send them.

:func:`statsd_endpoint_setting` keeps the three deployment outcomes distinct:
the variable is unset, it holds something that does not parse, or it names a
usable endpoint. This module reports the reason and never logs it, so the
composition root decides what an operator sees.
"""

import dataclasses
import os
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

STATSD_ENDPOINT_VARIABLE = "RUST_CLEANUP_STATSD_ENDPOINT"
DEFAULT_STATSD_PORT = 9125
_MIN_PORT = 1
_MAX_PORT = 65535


@dataclasses.dataclass(frozen=True, slots=True)
class StatsdEndpoint:
    """The UDP destination the metric lines are sent to.

    Attributes
    ----------
    host : str
        Host name or address of the collecting ``statsd_exporter``.
    port : int
        Its StatsD listener port, 9125 by default.
    """

    host: str
    port: int = DEFAULT_STATSD_PORT

    def __post_init__(self) -> None:
        """Reject an empty host or a port outside the UDP range.

        Raises
        ------
        ValueError
            If the host is empty or the port is not a valid UDP port.
        """
        if not self.host:
            msg = "a StatsD endpoint needs a host"
            raise ValueError(msg)
        if not _MIN_PORT <= self.port <= _MAX_PORT:
            msg = f"the StatsD port {self.port} is outside 1-65535"
            raise ValueError(msg)


@dataclasses.dataclass(frozen=True, slots=True)
class MalformedSetting:
    """A StatsD endpoint variable that was set but cannot be parsed.

    Attributes
    ----------
    value : str
        The text the operator wrote. It is kept so the caller can decide
        whether to name it; it is never logged by this module.
    error : ValueError
        The parse failure, whose message is safe to report.
    """

    value: str
    error: ValueError


# ``None`` means "not configured", which is the normal state; the other two
# members distinguish a typo from a usable endpoint.
type EndpointSetting = StatsdEndpoint | MalformedSetting | None


def parse_statsd_endpoint(text: str) -> StatsdEndpoint:
    """Parse a ``host`` or ``host:port`` StatsD endpoint.

    An IPv6 address must be bracketed so its colons cannot be confused with the
    port separator, as in ``[::1]:9125``.

    Parameters
    ----------
    text : str
        Endpoint expression from the environment.

    Returns
    -------
    StatsdEndpoint
        The parsed host and port.

    Raises
    ------
    ValueError
        If the expression is empty, has no host, or names an invalid port.

    Examples
    --------
    >>> parse_statsd_endpoint("127.0.0.1").port
    9125
    >>> parse_statsd_endpoint("collector:8126").port
    8126
    """
    expression = text.strip()
    if not expression:
        msg = "the StatsD endpoint is empty"
        raise ValueError(msg)
    host, port_text = _split_host(expression, text)
    if not host:
        msg = f"the StatsD endpoint {text!r} names no host"
        raise ValueError(msg)
    return StatsdEndpoint(host, _port_value(port_text, text))


def _split_host(expression: str, original: str) -> tuple[str, str]:
    """Split an endpoint expression into its host and port text.

    Returns
    -------
    tuple[str, str]
        The host, and the port text that follows it, which is empty when the
        endpoint names only a host.

    Raises
    ------
    ValueError
        If a bracketed IPv6 address is unterminated or is followed by text that
        is not a port, or if an unbracketed address contains a colon.
    """
    if expression.startswith("["):
        return _split_ipv6(expression, original)
    host, _, port_text = expression.partition(":")
    if ":" in port_text:
        msg = f"bracket an IPv6 address in the StatsD endpoint {original!r}"
        raise ValueError(msg)
    return host, port_text


def _split_ipv6(expression: str, original: str) -> tuple[str, str]:
    """Split a bracketed IPv6 endpoint into its host and port text.

    Returns
    -------
    tuple[str, str]
        The address inside the brackets and the port text that follows it.

    Raises
    ------
    ValueError
        If the address is unterminated or text follows it that is not a port.
    """
    host, separator, remainder = expression[1:].partition("]")
    if not separator:
        msg = f"unterminated IPv6 address in StatsD endpoint {original!r}"
        raise ValueError(msg)
    if not remainder:
        return host, ""
    if not remainder.startswith(":"):
        msg = f"unexpected text after the IPv6 address in {original!r}"
        raise ValueError(msg)
    return host, remainder[1:]


def _port_value(port_text: str, expression: str) -> int:
    """Return a validated UDP port, or the default when none was written.

    Returns
    -------
    int
        The port number the endpoint names.

    Raises
    ------
    ValueError
        If the port is not an integer from 1 through 65535.
    """
    if not port_text:
        return DEFAULT_STATSD_PORT
    try:
        port = int(port_text)
    except ValueError:
        msg = f"the StatsD endpoint {expression!r} has a non-numeric port"
        raise ValueError(msg) from None
    return port


def statsd_endpoint_setting(
    environment: cabc.Mapping[str, str] | None = None,
) -> EndpointSetting:
    """Read the deployment setting, preserving why it is unusable.

    The three outcomes are distinct on purpose. ``None`` means the variable was
    not set, which is the normal state. :class:`MalformedSetting` carries both
    the value that was written and the parse reason, so the composition root
    can report the problem without this function deciding whether to log. A
    :class:`StatsdEndpoint` is the usable case.

    Parameters
    ----------
    environment : collections.abc.Mapping[str, str] | None, default=None
        Environment to read. ``None`` reads the process environment.

    Returns
    -------
    EndpointSetting
        ``None`` when unset, a :class:`MalformedSetting` when the value cannot
        be parsed, or the parsed :class:`StatsdEndpoint`.

    Examples
    --------
    An unset variable is ``None``:
    >>> statsd_endpoint_setting({}) is None
    True
    A usable value parses:
    >>> environment = {STATSD_ENDPOINT_VARIABLE: "collector:8126"}
    >>> statsd_endpoint_setting(environment)
    StatsdEndpoint(host='collector', port=8126)
    A malformed value keeps its reason:
    >>> statsd_endpoint_setting({STATSD_ENDPOINT_VARIABLE: "host:notaport"}).error
    'the StatsD endpoint ... has a non-numeric port'
    """
    values = os.environ if environment is None else environment
    expression = values.get(STATSD_ENDPOINT_VARIABLE, "")
    if not expression.strip():
        return None
    try:
        return parse_statsd_endpoint(expression)
    except ValueError as error:
        return MalformedSetting(expression, error)
