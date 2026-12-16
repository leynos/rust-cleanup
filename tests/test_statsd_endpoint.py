"""Contracts for the StatsD endpoint the deployment configures.

The endpoint is optional deployment configuration, so these tests pin both how
it is parsed and what happens when it is absent or malformed: the export is
disabled, the reason is reported, and a sweep is never stopped by it.
"""

import pytest

from rust_cleanup.statsd_endpoint import (
    DEFAULT_STATSD_PORT,
    STATSD_ENDPOINT_VARIABLE,
    StatsdEndpoint,
    parse_statsd_endpoint,
    statsd_endpoint_from_environment,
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


def test_an_unset_or_empty_variable_disables_the_export() -> None:
    """An unconfigured host publishes nothing beyond its journal."""
    assert statsd_endpoint_from_environment({}) is None, "an unset variable exported"
    assert statsd_endpoint_from_environment({STATSD_ENDPOINT_VARIABLE: ""}) is None, (
        "an empty variable exported"
    )
    assert (
        statsd_endpoint_from_environment({STATSD_ENDPOINT_VARIABLE: "   "}) is None
    ), "a blank variable exported"


def test_a_configured_variable_supplies_the_endpoint() -> None:
    """A valid value is returned as the endpoint to publish to."""
    endpoint = statsd_endpoint_from_environment({
        STATSD_ENDPOINT_VARIABLE: "127.0.0.1:9126"
    })

    assert endpoint == StatsdEndpoint("127.0.0.1", 9126), "the endpoint was not read"


def test_a_malformed_variable_disables_the_export_and_reports_why(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A typo costs metrics, never a sweep: the export is disabled and named."""
    with caplog.at_level("WARNING", logger="rust_cleanup.statsd_endpoint"):
        endpoint = statsd_endpoint_from_environment({
            STATSD_ENDPOINT_VARIABLE: "host:notaport"
        })

    assert endpoint is None, "a malformed endpoint was accepted"
    assert STATSD_ENDPOINT_VARIABLE in caplog.text, "the variable was not named"
    assert "non-numeric port" in caplog.text, "the parse reason was not reported"
