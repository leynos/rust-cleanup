"""Discriminate a bounded synthetic response from independent engine evidence."""

import contextlib
import dataclasses
import hashlib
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

_TURN = b"r" * 16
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
def _delivered(data: bytes, turn: bytes = _TURN) -> cabc.Generator[socket.socket]:
    """Use real local packet boundaries, including EOF without a reply.

    Yields
    ------
    socket.socket
        The receiving endpoint of an isolated same-process transport control.
    """
    reader, writer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with reader, writer:
        if data:
            writer.sendall(data + turn)
        writer.shutdown(socket.SHUT_WR)
        yield reader


def _reject(packet: bytes, expected: inspection.Query) -> None:
    """Require packet refusal, for example after replacing the original ID."""
    with (
        _delivered(packet) as channel,
        pytest.raises(ValueError, match="wrong pilot packet"),
    ):
        expected.compare(channel, os.getpid(), _TURN)


def test_complete_reply() -> None:
    """A known synthetic absence permits comparison, without a journal write."""
    with _delivered(_response()) as channel:
        assert _EXPECTED.compare(channel, os.getpid(), _TURN) is None, (
            "granted authority"
        )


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
    ids=["lost", "short", "suffix", "long-suffix", "duplicate"],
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


_INPUTS = inspection.Inputs(
    executable="4" * 64,
    configuration="5" * 64,
    store="1" * 64,
    uid=1001,
    base="6" * 64,
    recipe="7" * 64,
    context="8" * 64,
)


_OUTPUTS = inspection.Outputs(
    base_image="9" * 64,
    image="2" * 64,
    configuration="a" * 64,
    packages="b" * 64,
    repositories="c" * 64,
    container="3" * 64,
)


_CONTAINER = {
    "name": "rc-pilot-" + "b" * 32,
    "attempt": "b" * 32,
    "image": "2" * 64,
    "container": "3" * 64,
    "network": "none",
    "namespaces": ["cgroup", "ipc", "network", "pid", "user", "uts"],
    "privileged": False,
    "added_capabilities": [],
    "mounts": [],
}
_REPORTS = {
    "inputs": {
        "rootless": True,
        "uid": 1001,
        "configuration": "5" * 64,
        "store": "1" * 64,
        "executable": "4" * 64,
        "version": "5.8.9",
        "runtime": "crun",
        "driver": "overlay",
        "local": True,
        "cgroup": "cgroupfs",
    },
    "base": {
        "base": "6" * 64,
        "base_image": "9" * 64,
        "platform": "linux/amd64",
    },
    "derived": {
        "base_image": "9" * 64,
        "recipe": "7" * 64,
        "context": "8" * 64,
        "image": "2" * 64,
        "packages": "b" * 64,
        "configuration": "a" * 64,
        "repositories": "c" * 64,
        "volumes": [],
    },
    "created": _CONTAINER,
    "lifecycle": _CONTAINER | {"pid1": "systemd", "exit": 0},
}


@pytest.mark.parametrize(
    ("phase", "key", "replacement"),
    [
        ("inputs", "rootless", 1),
        ("inputs", "local", False),
        ("inputs", "uid", True),
        ("inputs", "store", "9" * 64),
        ("inputs", "configuration", "a" * 64),
        ("inputs", "runtime", "other"),
        ("base", "platform", "linux/arm64"),
        ("base", "base", "b" * 64),
        ("derived", "recipe", "0" * 64),
        ("derived", "context", "0" * 64),
        ("derived", "packages", "0" * 64),
        ("derived", "repositories", "0" * 64),
        ("derived", "volumes", ["unknown"]),
        ("created", "image", "9" * 64),
        ("created", "container", "3" * 12),
        ("created", "network", "host"),
        ("created", "mounts", ["host"]),
        ("created", "privileged", True),
        ("created", "namespaces", ["pid"]),
        ("created", "attempt", "4" * 32),
        ("lifecycle", "pid1", "unknown"),
        ("lifecycle", "image", "4" * 64),
        ("lifecycle", "exit", True),
    ],
)
def test_phase_facts(phase: str, key: str, replacement: object) -> None:
    """Each normalized fact must be present, correctly typed and unchanged."""
    expected = _INPUTS.facts(phase, _TICKET.attempt, _OUTPUTS)
    assert json.dumps(expected[key]) != json.dumps(replacement), (phase, key)
    ticket = dataclasses.replace(_TICKET, phase=phase)
    check = inspection.Phase(ticket, "e" * 64)
    binding = json.loads(ticket.message("facts", os.getpid()))
    report = _REPORTS[phase]
    for facts in [report, report | {key: replacement}]:
        data = json.dumps(
            [binding, "e" * 64, facts], sort_keys=True, separators=(",", ":")
        ).encode()
        with _delivered(data) as channel:
            if facts is report:
                check.compare(channel, os.getpid(), expected, _TURN)
            else:
                with pytest.raises(ValueError, match="wrong pilot packet"):
                    check.compare(channel, os.getpid(), expected, _TURN)


@pytest.mark.parametrize("uid", [0, -1, True, 1.0, 2**32 - 1])
def test_unknown_engine_owner(uid: object) -> None:
    """Root and ambiguous engine owners cannot be made valid by repetition."""
    with pytest.raises(ValueError, match="invalid engine owner"):
        dataclasses.replace(_INPUTS, uid=typ.cast("int", uid))


@pytest.mark.parametrize("empty_first", [False, True])
def test_conflicting_second_reply(*, empty_first: bool) -> None:
    """A second reply cannot hide behind an apparently valid first one."""
    reader, writer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with reader, writer:
        writer.sendall(_response() + _TURN)
        if empty_first:
            writer.send(b"")
        writer.sendall(_response(exit=0) + _TURN)
        writer.shutdown(socket.SHUT_WR)
        with pytest.raises(ValueError, match="trailing pilot reply"):
            _EXPECTED.compare(reader, os.getpid(), _TURN)


def test_inspection_requires_current_release() -> None:
    """Even an otherwise matching absence report must echo this release."""
    with (
        _delivered(_response()) as channel,
        pytest.raises(ValueError, match="wrong pilot packet"),
    ):
        _EXPECTED.compare(channel, os.getpid(), b"x" * 16)


@pytest.mark.parametrize("changed", ["valid", "previous", "release", *range(7)])
def test_independent_creation_binding(changed: str | int) -> None:
    """A shared serializer error must not make a foreign creation acceptable."""
    pid = os.getpid()
    binding: list[object] = [
        "facts",
        pid,
        "a" * 40,
        "b" * 32,
        "c" * 64,
        "created",
        "d" * 32,
    ]
    if isinstance(changed, int):
        binding[changed] = pid + 1 if changed == 1 else "9" * len(str(binding[changed]))
    previous = ("f" if changed == "previous" else "e") * 64
    data = json.dumps(
        [binding, previous, _REPORTS["created"]], sort_keys=True, separators=(",", ":")
    ).encode()
    ticket = dataclasses.replace(_TICKET, phase="created")
    check = inspection.Phase(ticket, "e" * 64)
    facts = _INPUTS.facts("created", _TICKET.attempt, _OUTPUTS)
    turn = b"x" * 16 if changed == "release" else _TURN
    if changed != "valid":
        with (
            _delivered(data) as channel,
            pytest.raises(ValueError, match="wrong pilot packet"),
        ):
            check.compare(channel, pid, facts, turn)
        return
    digests = []
    for release in (_TURN, b"x" * 16):
        with _delivered(data, release) as channel:
            digest = check.compare(channel, pid, facts, release)
        assert digest == hashlib.sha256(data + release).hexdigest(), release
        digests.append(digest)
    assert digests[0] != digests[1], "release missing from digest"


@pytest.mark.parametrize(
    "field", ["source", "attempt", "intent", "invocation", "phase"]
)
def test_matching_incomplete_ticket_is_refused(field: str) -> None:
    """Agreement alone cannot make an incomplete expectation valid."""
    ticket = dataclasses.replace(_TICKET, phase="created")
    ticket = dataclasses.replace(
        ticket, **{field: "inspection" if field == "phase" else ""}
    )
    pid = os.getpid()
    facts = _REPORTS["created"]
    binding = json.loads(ticket.message("facts", pid))
    data = json.dumps(
        [binding, "e" * 64, facts], sort_keys=True, separators=(",", ":")
    ).encode()
    with (
        _delivered(data) as channel,
        pytest.raises(ValueError, match=r"incomplete inspection|wrong pilot phase"),
    ):
        inspection.Phase(ticket, "e" * 64).compare(channel, pid, facts, _TURN)


_IDENTITIES = ("source", "attempt", "invocation", "intent")


@pytest.mark.parametrize(
    "field",
    [*_IDENTITIES, "previous", "engine", "store", "image", "container"],
)
@given(offset=st.integers(0, 63), invalid=st.sampled_from(("G", "A", "-", "\n")))
def test_query_identity(field: str, offset: int, invalid: str) -> None:
    """A short, long or malformed identity cannot enter a query."""
    ticket = field in _IDENTITIES
    original = getattr(_TICKET if ticket else _EXPECTED, field)
    index = offset % len(original)
    malformed = original[:index] + invalid + original[index + 1 :]
    label = {"invocation": "worker", "source": "source", "attempt": "attempt"}
    message = "incomplete inspection " + label.get(field, "pin")
    for value in (original[:index], original + original[: index + 1], malformed):
        if ticket:
            changed = dataclasses.replace(_TICKET, **{field: value})
            with pytest.raises(ValueError, match=message):
                dataclasses.replace(_EXPECTED, ticket=changed)
        else:
            with pytest.raises(ValueError, match=message):
                dataclasses.replace(_EXPECTED, **{field: value})


def test_query_rejects_creation() -> None:
    """An otherwise valid creation ticket belongs to another phase."""
    with pytest.raises(ValueError, match="wrong inspection phase"):
        dataclasses.replace(
            _EXPECTED, ticket=dataclasses.replace(_TICKET, phase="created")
        )
