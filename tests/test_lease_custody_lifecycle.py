"""Exercise custody fences through complete real owner lifecycles.

Drive overlapping owners through normal exit and custodian loss to check
when an exclusive cleaner may reclaim the shared tree.
"""

import contextlib
import dataclasses as dc
import os
import typing as typ
from pathlib import Path

import hypothesis as hyp
import pytest
from custody_support import track_custody_process
from hypothesis import strategies as st
from test_lease_custody import _arm, _assert_released, _fixture_scope, _offer_peer

from rust_cleanup.custody_process import PROCESS, CustodyProcess
from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    import socket


@dc.dataclass(slots=True)
class _LifecycleOwner:
    """Resources and receipts for one real custody owner."""

    events: Path
    loses_custodian: bool
    peer: socket.socket | None = None
    child_pids: list[int] = dc.field(default_factory=list)
    links: list[Path] = dc.field(default_factory=list)
    is_reaped: bool = False


def _lifecycle_process(
    events: Path, *, loses_custodian: bool
) -> tuple[CustodyProcess, list[int]]:
    """Create an injected fork receipt for one real custodian.

    Returns
    -------
    tuple[CustodyProcess, list[int]]
        Process port and the child PID recorded by the parent side of the fork.
    """
    kernel = _fixture_scope(events)
    if loses_custodian:
        kernel = dc.replace(kernel, sleep=lambda _delay: os._exit(1))
    return track_custody_process(dc.replace(PROCESS, kernel=kernel))


def _arm_and_record_fence(
    registry: LeaseRegistry,
    peer: socket.socket,
    events: Path,
    known_links: list[Path],
) -> None:
    """Arm a real custodian and record its newly created fence path."""
    before = set(registry.directory.glob("*.pending"))
    try:
        _arm(peer, events)
    finally:
        added = set(registry.directory.glob("*.pending")) - before
        known_links.extend(sorted(added))
    assert len(added) == 1, "one owner creates one pending fence"


def _await_owner_exit(owner: _LifecycleOwner, expected_exit: int) -> None:
    """Consume custodian EOF and reap only its recorded child PID."""
    assert owner.peer is not None, "owner has an adapter endpoint"
    assert len(owner.child_pids) == 1, "owner forked one custodian child"
    assert owner.peer.recv(10) == b"", "custodian closes after its lifecycle ends"
    child_pid = owner.child_pids[0]
    waited, status = os.waitpid(child_pid, 0)
    owner.is_reaped = True
    assert waited == child_pid, "wait for this owner's child only"
    assert os.WIFEXITED(status), "custodian exits without a signal"
    assert os.waitstatus_to_exitcode(status) == expected_exit, (
        "custodian exit status matches normal completion or deliberate loss"
    )


def _start_owners(
    target: tuple[LeaseRegistry, Path],
    losses: list[bool],
    stack: contextlib.ExitStack,
    owners: list[_LifecycleOwner],
) -> None:
    """Start, arm and retain each generated owner through the real adapter."""
    for index, loses_custodian in enumerate(losses):
        event_file = target[1].parent / f"owner-{index}" / "cgroup.events"
        event_file.parent.mkdir()
        event_file.write_bytes(b"populated 1\n")
        owner = _LifecycleOwner(event_file, loses_custodian)
        owners.append(owner)
        process, owner.child_pids = _lifecycle_process(
            event_file, loses_custodian=loses_custodian
        )
        owner.peer = stack.enter_context(_offer_peer(target[0], target[1], process))
        _arm_and_record_fence(target[0], owner.peer, event_file, owner.links)
        if loses_custodian:
            _await_owner_exit(owner, 1)


def _reap_owner(owner: _LifecycleOwner) -> None:
    """Close and reap one unfinished child using its recorded PID."""
    if owner.is_reaped:
        return
    if owner.peer is not None:
        owner.peer.close()
    for child_pid in owner.child_pids:
        waited, status = os.waitpid(child_pid, 0)
        assert waited == child_pid, "cleanup reaps only an owned child"
        assert os.WIFEXITED(status), "cleanup child exits normally"
    owner.is_reaped = True


def _recover_lost_owner(owner: _LifecycleOwner) -> None:
    """Remove captured lost-owner links only after reading an empty scope."""
    if not owner.loses_custodian:
        return
    assert owner.events.read_bytes() == b"populated 0\n", (
        "recovery requires a verified empty writer scope"
    )
    for link in owner.links:
        if link.exists():
            link.unlink()


def _complete_owner_lifecycles(owners: list[_LifecycleOwner]) -> None:
    """Empty scopes, reap children and recover only proved lost-owner links."""
    for owner in owners:
        owner.events.write_bytes(b"populated 0\n")
    for owner in owners:
        _reap_owner(owner)
    for owner in owners:
        _recover_lost_owner(owner)


def _check_fence_access(registry: LeaseRegistry, tree: Path, pending: set[int]) -> None:
    """Check the real cleaner while generated owner links remain."""
    (lock,) = registry.directory.glob("*.lock")
    assert lock.stat().st_nlink == len(pending) + 1, (
        "each surviving owner adds one link to the registry entry"
    )
    if pending:
        assert registry.try_exclusive(tree)[1] is None, "another fence survives"
    else:
        _assert_released(registry, tree)


@pytest.mark.parametrize("release_order", [(0, 1), (1, 0)])
def test_overlapping_fences(
    custody_target: tuple[LeaseRegistry, Path], release_order: tuple[int, int]
) -> None:
    """Each real custodian releases only its fence after scope completion."""
    registry, tree = custody_target
    owners: list[_LifecycleOwner] = []
    pending = set(release_order)
    try:
        with contextlib.ExitStack() as owner_stack:
            _start_owners(custody_target, [False, False], owner_stack, owners)
            for position, index in enumerate(release_order):
                owner = owners[index]
                owner.events.write_bytes(b"populated 0\n")
                _await_owner_exit(owner, 0)
                assert len(owner.links) == 1, "owner records its one pending link"
                assert not owner.links[0].exists(), "completed owner removes its fence"
                pending = set(release_order[position + 1 :])
                if pending:
                    assert any(
                        owners[owner_index].links[0].exists() for owner_index in pending
                    ), "the other owner remains protected"
                _check_fence_access(registry, tree, pending)
            _assert_released(registry, tree)
    finally:
        _complete_owner_lifecycles(owners)


@hyp.given(losses=st.lists(st.booleans(), min_size=2, max_size=6), data=st.data())
@hyp.settings(max_examples=40)
def test_generated_fence_history(losses: list[bool], data: st.DataObject) -> None:
    """Cleaner access follows real owner lifecycles and proved loss recovery."""
    import tempfile

    with (
        tempfile.TemporaryDirectory() as temporary,
        contextlib.ExitStack() as owner_stack,
    ):
        target = (
            LeaseRegistry(Path(temporary) / "registry"),
            Path(temporary) / "target",
        )
        owners: list[_LifecycleOwner] = []
        pending = set(range(len(losses)))
        try:
            _start_owners(target, losses, owner_stack, owners)
            _check_fence_access(*target, pending)
            for index in data.draw(st.permutations(range(len(losses)))):
                owner = owners[index]
                owner.events.write_bytes(b"populated 0\n")
                assert owner.events.read_bytes() == b"populated 0\n", (
                    "writer completion is explicit before cleanup"
                )
                if not owner.loses_custodian:
                    _await_owner_exit(owner, 0)
                    assert not owner.links[0].exists(), (
                        "completed custodian removed its link"
                    )
                    pending.remove(index)
                _check_fence_access(target[0], target[1], pending)

            for index in data.draw(st.permutations(sorted(pending))):
                owner = owners[index]
                assert owner.events.read_bytes() == b"populated 0\n", (
                    "lost-owner recovery follows a verified empty scope"
                )
                assert owner.is_reaped, "lost custodian exited before recovery"
                assert len(owner.links) == 1, "recovery names one captured owner link"
                owner.links[0].unlink()
                pending.remove(index)
                _check_fence_access(target[0], target[1], pending)
        finally:
            _complete_owner_lifecycles(owners)
