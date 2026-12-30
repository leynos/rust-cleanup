"""Discriminate a bounded synthetic response from independent engine evidence."""

import contextlib
import dataclasses
import json
import os
import socket
import typing as typ

import managed_podman_inspection as inspection
import pytest
from hypothesis import given
from hypothesis import strategies as st
from managed_podman_worker import Ticket

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_TICKET = Ticket("a" * 40, "b" * 32, "c" * 64, "inspection", "d" * 32)
_EXPECTED = inspection.Query(
    ticket=_TICKET,
    previous="e" * 64,
    engine="f" * 64,
    store="1" * 64,
    image="2" * 64,
    container="3" * 64,
    generation=2,
)


def _response(**changed: object) -> bytes:
    """Construct a standalone example without calling the receiving code.

    Returns
    -------
    bytes
        One complete canonical fixture report, optionally with a changed field.
    """
    values = {
        "kind": "synthetic-container-exists",
        "version": "5.8.9",
        "worker": os.getpid(),
        "ticket": dataclasses.asdict(_TICKET),
        "previous": "e" * 64,
        "generation": 2,
        "engine": "f" * 64,
        "store": "1" * 64,
        "image": "2" * 64,
        "container": "3" * 64,
        "exit": 1,
        "stdout": "",
        "stderr": "",
    }
    return json.dumps(values | changed, sort_keys=True, separators=(",", ":")).encode()


@contextlib.contextmanager
def _delivered(data: bytes) -> cabc.Generator[socket.socket]:
    """Use real local packet boundaries, including EOF without a reply.

    Yields
    ------
    socket.socket
        The receiving endpoint of an isolated same-process transport control.
    """
    reader, writer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with reader, writer:
        if data:
            writer.sendall(data)
        writer.shutdown(socket.SHUT_WR)
        yield reader


def _reject(packet: bytes, expected: inspection.Query) -> None:
    """Require packet refusal, for example after replacing the original ID."""
    with (
        _delivered(packet) as channel,
        pytest.raises(ValueError, match="wrong pilot packet"),
    ):
        expected.compare(channel, os.getpid())


def test_complete_reply() -> None:
    """A known synthetic absence permits comparison, without a journal write."""
    with _delivered(_response()) as channel:
        assert _EXPECTED.compare(channel, os.getpid()) is None, "granted authority"


@pytest.mark.parametrize(
    "change",
    [
        {"exit": 0},
        {"exit": 125},
        {"exit": True},
        {"exit": 1.0},
        {"exit": -1},
        {"kind": "transport-error"},
        {"version": "5.8.8"},
        {"worker": 0},
        {"generation": 1},
        {"stdout": "missing"},
        {"stderr": "timeout"},
        {"absent": True},
        {"container": "3" * 12},
        {"ticket": dataclasses.asdict(dataclasses.replace(_TICKET, source="9" * 40))},
    ],
)
def test_wrong_response(change: dict) -> None:
    """A transport error, stale identity or output cannot mean absence."""
    _reject(_response(**change), _EXPECTED)


@pytest.mark.parametrize("key", ["previous", "engine", "store", "image", "container"])
def test_independent_change(key: str) -> None:
    """A self-consistent report cannot supply its own external authority."""
    changed = dataclasses.replace(_EXPECTED, **{key: "4" * 64})
    _reject(_response(), changed)


@pytest.mark.parametrize(
    "packet",
    [
        b"",
        _response()[:-1],
        _response() + b"\n",
        _response() + b"x" * 1024,
        b'{"exit":1,' + _response()[1:],
    ],
    ids=["lost", "short", "suffix", "oversize", "duplicate"],
)
def test_exact_packet(packet: bytes) -> None:
    """Truncation, missing replies and duplicate fields refuse progression."""
    _reject(packet, _EXPECTED)


@given(st.integers(min_value=0, max_value=7), st.integers(min_value=0, max_value=1023))
def test_one_bit_change(bit: int, index: int) -> None:
    """No one-bit change to a canonical packet preserves its interpretation."""
    data = bytearray(_response())
    data[index % len(data)] ^= 1 << bit
    _reject(bytes(data), _EXPECTED)


@pytest.mark.parametrize("generation", [-1, True, 8, 2.0])
def test_invalid_generation(generation: object) -> None:
    """A boolean or out-of-range generation cannot select a receipt slot."""
    with pytest.raises(ValueError, match="invalid inspection generation"):
        dataclasses.replace(_EXPECTED, generation=typ.cast("int", generation))


def test_reject_partial_identity() -> None:
    """A short ID cannot be accepted even if both endpoints repeat it."""
    with pytest.raises(ValueError, match="incomplete inspection pin"):
        dataclasses.replace(_EXPECTED, container="3" * 12)
