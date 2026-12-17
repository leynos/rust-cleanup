"""Senders and arrangements shared by the metrics contracts.

The sink and CLI suites both need a sender that records what the adapter offered
instead of opening a socket. Keeping the two implementations here stops a later
split from forking them and letting the metrics contracts record differently.
"""

import typing as typ

import pytest
from conftest import make_target

if typ.TYPE_CHECKING:
    from pathlib import Path


class RecordingSender:
    """Capture the metric lines the sink offered, decoded, in order.

    Attributes
    ----------
    lines : list[str]
        Every metric line the sink asked to send, decoded, in order.
    """

    def __init__(self) -> None:
        """Start with no captured lines."""
        self.lines: list[str] = []

    def send(self, payload: bytes, /) -> None:
        """Capture one encoded metric line.

        Parameters
        ----------
        payload : bytes
            One encoded StatsD line.
        """
        self.lines.append(payload.decode("utf-8"))


class FailingSender:
    """Fail every send the way an absent collector does.

    Attributes
    ----------
    attempts : list[bytes]
        Every payload the sink offered, in order.
    """

    def __init__(self, message: str = "connection refused") -> None:
        """Fail every send with ``message``.

        Parameters
        ----------
        message : str, default="connection refused"
            Error text carried by every raised ``OSError``.
        """
        self.message = message
        self.attempts: list[bytes] = []

    def send(self, payload: bytes, /) -> None:
        """Record ``payload`` and raise the configured failure.

        Parameters
        ----------
        payload : bytes
            The line the sink asked to send.

        Raises
        ------
        OSError
            For every payload, carrying the configured message.
        """
        self.attempts.append(payload)
        raise OSError(self.message)


def arrange_stale_target(root: Path) -> Path:
    """Create the one stale, cache-marked target a metrics sweep needs.

    The metrics suites need a candidate old enough to plan and delete, and an
    arrangement that differs between them would let two contracts assert
    against different trees. The mtime is a fixed instant rather than a
    relative one, so a sweep whose clock is scripted sees the same activity.

    Parameters
    ----------
    root : Path
        Scan root the target is created under.

    Returns
    -------
    Path
        The created target directory.
    """
    return make_target(root, "stale", 1)


@pytest.fixture
def sender() -> RecordingSender:
    """Provide a fresh capturing sender for one test.

    Returns
    -------
    RecordingSender
        A sender with no captured lines.
    """
    return RecordingSender()
