"""Challenge failed-start recovery without invoking any host commands."""

import asyncio
from unittest import mock

import managed_capability_lifetime as lifetime
import pytest
from managed_capability_commands import Commands


@pytest.mark.parametrize(
    "failure", [ValueError, KeyboardInterrupt, asyncio.CancelledError]
)
def test_recovery_reaches_slice_and_linger_despite_failure_or_interruption(
    failure: type[BaseException],
) -> None:
    """Actual recovery ordering retains every owned obligation and interruption."""
    selected = mock.Mock(spec=Commands)
    selected.unit = mock.Mock(side_effect=[failure("service stop"), None])
    selected.manager = mock.Mock(side_effect=OSError("manager stop"))
    receipt = {"status": "failed", "service_start_attempted": True}
    if failure is ValueError:
        lifetime._recover(selected, receipt)
    else:
        with pytest.raises(failure, match="service stop"):
            lifetime._recover(selected, receipt)
    assert selected.mock_calls[:2] == [
        mock.call.unit("stop"),
        mock.call.unit("stop-slice"),
    ], "recovery failed to attempt its owned service and slice in order"
    assert selected.mock_calls[2:] == [
        mock.call.manager("stop"),
        mock.call.linger(enabled=False),
    ], "an earlier failure suppressed the remaining manager and linger actions"
    assert receipt["recovery"] == [
        failure.__name__,
        "command-returned",
        "OSError",
        "command-returned",
    ], "recovery lost an actual attempt or claimed a failed one returned"
    assert receipt["status"] == "failed", "recovery changed the failed attempt's status"
    assert "retirement" not in receipt, (
        "recovery commands became positive retirement evidence"
    )


def test_recovery_does_not_stop_an_unattempted_service_or_slice() -> None:
    """No fixed unit stop is authorized before this fixture attempted its start."""
    selected = mock.Mock(spec=Commands)
    receipt = {"status": "failed"}
    lifetime._recover(selected, receipt)
    assert selected.mock_calls == [
        mock.call.manager("stop"),
        mock.call.linger(enabled=False),
    ], "recovery targeted a unit whose start was never attempted"
    assert receipt["recovery"] == ["command-returned", "command-returned"], (
        "the earlier failure lost its two remaining recovery attempts"
    )
