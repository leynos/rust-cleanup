"""Behaviour of the opt-in producer and its durable deletion interlock."""

import os
import socket
import typing as typ

import pytest
from hypothesis import given
from hypothesis import strategies as st
from test_lease_workflow_support import wait_for

from rust_cleanup import lease_custody
from rust_cleanup.lease_launcher import EXIT_REFUSED, main
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("offer", ["v1:3", "v1:1", "v1:03", "v1:9,9", "v2:7", ""])
def test_nested_offers_refused(monkeypatch: pytest.MonkeyPatch, offer: str) -> None:
    """Even plausible numbers cannot establish custody for a nested launch."""
    monkeypatch.setenv("BUILD_RESOURCE_LEASE_FDS", offer)
    assert main(["--", "/usr/bin/false"]) == EXIT_REFUSED, "nested launch"


@given(st.text())
def test_legacy_is_never_translated(raw: str) -> None:
    """No number list alone establishes the v1 custody agreement."""
    environment = {"RUST_CLEANUP_LEASE_FDS": raw}
    assert lease_custody.incompatible(environment, strict=True), "mixed protocol"
    assert not lease_custody.incompatible(environment, strict=False), "legacy"


def test_armed_until_scope_empties(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Transfer an events handle and lose the client before completion."""
    registry = LeaseRegistry(tmp_path / "registry")
    tree = tmp_path / "target"
    _, held = registry.acquire_shared(tree)
    assert held is not None, "producer needs a lease"
    events = tmp_path / "cgroup.events"
    events.write_bytes(b"populated 1\n")
    monkeypatch.setattr(
        lease_custody,
        "_scope",
        lambda fd: os.path.samestat(os.fstat(fd), events.stat()),
    )
    peer = lease_custody.offer({}, registry.directory, held.descriptors)
    assert peer is not None, "control socket required"
    try:
        with peer, events.open("rb") as stream:
            peer.settimeout(10)
            socket.send_fds(peer, [b"arm"], [stream.fileno()])
            assert peer.recv(10) == b"armed", "the interlock must precede launch"
        held.release()
        assert registry.try_exclusive(tree)[1] is None, "client loss cannot release"
    finally:
        events.write_bytes(b"populated 0\n")
    wait_for(
        lambda: registry.inspect(tree) is LeaseStatus.ACQUIRED,
        "the empty scope retained its lease",
    )
    _, released = registry.try_exclusive(tree)
    assert released is not None, "completion restores exclusive access"
    released.release()
