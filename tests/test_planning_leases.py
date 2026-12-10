"""Contracts for the planner's managed-lease protection.

Planning is a query: it probes the exclusive lease, releases it, and records
a fixed reason when a managed build holds the tree or the lease cannot be
answered. Reclamation repeats the acquisition around the deletion; these
cases pin the planning half and its place after the conservative checks.
"""

import typing as typ

from conftest import InactiveBuilds, make_target, synthetic_identity
from lease_support import GrantedLeases, RefusingLeases

from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.diagnostics import PROTECT_LEASE_HELD, PROTECT_LEASE_UNKNOWN
from rust_cleanup.filesystem import ResolvedTarget
from rust_cleanup.planning import Planner
from rust_cleanup.reclaim import LeaseGuard, LeaseStatus, TargetCandidate
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.plans import FilesystemPlan


class _FreeLocks:
    """Report every Cargo lock as free."""

    def holds_lock(self, candidate: Path) -> bool:
        """Report a free lock.

        Returns
        -------
        bool
            Always ``False``.
        """
        return False


def _plan(
    tmp_path: Path, leases: LeaseGuard
) -> tuple[list[TargetCandidate], FilesystemPlan]:
    """Plan one stale candidate with the supplied lease port.

    Returns
    -------
    tuple[list[TargetCandidate], FilesystemPlan]
        The eligible candidates and the completed filesystem plan.
    """
    target = make_target(tmp_path, "stale", 1)
    identity = synthetic_identity(tmp_path)
    planner = Planner(
        config=DEFAULT_CONFIG,
        store=StateStore(tmp_path / "state.json"),
        usage_getter=lambda _path: 50.0,
        activity_getter=lambda _path: 100.0,
        detector=InactiveBuilds(),
        lock_probe=_FreeLocks(),
        lease_probe=leases,
        now=10000.0,
        warn=lambda _message: None,
    )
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


def test_a_busy_lease_is_recorded_as_lease_held(tmp_path: Path) -> None:
    """A managed build's shared lease keeps the tree out of the plan."""
    candidates, plan = _plan(tmp_path, RefusingLeases(LeaseStatus.BUSY))

    assert not candidates, "a leased candidate was planned for deletion"
    assert plan.diagnostics.protection_reasons[PROTECT_LEASE_HELD] == 1, (
        "the busy lease did not record its reason"
    )


def test_an_unanswerable_lease_is_recorded_as_lease_unknown(
    tmp_path: Path,
) -> None:
    """An unsupported or unreadable lease keeps the tree out of the plan."""
    candidates, plan = _plan(tmp_path, RefusingLeases(LeaseStatus.UNKNOWN))

    assert not candidates, "a candidate with an unknown lease was planned"
    assert plan.diagnostics.protection_reasons[PROTECT_LEASE_UNKNOWN] == 1, (
        "the unknown lease did not record its reason"
    )
