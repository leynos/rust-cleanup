"""Check packet limits independently of transport mismatches."""

import contextlib
import dataclasses
import hashlib
import json
import os

import managed_podman_inspection as inspection
import pytest
from test_managed_podman_inspection import (
    _EXPECTED,
    _INPUTS,
    _OUTPUTS,
    _REPORTS,
    _TICKET,
    _TURN,
    _delivered,
    _response,
)

_CREATED = dataclasses.replace(_TICKET, phase="created")
_BAD = ["e" * 63, "e" * 65, "E" * 64, "x" * 64]


@pytest.mark.parametrize("pin", _BAD)
@pytest.mark.parametrize(
    "field", ["executable", "configuration", "store", "base", "recipe", "context"]
)
def test_input_pin(field: str, pin: str) -> None:
    """All six input digests require full lower-case hexadecimal text."""
    with pytest.raises(ValueError, match="incomplete engine or image input"):
        dataclasses.replace(_INPUTS, **{field: pin})


@pytest.mark.parametrize("pin", _BAD)
@pytest.mark.parametrize(
    "field",
    ["base_image", "image", "configuration", "packages", "repositories", "container"],
)
def test_output_pin(field: str, pin: str) -> None:
    """An incomplete independent observation cannot certify a phase."""
    with pytest.raises(ValueError, match="incomplete observed identity"):
        dataclasses.replace(_OUTPUTS, **{field: pin})


def test_unknown_phase() -> None:
    """A foreign phase cannot select the final observation by default."""
    with pytest.raises(ValueError, match="unknown observation phase"):
        _INPUTS.facts("unknown", _TICKET.attempt, _OUTPUTS)


def test_invalid_attempt() -> None:
    """Even the first phase requires a complete attempt label."""
    with pytest.raises(ValueError, match="different pilot label"):
        _INPUTS.facts("inputs", "a" * 31, _OUTPUTS)


@pytest.mark.parametrize("previous", _BAD)
def test_prior_digest(previous: str) -> None:
    """Reject a malformed predecessor before reading the channel."""
    with (
        _delivered(b"") as channel,
        pytest.raises(ValueError, match="invalid previous receipt"),
    ):
        inspection.Phase(_CREATED, previous).compare(
            channel, os.getpid(), _REPORTS["created"], _TURN
        )


@pytest.mark.parametrize("turn", [b"r" * 15, b"r" * 17])
def test_release_width(turn: bytes) -> None:
    """A malformed release is a local input error even at EOF."""
    with (
        _delivered(b"") as channel,
        pytest.raises(ValueError, match="invalid pilot release identifier"),
    ):
        inspection.Phase(_CREATED, "e" * 64).compare(
            channel, os.getpid(), _REPORTS["created"], turn
        )


@pytest.mark.parametrize("size", [1024, 1025])
def test_expected_size_includes_release(size: int) -> None:
    """Use the same bytes on both sides of each comparison."""
    pid = os.getpid()
    previous = "e" * 64
    binding = json.loads(_CREATED.message("facts", pid))
    facts = {**_REPORTS["created"], "padding": ""}
    packet = [binding, previous, facts]
    empty = json.dumps(packet, sort_keys=True, separators=(",", ":")).encode()
    facts["padding"] = "p" * (size - len(empty) - len(_TURN))
    data = json.dumps(packet, sort_keys=True, separators=(",", ":")).encode()
    assert len(data + _TURN) == size, size
    phase = inspection.Phase(_CREATED, previous)
    with _delivered(data) as channel:
        if size == 1025:
            with pytest.raises(ValueError, match="oversized pilot reply"):
                phase.compare(channel, pid, facts, _TURN)
        else:
            digest = phase.compare(channel, pid, facts, _TURN)
            assert digest == hashlib.sha256(data + _TURN).hexdigest(), digest


@pytest.mark.parametrize("comparison", ["query", "phase"])
@pytest.mark.parametrize("identity", ["actual", "zero", "adjacent"])
def test_connected_peer(comparison: str, identity: str) -> None:
    """Matching packet fields cannot replace the observed socket endpoint."""
    pid = {"actual": os.getpid(), "zero": 0, "adjacent": os.getpid() + 1}[identity]
    previous = "e" * 64
    facts = _REPORTS["created"]
    if comparison == "phase":
        binding = json.loads(_CREATED.message("facts", pid))
        data = json.dumps(
            [binding, previous, facts], sort_keys=True, separators=(",", ":")
        ).encode()
    else:
        data = _response(worker=pid)
    refusal = pytest.raises(ValueError, match="different pilot peer")
    with (
        _delivered(data) as channel,
        contextlib.nullcontext() if identity == "actual" else refusal,
    ):
        if comparison == "phase":
            digest = inspection.Phase(_CREATED, previous).compare(
                channel, pid, facts, _TURN
            )
            assert digest == hashlib.sha256(data + _TURN).hexdigest(), digest
        else:
            assert _EXPECTED.compare(channel, pid, _TURN) is None, identity
