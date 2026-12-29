"""Protect the launcher and custody startup boundary.

The launcher consumes the outcome to decide whether execution may proceed.
These tests keep refusal ahead of diagnostic transport failures.
"""

from pathlib import Path
from unittest import mock

from rust_cleanup.lease_custody import CustodianStart
from rust_cleanup.lease_strict_start import StartPorts, start_strict


def test_refusal_precedes_diagnostics() -> None:
    """The refusal completes before a failing diagnostic sink is invoked."""
    calls: list[str] = []

    def refuse(message: str) -> int:
        """Record completed refusal.

        Returns
        -------
        int
            Refusal exit status.
        """
        assert message.endswith("fork-failed"), message
        calls.append("refused")
        return 2

    def report(_category: str) -> None:
        """Require prior refusal before diagnostic failure.

        Raises
        ------
        OSError
            Simulated diagnostic delivery failure.
        """
        assert calls == ["refused"], calls
        message = "diagnostic unavailable"
        raise OSError(message)

    ports = StartPorts(
        mock.Mock(return_value=CustodianStart(None, "fork-failed")),
        refuse,
        report,
        mock.Mock(),
    )
    outcome = start_strict(ports, Path("registry"), (4,))
    assert outcome.channel is None, outcome
    assert outcome.status == 2, outcome


def test_channel_skips_refusal_and_diagnostics() -> None:
    """Successful custody passes ownership directly to workload execution."""
    channel = mock.Mock()
    refuse = mock.Mock(side_effect=AssertionError("unexpected refusal"))
    report = mock.Mock(side_effect=AssertionError("unexpected diagnostic"))
    ports = StartPorts(
        mock.Mock(return_value=CustodianStart(channel)), refuse, report, mock.Mock()
    )
    outcome = start_strict(ports, Path("registry"), (4,))
    assert outcome.channel is channel, outcome
    assert outcome.status == 0, outcome
