"""Verify custody precedence at inspection, leftover and launcher boundaries.

These tests follow a custody link through lock inspection and leftover
receipts. They also isolate low descriptor allocation from the test runner
when checking whether the launcher can offer a control channel.
"""

import dataclasses as dc
import multiprocessing
import os
import typing as typ
from unittest import mock

import pytest
from removal_support import leftover_request, make_target, stop_after_two_moves
from test_lease_workflow_support import BARRIER_TIMEOUT

from rust_cleanup.custody_policy import OfferKind
from rust_cleanup.custody_process import CustodyProcess
from rust_cleanup.custody_protocol import offer_kind
from rust_cleanup.lease_custody import start_custodian
from rust_cleanup.lease_inspection import inspect_lock
from rust_cleanup.lease_preflight import PreflightFailure, inspect_preflight
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.leftovers import finish_leftovers
from rust_cleanup.receipts import ReceiptPort
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("dry_run", [True, False])
def test_fenced_leftover_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, dry_run: bool
) -> None:
    """A surviving custody link protects stopped removals even without a holder."""
    target = make_target(tmp_path)
    holding = stop_after_two_moves(target, monkeypatch)
    registry = LeaseRegistry(tmp_path / "registry")
    _, lease = registry.acquire_shared(target)
    assert lease is not None, "the target needs a registered lease"
    lease.release()
    (lock,) = registry.directory.glob("*.lock")
    lock.with_suffix(".pending").hardlink_to(lock)
    receipts = mock.create_autospec(ReceiptPort, instance=True)
    request = dc.replace(
        leftover_request(tmp_path, holding),
        dry_run=dry_run,
        lease_guard=registry,
        receipts=receipts,
    )

    outcome = finish_leftovers(request)
    assert holding.is_dir(), "the fence protects the holding directory"
    assert not outcome.removed, "the receipt cannot claim a removal"
    receipts.record.assert_called_once_with(
        sweep_id=request.sweep_id,
        mode=mock.ANY,
        decision="lease-custody-pending",
        path=holding,
    )


def test_fence_takes_precedence_over_a_known_holder(tmp_path: Path) -> None:
    """The same listed inode changes classification when custody is armed."""
    lock = tmp_path / "unit.lock"
    lock.touch()
    holders = frozenset({str(lock.stat().st_ino)})
    assert inspect_lock(lock, holders) is LeaseStatus.BUSY, "the holder is visible"
    lock.with_suffix(".pending").hardlink_to(lock)
    assert inspect_lock(lock, holders) is LeaseStatus.FENCED, "custody takes priority"


@pytest.mark.parametrize(
    ("fallback", "expected"), [(True, PreflightFailure.INCOMPATIBLE), (False, None)]
)
def test_strict_preflight_without_inherited_offers(
    *, fallback: bool, expected: PreflightFailure | None
) -> None:
    """Strict preparation may proceed only without unleased fallback."""
    result = inspect_preflight(
        offer_kind({}), marker_collision=False, strict=True, fallback=fallback
    )
    assert result is expected, "fallback alone decides the clean launch"


def _start_without_stdin(directory: Path) -> None:
    """Free descriptor zero in a dedicated child before opening the channel."""
    fork = mock.Mock(side_effect=AssertionError("unexpected fork"))
    process = CustodyProcess(fork=fork)
    os.close(0)
    result = start_custodian(OfferKind.ABSENT, directory, (5,), process=process)
    assert result == (None, "descriptor-collision"), "refuse the stdin alias"
    fork.assert_not_called()


def test_real_socket_cannot_replace_stdin(tmp_path: Path) -> None:
    """Keep the test runner's descriptors intact during low-fd allocation."""
    child = multiprocessing.get_context("spawn").Process(
        target=_start_without_stdin, args=(tmp_path,)
    )
    child.start()
    try:
        child.join(timeout=BARRIER_TIMEOUT)
        assert child.exitcode == 0, "the isolated refusal must complete cleanly"
    finally:
        if child.is_alive():
            child.kill()
            child.join()
