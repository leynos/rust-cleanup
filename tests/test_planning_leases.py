"""Contracts for the planner's managed-lease protection.

Planning is a query: it inspects the kernel lock table and records a fixed
reason when a managed build holds the tree or the lease cannot be answered.
It creates no registry state. Reclamation acquires the exclusive lease around
the deletion; these cases pin the planning half and its place after the
conservative checks.
"""

import contextlib
import typing as typ

import pytest
from conftest import InactiveBuilds, make_target, synthetic_identity
from lease_support import GrantedLeases, RefusingLeases
from proc_support import UnheldLocks
from test_reclamation_support import ProtectEverything

from rust_cleanup.activity import inventory_getter
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.diagnostics import (
    PROTECT_ACTIVE_BUILD,
    PROTECT_LEASE_HELD,
    PROTECT_LEASE_UNKNOWN,
)
from rust_cleanup.filesystem import ResolvedTarget
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.planning import Planner
from rust_cleanup.reclaim import (
    ActiveBuildDetector,
    LeaseInspector,
    LeaseStatus,
    TargetCandidate,
)
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.plans import FilesystemPlan


def _planner(
    tmp_path: Path,
    leases: LeaseInspector,
    detector: ActiveBuildDetector | None = None,
) -> Planner:
    """Build the standard planner over the supplied lease port.

    Returns
    -------
    Planner
        A planner with deterministic test ports.
    """
    return Planner(
        config=DEFAULT_CONFIG,
        store=StateStore(tmp_path / "state.json"),
        usage_getter=lambda _path: 50.0,
        inventory_getter=inventory_getter(lambda _path: 100.0),
        detector=InactiveBuilds() if detector is None else detector,
        lock_probe=UnheldLocks(),
        lease_probe=leases,
        now=10000.0,
        warn=lambda _message: None,
    )


def _plan(
    tmp_path: Path, leases: LeaseInspector
) -> tuple[list[TargetCandidate], FilesystemPlan]:
    """Plan one stale candidate with the supplied lease port.

    Returns
    -------
    tuple[list[TargetCandidate], FilesystemPlan]
        The eligible candidates and the completed filesystem plan.
    """
    target = make_target(tmp_path, "stale", 1)
    identity = synthetic_identity(tmp_path)
    planner = _planner(tmp_path, leases)
    snapshot = planner.snapshot([ResolvedTarget(target, identity)])
    plan = planner.plan(identity, snapshot.grouped[identity])
    return list(plan.candidates), plan


def test_a_free_lease_leaves_a_stale_candidate_eligible(tmp_path: Path) -> None:
    """An unleased stale tree is still planned for deletion."""
    candidates, plan = _plan(tmp_path, GrantedLeases())

    assert len(candidates) == 1, "an unleased stale candidate was not planned"
    assert not plan.diagnostics.protection_reasons, (
        "an eligible candidate recorded a protection reason"
    )


def test_the_planner_accepts_a_read_only_inspector(tmp_path: Path) -> None:
    """Planning needs inspection only, not exclusive acquisition."""

    class ReadOnly:
        """A lease probe with no command-side capability."""

        def inspect(self, path: Path) -> LeaseStatus:
            """Report the unit as free.

            Returns
            -------
            LeaseStatus
                Always ``ACQUIRED``.
            """
            del path
            return LeaseStatus.ACQUIRED

        @contextlib.contextmanager
        def inspection_pass(self) -> cabc.Generator[None]:
            """Scope a pass with no cached state.

            Yields
            ------
            None
                While the pass is active.
            """
            yield

    target = make_target(tmp_path, "stale", 1)
    identity = synthetic_identity(tmp_path)
    planner = _planner(tmp_path, ReadOnly())
    snapshot = planner.snapshot([ResolvedTarget(target, identity)])
    plan = planner.plan(identity, snapshot.grouped[identity])

    assert len(plan.candidates) == 1, "the read-only inspector lost the candidate"
    assert not hasattr(ReadOnly(), "try_exclusive"), (
        "the read-only fixture unexpectedly exposes acquisition"
    )


def test_planning_creates_no_registry_state(tmp_path: Path) -> None:
    """The planning query leaves an absent registry absent."""
    registry = LeaseRegistry(tmp_path / "leases")

    candidates, _plan_result = _plan(tmp_path, registry)

    assert len(candidates) == 1, "an unleased stale candidate was not planned"
    assert not registry.directory.exists(), (
        "planning created registry state through the lease query"
    )


def test_planning_observes_a_real_shared_lease(tmp_path: Path) -> None:
    """A real shared holder is reported busy without a planning acquisition."""
    target = make_target(tmp_path, "stale", 1)
    identity = synthetic_identity(tmp_path)
    registry = LeaseRegistry(tmp_path / "leases")
    status, lease = registry.acquire_shared(target)
    assert status is LeaseStatus.ACQUIRED, "the fixture could not lease the target"
    assert lease is not None, "an acquired lease returned no holder"
    try:
        planner = _planner(tmp_path, registry)
        snapshot = planner.snapshot([ResolvedTarget(target, identity)])
        plan = planner.plan(identity, snapshot.grouped[identity])
    finally:
        lease.release()

    assert not plan.candidates, "a shared holder's tree was planned for deletion"
    assert plan.diagnostics.protection_reasons[PROTECT_LEASE_HELD] == 1, (
        "the real shared lease did not record its reason"
    )


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        pytest.param(LeaseStatus.BUSY, PROTECT_LEASE_HELD, id="busy"),
        pytest.param(LeaseStatus.UNKNOWN, PROTECT_LEASE_UNKNOWN, id="unknown"),
    ],
)
def test_a_refused_lease_is_recorded_with_its_reason(
    tmp_path: Path, status: LeaseStatus, reason: str
) -> None:
    """A busy or unanswerable lease keeps the tree out of the plan."""
    candidates, plan = _plan(tmp_path, RefusingLeases(status))

    assert not candidates, "a leased candidate was planned for deletion"
    assert plan.diagnostics.protection_reasons[reason] == 1, (
        "the refused lease did not record its reason"
    )


def test_the_build_check_outranks_the_lease_probe(tmp_path: Path) -> None:
    """A live build is named before a lease that would also protect it."""
    target = make_target(tmp_path, "stale", 1)
    identity = synthetic_identity(tmp_path)
    planner = _planner(
        tmp_path, RefusingLeases(LeaseStatus.BUSY), detector=ProtectEverything()
    )
    snapshot = planner.snapshot([ResolvedTarget(target, identity)])
    plan = planner.plan(identity, snapshot.grouped[identity])

    assert not plan.candidates, "a live build was planned for deletion"
    assert plan.diagnostics.protection_reasons[PROTECT_ACTIVE_BUILD] == 1, (
        "the active-build reason was not recorded before the lease"
    )
    assert PROTECT_LEASE_HELD not in plan.diagnostics.protection_reasons, (
        "the lease probe outranked the build detector"
    )
