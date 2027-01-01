"""End-to-end contracts for builds and cleanup sharing tree leases.

The incident fixture seeds two equally old workspaces, starts a managed build
that is held at a barrier without writing, and runs a sweep while it waits.
The leased tree must survive while the unleased control is reclaimed, the
build must then finish against its own artefacts, and the released tree must
become reclaimable once it is eligible again.
"""

import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - it reaps the test-owned launcher.
import time
import typing as typ
from pathlib import Path

import pytest
from test_lease_workflow_support import (
    BARRIER_TIMEOUT,
    OLD_SECONDS,
    ChildBarrier,
    SweepOptions,
    age_tree,
    receipts,
    run_blocked_child,
    run_sweep,
    start_barrier_build,
    terminate_launcher,
    wait_for,
    workspace,
)

from rust_cleanup.diagnostics import PROTECT_LEASE_HELD
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus


class _WorkflowFixture(typ.NamedTuple):
    """Two equally old workspaces and the lease registry they share.

    Attributes
    ----------
    leased : pathlib.Path
        Workspace whose target the managed build leases.
    control : pathlib.Path
        Equally old workspace with no managed build.
    registry : LeaseRegistry
        Registry the launcher and sweep share.
    state_path : pathlib.Path
        State document anchoring receipts and persisted modes.
    """

    leased: Path
    control: Path
    registry: LeaseRegistry
    state_path: Path


def _decisions(state_path: Path) -> set[tuple[object, object]]:
    """Return the receipted ``(path, decision)`` pairs for one sweep.

    Returns
    -------
    set[tuple[object, object]]
        The path and decision of every receipt line.
    """
    return {(record["path"], record["decision"]) for record in receipts(state_path)}


def _assert_lease_held_receipted(state_path: Path, leased: Path) -> None:
    """Assert the leased tree's decision was receipted as ``lease-held``."""
    decisions = _decisions(state_path)
    assert (str(leased / "target"), PROTECT_LEASE_HELD) in decisions, (
        "the lease-held decision was not receipted"
    )


def _workflow_fixture(tmp_path: Path) -> _WorkflowFixture:
    """Create the two-tree fixture used by the workflow contracts.

    Returns
    -------
    _WorkflowFixture
        The workspaces, registry, and state document.
    """
    leased = workspace(tmp_path / "fixture", "leased", time.time() - OLD_SECONDS)
    control = workspace(leased.parent, "control", time.time() - OLD_SECONDS)
    registry = LeaseRegistry(tmp_path / "state" / "rust-cleanup" / "leases")
    return _WorkflowFixture(
        leased, control, registry, tmp_path / "state" / "state.json"
    )


def test_a_queued_managed_build_keeps_its_tree_while_an_equal_control_is_reclaimed(
    tmp_path: Path,
) -> None:
    """The incident fixture: a waiting build's tree survives a sweep.

    Raises
    ------
    subprocess.TimeoutExpired
        If the launcher does not exit after the release.
    """
    fixture = _workflow_fixture(tmp_path)
    build = start_barrier_build(tmp_path, fixture.leased)
    try:
        wait_for(build.ready.exists, "the managed build never reached the barrier")
        outcome = run_sweep(
            fixture.leased.parent,
            SweepOptions(fixture.registry.directory, fixture.state_path),
        )
        assert outcome.protection_reasons[PROTECT_LEASE_HELD] == 1, (
            "the waiting build's tree was not protected by its lease"
        )
        assert (fixture.leased / "target").exists(), "the leased tree was reclaimed"
        assert not (fixture.control / "target").exists(), (
            "the equally old unleased control survived"
        )
        _assert_lease_held_receipted(fixture.state_path, fixture.leased)
        decisions = _decisions(fixture.state_path)
        assert (str(fixture.control / "target"), "deleted") in decisions, (
            "the control deletion was not receipted"
        )
    finally:
        try:
            build.release.write_text("release", encoding="utf-8")
        except BaseException:
            terminate_launcher(build.launcher)
            raise
        try:
            _out, error = build.launcher.communicate(timeout=BARRIER_TIMEOUT)
        except subprocess.TimeoutExpired:
            terminate_launcher(build.launcher)
            raise
    assert build.launcher.returncode == 0, error.decode()
    assert build.sentinel.exists(), (
        "the build did not complete against its own artefacts"
    )
    assert (fixture.leased / "target" / "CACHEDIR.TAG").exists(), (
        "the build reconstructed a deleted tree instead of reusing it"
    )
    age_tree(fixture.leased / "target")
    second = run_sweep(
        fixture.leased.parent,
        SweepOptions(fixture.registry.directory, fixture.state_path),
    )
    assert second.deleted == 1, "the released tree was not reclaimable"
    assert not (fixture.leased / "target").exists(), (
        "the tree survived after its lease ended and it aged past the cutoff"
    )


def test_a_dry_run_never_deletes_and_receipts_each_decision(
    tmp_path: Path,
) -> None:
    """A preview keeps both trees and records planned and protected decisions."""
    fixture = _workflow_fixture(tmp_path)
    status, lease = fixture.registry.acquire_shared(fixture.leased / "target")
    assert status is LeaseStatus.ACQUIRED, "the fixture could not lease the tree"
    assert lease is not None, "an acquired lease returned no holder"
    options = SweepOptions(fixture.registry.directory, fixture.state_path, dry_run=True)
    try:
        outcome = run_sweep(fixture.leased.parent, options)
    finally:
        lease.release()

    assert outcome.deleted == 1, "the dry run did not record its planned deletion"
    assert (fixture.leased / "target").exists(), "the dry run deleted a leased tree"
    assert (fixture.control / "target").exists(), "the dry run deleted the control"
    _assert_lease_held_receipted(fixture.state_path, fixture.leased)
    decisions = _decisions(fixture.state_path)
    assert (str(fixture.control / "target"), "would-delete") in decisions, (
        "the planned deletion was not receipted"
    )


def test_a_child_start_failure_releases_the_exclusive_lease(
    tmp_path: Path,
) -> None:
    """A workload that cannot start cannot leave the tree leased."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = tmp_path / "target"
    unit.mkdir()
    status, lease = registry.try_exclusive(unit)
    assert status is LeaseStatus.ACQUIRED, "the fixture could not lease the tree"
    assert lease is not None, "an acquired lease returned no holder"

    with pytest.raises(FileNotFoundError):
        run_blocked_child(
            [str(tmp_path / "missing")],
            ChildBarrier(tmp_path / "marker", tmp_path / "started"),
            lease,
        )

    assert registry.inspect(unit) is LeaseStatus.ACQUIRED, (
        "a failed child start left the tree leased"
    )


def test_sweep_after_custodian_loss(tmp_path: Path) -> None:
    """A pending hard link protects only the affected tree after final close."""
    fixture = _workflow_fixture(tmp_path)
    tree = fixture.leased / "target"
    registry = fixture.registry
    _, lease = registry.acquire_shared(tree)
    assert lease is not None, "the producer needs a shared lock"
    marker = registry.directory / "lost.pending"
    os.link(Path(f"/proc/self/fd/{lease.descriptor}").readlink(), marker)
    lease.release()
    assert registry.try_exclusive(tree)[1] is None, "the cleaner must refuse"
    options = SweepOptions(registry.directory, fixture.state_path)
    run_sweep(fixture.leased.parent, options)
    assert (str(tree), "lease-custody-pending") in _decisions(fixture.state_path), (
        "a stranded fence has its own receipt reason"
    )
    assert tree.is_dir(), "the pending tree was deleted"
    assert not (fixture.control / "target").exists(), "control was retained"
    marker.unlink()
    run_sweep(fixture.leased.parent, options)
    assert not tree.exists(), "verified completion permits ordinary reclamation"
