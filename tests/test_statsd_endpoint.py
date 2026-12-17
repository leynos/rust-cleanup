"""Contracts for the StatsD endpoint the deployment configures.

The endpoint is optional deployment configuration, so these tests pin both how
it is parsed and what happens when it is absent or malformed: the export is
disabled, the reason is reported, and a sweep is never stopped by it.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from rust_cleanup.statsd_endpoint import (
    DEFAULT_STATSD_PORT,
    STATSD_ENDPOINT_VARIABLE,
    MalformedSetting,
    StatsdEndpoint,
    parse_statsd_endpoint,
    statsd_endpoint_setting,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("127.0.0.1", StatsdEndpoint("127.0.0.1", DEFAULT_STATSD_PORT)),
        ("collector", StatsdEndpoint("collector", DEFAULT_STATSD_PORT)),
        ("collector:8126", StatsdEndpoint("collector", 8126)),
        ("[::1]", StatsdEndpoint("::1", DEFAULT_STATSD_PORT)),
        ("[::1]:9126", StatsdEndpoint("::1", 9126)),
        ("  spaced:9125  ", StatsdEndpoint("spaced", 9125)),
    ],
)
def test_endpoints_parse_into_a_host_and_port(
    text: str, expected: StatsdEndpoint
) -> None:
    """A host alone takes the default port; a port overrides it."""
    assert parse_statsd_endpoint(text) == expected, "the endpoint parsed differently"


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "empty"),
        ("   ", "empty"),
        (":9125", "names no host"),
        ("host:0", "outside 1-65535"),
        ("host:65536", "outside 1-65535"),
        ("host:notaport", "non-numeric port"),
        ("[::1", "unterminated IPv6"),
        ("[::1]junk", "unexpected text"),
        ("::1:9125", "bracket an IPv6"),
        ("host:1:2", "bracket an IPv6"),
    ],
)
def test_malformed_endpoints_are_rejected_with_their_reason(
    text: str, reason: str
) -> None:
    """A malformed endpoint fails with a reason the warning can carry."""
    with pytest.raises(ValueError, match=reason):
        parse_statsd_endpoint(text)


def test_the_dataclass_rejects_a_port_outside_the_udp_range() -> None:
    """Constructing an endpoint directly applies the same port bound."""
    with pytest.raises(ValueError, match="outside 1-65535"):
        StatsdEndpoint("host", 0)


def test_an_unset_or_empty_variable_is_not_configured() -> None:
    """An unconfigured host publishes nothing beyond its journal."""
    assert statsd_endpoint_setting({}) is None, "an unset variable was configured"
    assert statsd_endpoint_setting({STATSD_ENDPOINT_VARIABLE: ""}) is None, (
        "an empty variable was configured"
    )
    assert statsd_endpoint_setting({STATSD_ENDPOINT_VARIABLE: "   "}) is None, (
        "a blank variable was configured"
    )


def test_a_configured_variable_supplies_the_endpoint() -> None:
    """A valid value is returned as the endpoint to publish to."""
    setting = statsd_endpoint_setting({STATSD_ENDPOINT_VARIABLE: "127.0.0.1:9126"})

    assert setting == StatsdEndpoint("127.0.0.1", 9126), "the endpoint was not read"


def test_a_malformed_variable_is_distinct_from_an_unset_one() -> None:
    """A typo is reported as malformed, not silently treated as unconfigured.

    The parse failure is carried rather than logged here, so the composition
    root decides what an operator sees and the parser stays free of policy.
    """
    setting = statsd_endpoint_setting({STATSD_ENDPOINT_VARIABLE: "host:notaport"})

    assert isinstance(setting, MalformedSetting), "a malformed value looked unset"
    assert setting.value == "host:notaport", "the written value was not kept"
    assert "non-numeric port" in str(setting.error), "the parse reason was lost"


@given(
    port=st.integers(min_value=1, max_value=65535),
    host=st.text(
        alphabet=st.characters(blacklist_characters=":[] \t\n"),
        min_size=1,
        max_size=40,
    ),
)
def test_any_valid_port_and_colon_free_host_constructs(port: int, host: str) -> None:
    """The dataclass accepts every port in range for any colon-free host."""
    endpoint = StatsdEndpoint(host, port)

    assert endpoint.port == port, "the port was altered"
    assert endpoint.host == host, "the host was altered"


@given(port=st.integers().filter(lambda value: not 1 <= value <= 65535))
def test_any_port_outside_the_range_is_rejected(port: int) -> None:
    """Every integer outside 1-65535 is refused, not clamped or wrapped."""
    with pytest.raises(ValueError, match="outside 1-65535"):
        StatsdEndpoint("collector", port)


@given(port=st.integers(min_value=1, max_value=65535))
def test_a_bare_host_round_trips_through_the_parser(port: int) -> None:
    """A resolved endpoint renders and re-parses to the same host and port."""
    endpoint = parse_statsd_endpoint(f"collector:{port}")

    assert endpoint == StatsdEndpoint("collector", port), "the parser changed the value"


def test_a_malformed_value_never_reaches_the_reported_message() -> None:
    """The parse reason is value-free, so a configured path or secret is not logged.

    The warning names the variable and the reason only. A value such as a
    hostname that happens to look like a path must not be echoed back into the
    journal through the error text.
    """
    configured = "/home/user/private.example:notaport"
    setting = statsd_endpoint_setting({STATSD_ENDPOINT_VARIABLE: configured})

    assert isinstance(setting, MalformedSetting), "a malformed value looked usable"
    message = str(setting.error)
    assert configured not in message, "the configured value leaked into the reason"
    assert not any(part in message for part in ("/home/user", "private", "example")), (
        f"a configured value fragment reached the reason: {message!r}"
    )
