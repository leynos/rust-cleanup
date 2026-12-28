"""Behaviour of the opt-in producer and its durable deletion interlock.

Real sockets and registry locks cover offer refusal, inheritance, arm ordering,
client loss and persistent fences. Lifecycle scenarios inject cgroup reads
through CustodyEnvironment because this suite must also run without cgroup
delegation. Separate rejection cases exercise the real scope validator.
"""

import dataclasses as dc
import os
import socket
from pathlib import Path

import hypothesis as hyp
import pytest
from cargo_resolution_support import make_workspace
from hypothesis import strategies as st
from test_lease_workflow_support import launcher_environment, wait_for

from rust_cleanup import custody_protocol, lease_custody, lease_refusal
from rust_cleanup.custody_environment import KERNEL, CustodyEnvironment
from rust_cleanup.custody_process import PROCESS, CustodyProcess
from rust_cleanup.lease_launcher import EXIT_REFUSED, main
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus


@pytest.mark.parametrize("offer", ["v1:3", "v1:1", "v1:03", "v1:9,9", "v2:7", ""])
def test_nested_offers_refused(offer: str) -> None:
    """Even plausible numbers cannot establish custody for a nested launch."""
    assert (
        main(["--", "/usr/bin/false"], environment={custody_protocol.OFFER: offer})
        == EXIT_REFUSED
    ), "nested launch"


@hyp.given(st.text())
def test_legacy_is_never_translated(raw: str) -> None:
    """No number list alone establishes the v1 custody agreement."""
    environment = {"RUST_CLEANUP_LEASE_FDS": raw}
    assert custody_protocol.incompatible(environment, strict=True), "mixed protocol"
    assert not custody_protocol.incompatible(environment, strict=False), "legacy"


def _offer_peer(
    registry: LeaseRegistry, tree: Path, process: CustodyProcess = PROCESS
) -> socket.socket:
    """Pass the lease to the custodian and drop the producer's copy.

    Returns
    -------
    socket.socket
        The adapter endpoint awaiting an arm packet.
    """
    _, held = registry.acquire_shared(tree)
    assert held is not None, "producer needs a lease"
    with held:
        peer = lease_custody.start_custodian(
            {}, registry.directory, held.descriptors, process=process
        ).channel
        assert peer is not None, "control socket required"
        peer.settimeout(10)
        return peer


def _arm(peer: socket.socket, events: Path) -> None:
    """Pass the events handle and require durable custody before launch."""
    with events.open("rb") as stream:
        socket.send_fds(peer, [b"arm"], [stream.fileno()])
    assert peer.recv(10) == b"armed", "the interlock must precede launch"


def test_armed_until_scope_empties(custody_target: tuple[LeaseRegistry, Path]) -> None:
    """Transfer an events handle and lose the client before completion."""
    registry, tree = custody_target
    tmp_path = tree.parent
    events = tmp_path / "cgroup.events"
    events.write_bytes(b"populated 1\n")
    kernel = _fixture_scope(events)
    process = dc.replace(PROCESS, kernel=kernel)
    try:
        with _offer_peer(registry, tree, process) as peer:
            _arm(peer, events)
        assert registry.try_exclusive(tree)[1] is None, "client loss cannot release"
    finally:
        events.write_bytes(b"populated 0\n")
    wait_for(
        lambda: registry.inspect(tree) is LeaseStatus.ACQUIRED,
        "the empty scope retained its lease",
    )
    _assert_released(registry, tree)


def _assert_released(registry: LeaseRegistry, tree: Path) -> None:
    """Prove that a cleaner can take exclusive ownership after the last fence."""
    _, released = registry.try_exclusive(tree)
    assert released is not None, "completion restores exclusive access"
    released.release()


@pytest.mark.parametrize(
    "variable",
    ["RUST_CLEANUP_LEASE_FDS", custody_protocol.OFFER, custody_protocol.CONTROL],
)
@pytest.mark.parametrize("collision", [False, True])
def test_preflight_marker(tmp_path: Path, variable: str, *, collision: bool) -> None:
    """An incompatible handoff reports refusal only on an independent marker."""
    marker = tmp_path / "marker"
    with marker.open("wb") as stream, marker.open("ab") as alias:
        token = str(alias.fileno()) if collision else ""
        prefix = "" if variable == "RUST_CLEANUP_LEASE_FDS" else "v1:"
        status = main(
            [
                "--lease-handoff",
                "v1",
                "--refusal-fd",
                str(stream.fileno()),
                "--",
                "cargo",
                "build",
            ],
            environment={variable: prefix + token},
        )
    assert status == EXIT_REFUSED, "a mixed or nested offer must be refused"
    expected = b"" if collision else b"refusal=descriptor-handoff\n"
    assert marker.read_bytes() == expected, "respect the independent marker"


def test_nested_output_offer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Root and exact-path locks reach the strict adapter once per inode."""
    workspace = make_workspace(tmp_path / "ws")
    env = launcher_environment(tmp_path, workspace)
    env["CARGO_TARGET_DIR"] = str(workspace / "target" / "nested")
    monkeypatch.chdir(workspace)
    registry = LeaseRegistry(tmp_path / "registry")

    def inspect(_command: object, child: dict[str, str]) -> int:
        """Check the inheritance set at the exec boundary.

        Returns
        -------
        int
            A recognizable workload status.
        """
        raw = child[custody_protocol.OFFER].removeprefix("v1:")
        offered = tuple(map(int, raw.split(",")))
        identities = {os.fstat(fd).st_ino for fd in offered}
        locks = {path.stat().st_ino for path in registry.directory.glob("*.lock")}
        assert identities == locks, "cover every registry lock"
        assert len(identities) == len(offered), "only one descriptor per inode"
        inherited = {
            int(entry.name)
            for entry in Path("/proc/self/fd").iterdir()
            if entry.exists()
            and entry.stat().st_ino in locks
            and os.get_inheritable(int(entry.name))
        }
        assert inherited == set(offered), "no unlisted lease may survive exec"
        return 17

    monkeypatch.setattr("rust_cleanup.lease_launcher.start_workload", inspect)
    status = main(
        ["--lease-handoff", "v1", "--", "cargo", "build"],
        lease_registry=registry,
        environment=env,
    )
    assert status == 17, "nested output must reach the adapter"


@pytest.mark.parametrize("packet", [b"arm", b"no", b"arm-extra"])
def test_malformed_arm_has_no_fence(
    custody_target: tuple[LeaseRegistry, Path], packet: bytes
) -> None:
    """An invalid arm packet cannot authorize a workload or strand a fence."""
    registry, tree = custody_target
    with _offer_peer(registry, tree) as peer:
        peer.sendall(packet)
        assert not peer.recv(10), "a missing scope must never be acknowledged"
    assert not list(registry.directory.glob("*.pending")), "unexpected fence"


def test_loss_after_arm_leaves_a_persistent_fence(
    custody_target: tuple[LeaseRegistry, Path],
) -> None:
    """Losing an armed custodian leaves upgraded cleaners blocked."""
    registry, tree = custody_target
    events = tree.parent / "events"
    events.touch()
    events.write_bytes(b"populated 1\n")
    kernel = dc.replace(_fixture_scope(events), sleep=lambda _delay: os._exit(1))
    process = dc.replace(PROCESS, kernel=kernel)
    with _offer_peer(registry, tree, process) as peer:
        _arm(peer, events)
        assert not peer.recv(10), "the custodian exits before checking custody"
    fences = list(registry.directory.glob("*.pending"))
    assert fences, "the pending link must survive loss"
    assert registry.try_exclusive(tree)[1] is None, "an upgraded cleaner must refuse"
    assert registry.inspect(tree) is not LeaseStatus.ACQUIRED, "inspection must agree"


def test_failed_offer_releases_before_reporting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stalled diagnostic must not keep an abandoned workload's tree busy."""
    workspace = make_workspace(tmp_path / "ws")
    monkeypatch.chdir(workspace)
    env = launcher_environment(tmp_path, workspace)
    registry = LeaseRegistry(tmp_path / "registry")
    diagnostics: list[str] = []
    notifications: list[str] = []
    announce = lease_refusal.RefusalChannel.announce

    def before_marker(
        channel: lease_refusal.RefusalChannel, refusal: lease_refusal.RefusalClass
    ) -> bool:
        """Require exclusive access before a caller could block on the marker.

        Returns
        -------
        bool
            Result of the actual notification through the bound descriptor.
        """
        notifications.append("marker")
        _assert_released(registry, workspace / "target")
        return announce(channel, refusal)

    def inspect_during_write(message: str, _stream: object) -> None:
        """Try cleanup while the synchronous diagnostic has yet to return."""
        notifications.append("diagnostic")
        diagnostics.append(message)
        _assert_released(registry, workspace / "target")

    monkeypatch.setattr(lease_refusal.RefusalChannel, "announce", before_marker)
    monkeypatch.setattr(lease_refusal, "write_diagnostic", inspect_during_write)
    marker = tmp_path / "marker"
    with marker.open("xb") as stream:
        status = main(
            [
                "--lease-handoff",
                "v1",
                "--refusal-fd",
                str(stream.fileno()),
                "--",
                "cargo",
                "build",
            ],
            lease_registry=registry,
            environment=env,
            custodian_start=lambda *_: lease_custody.CustodianStart(
                None, "unavailable"
            ),
        )
    assert status == EXIT_REFUSED, "a failed offer cannot start the workload"
    assert notifications == ["marker", "diagnostic"], notifications
    assert marker.read_bytes() == b"refusal=descriptor-handoff\n", "actual refusal"
    assert any("cannot establish lease custody" in line for line in diagnostics), (
        "exercise the custody diagnostic before the launcher's final cleanup"
    )


@pytest.mark.parametrize(
    ("content", "packet"),
    [
        (b"populated 1\n", b"arm"),
        (b"populated 0\n", b"arm"),
        (b"populated 1\n", b"arm-extra"),
    ],
)
def test_untrusted_scope_packet_is_refused(
    custody_target: tuple[LeaseRegistry, Path], content: bytes, packet: bytes
) -> None:
    """Ordinary files and truncated packets cannot authorize custody."""
    registry, tree = custody_target
    events = tree.parent / "cgroup.events"
    events.write_bytes(content)
    with _offer_peer(registry, tree) as peer:
        with events.open("rb") as stream:
            socket.send_fds(peer, [packet], [stream.fileno()])
        assert peer.recv(10) == b"", "untrusted scope must not be acknowledged"
    assert not list(registry.directory.glob("*.pending")), "rejection cannot fence"
    _assert_released(registry, tree)


def _fixture_scope(events: Path) -> CustodyEnvironment:
    """Use a real events file with a simulated cgroup location.

    Returns
    -------
    CustodyEnvironment
        Kernel operations changing only the fixture events path.
    """
    return dc.replace(
        KERNEL,
        readlink=lambda fd: (
            Path("/sys/fs/cgroup/fixture/cgroup.events")
            if os.path.samestat(os.fstat(fd), events.stat())
            else KERNEL.readlink(fd)
        ),
    )
