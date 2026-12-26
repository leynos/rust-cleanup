"""Contracts for the planner's read-only query boundary.

Planning measures usage, reads persisted modes, and probes Cargo locks, but it
must not write state or delete anything: those are the reclaimer's jobs. These
tests drive the query half with recording ports and assert that boundary, and
that a sweep accepts an injected lock probe through :class:`CleanupRun`.
"""

import typing as typ
from unittest import mock

from conftest import InactiveBuilds, build_run, make_target, synthetic_identity
from lease_support import granted_leases

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.activity import inventory_getter, newest_mtime
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.filesystem import ResolvedTarget
from rust_cleanup.planning import Planner
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_planning_probes_locks_but_writes_no_state(tmp_path: Path) -> None:
    """The query half consults its lock port without writing stored state."""
    target = make_target(tmp_path, "stale", 1)
    identity = synthetic_identity(tmp_path)
    store = mock.Mock(spec=StateStore, mode_for=mock.Mock(return_value=None))
    lock = mock.Mock(holds_lock=mock.Mock(return_value=False))
    planner = Planner(
        config=DEFAULT_CONFIG,
        store=store,
        usage_getter=lambda _path: 50.0,
        inventory_getter=inventory_getter(lambda _path: 100.0),
        detector=InactiveBuilds(),
        lock_probe=lock,
        lease_probe=granted_leases(),
        now=10000.0,
        warn=lambda _message: None,
    )

    snapshot = planner.snapshot([ResolvedTarget(target, identity)])
    plan = planner.plan(identity, snapshot.grouped[identity])

    assert [candidate.path for candidate in plan.candidates] == [target], (
        "an eligible candidate was not planned"
    )
    assert lock.holds_lock.called, "the injected lock probe was not consulted"
    store.set_mode.assert_not_called()
    store.save.assert_not_called()


def test_the_planner_takes_its_activity_from_the_inventory(tmp_path: Path) -> None:
    """A candidate carries what the inventory walk read from its tree."""
    stamp = 5000.0
    target = make_target(tmp_path, "project", stamp)
    identity = synthetic_identity(tmp_path)
    planner = Planner(
        config=DEFAULT_CONFIG,
        store=mock.Mock(spec=StateStore),
        usage_getter=lambda _path: 50.0,
        inventory_getter=inventory_getter(newest_mtime),
        detector=InactiveBuilds(),
        lock_probe=mock.Mock(),
        lease_probe=granted_leases(),
        now=10000.0,
        warn=lambda _message: None,
    )

    snapshot = planner.snapshot([ResolvedTarget(target, identity)])

    (candidate,) = snapshot.grouped[identity]
    assert candidate.last_activity == stamp, "read from the tree"


def test_a_sweep_uses_the_injected_lock_probe(tmp_path: Path) -> None:
    """A scripted lock probe reaches the planner and reclaimer through the run."""
    make_target(root=tmp_path, name="stale", activity=1)
    probe = mock.Mock(holds_lock=mock.Mock(return_value=False))

    outcome = cleanup_scan_roots(
        (tmp_path,),
        build_run(
            state_store=StateStore(tmp_path / "state.json"),
            active_build_detector=InactiveBuilds(),
            identity_getter=lambda _path: synthetic_identity(tmp_path),
            usage_getter=lambda _path: 50.0,
            lock_probe=probe,
            now=10000,
        ),
    )

    assert probe.holds_lock.called, "the sweep ignored the injected lock probe"
    assert outcome.deleted == 1, "the injected probe prevented an eligible deletion"
