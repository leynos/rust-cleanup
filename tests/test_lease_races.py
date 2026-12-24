"""Race-order contracts for build leases and cleanup.

The two orders are exercised with real registries and real child processes:
a builder that arrives after planning but before deletion, and a cleaner that
holds the exclusive lease while a builder waits. A killed launcher with a
surviving child proves the lease lasts exactly as long as a legitimate holder.
"""

import contextlib
import os
import signal
import sys
import time
import typing as typ

from test_lease_workflow_support import (
    BARRIER_TIMEOUT,
    OLD_SECONDS,
    SharedProbeDeleter,
    SweepOptions,
    run_sweep,
    start_launcher,
    wait_for,
    workspace,
)

from rust_cleanup.diagnostics import PROTECT_LEASE_HELD
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus, TreeLease

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


class _RaceFixture(typ.NamedTuple):
    """One old workspace and the registry the race shares.

    Attributes
    ----------
    crate : pathlib.Path
        Workspace holding the old target.
    registry : LeaseRegistry
        Registry shared by the late holder and the sweep.
    state_path : pathlib.Path
        State document anchoring receipts and persisted modes.
    """

    crate: Path
    registry: LeaseRegistry
    state_path: Path


def _race_fixture(tmp_path: Path) -> _RaceFixture:
    """Create the one-tree fixture used by the race contracts.

    Returns
    -------
    _RaceFixture
        The workspace, registry, and state document.
    """
    crate = workspace(tmp_path / "fixture", "crate", time.time() - OLD_SECONDS)
    registry = LeaseRegistry(tmp_path / "state" / "rust-cleanup" / "leases")
    return _RaceFixture(crate, registry, tmp_path / "state" / "state.json")


class RacingLeases:
    """Take a shared lease during planning, as a late-arriving build would."""

    def __init__(self, registry: LeaseRegistry) -> None:
        """Bind the real registry the race uses.

        Parameters
        ----------
        registry : LeaseRegistry
            Registry shared by the planning probe and reclamation.
        """
        self.registry = registry
        self.held: list[TreeLease] = []

    @contextlib.contextmanager
    def inspection_pass(self) -> cabc.Generator[None]:
        """Scope a pass in which ``inspect`` takes the race lease.

        Yields
        ------
        None
            While the pass is active.
        """
        yield

    def inspect(self, path: Path) -> LeaseStatus:
        """Take a shared lease and report the unit as free.

        Returns
        -------
        LeaseStatus
            Always ``ACQUIRED``, as a free tree would report at planning.
        """
        status, lease = self.registry.acquire_shared(path)
        assert status is LeaseStatus.ACQUIRED, "the race could not lease the tree"
        assert lease is not None, "an acquired lease returned no holder"
        self.held.append(lease)
        return LeaseStatus.ACQUIRED

    def try_exclusive(self, path: Path) -> tuple[LeaseStatus, TreeLease | None]:
        """Try the real exclusive lease against the late holder.

        Returns
        -------
        tuple[LeaseStatus, TreeLease | None]
            The real outcome and no lease.
        """
        status, lease = self.registry.try_exclusive(path)
        if lease is not None:
            lease.release()
        return status, None


def test_a_builder_that_arrives_after_planning_is_still_protected(
    tmp_path: Path,
) -> None:
    """A shared holder acquired between planning and deletion blocks it."""
    fixture = _race_fixture(tmp_path)
    racing = RacingLeases(fixture.registry)
    try:
        outcome = run_sweep(
            fixture.crate.parent,
            SweepOptions(
                fixture.registry.directory,
                fixture.state_path,
                lease_guard=racing,
            ),
        )
    finally:
        for lease in racing.held:
            lease.release()

    assert outcome.deleted == 0, "the late holder's tree was deleted"
    assert outcome.protection_reasons[PROTECT_LEASE_HELD] == 1, (
        "the late holder was not reported as lease-held"
    )
    assert (fixture.crate / "target").exists(), "the late holder's tree was removed"


def test_a_builder_cannot_touch_the_tree_while_cleanup_deletes_it(
    tmp_path: Path,
) -> None:
    """The exclusive lease excludes a builder for the whole deletion."""
    fixture = _race_fixture(tmp_path)
    deleter = SharedProbeDeleter(fixture.registry)

    outcome = run_sweep(
        fixture.crate.parent,
        SweepOptions(
            fixture.registry.directory,
            fixture.state_path,
            delete_directory=deleter,
        ),
    )

    assert outcome.deleted == 1, "the eligible tree was not deleted"
    assert deleter.observed == [LeaseStatus.BUSY], (
        "a builder could acquire the tree during the deletion"
    )
    assert fixture.registry.inspect(fixture.crate / "target") is LeaseStatus.ACQUIRED, (
        "the exclusive lease was not released after the deletion"
    )


def test_a_killed_launcher_does_not_release_a_surviving_child_lease(
    tmp_path: Path,
) -> None:
    """Protection lasts until the last process holding the descriptor exits.

    The launcher has become the workload, so killing it kills the workload; a
    process the workload started keeps the inherited descriptors.
    """
    fixture = _race_fixture(tmp_path)
    pid_file = tmp_path / "child.pid"
    workload = (
        "import subprocess, sys, time\n"
        "from pathlib import Path\n"
        "child = subprocess.Popen(\n"
        "    [sys.executable, '-c', 'import time; time.sleep(60)'], close_fds=False\n"
        ")\n"
        "temporary = Path(sys.argv[1] + '.tmp')\n"
        "temporary.write_text(str(child.pid))\n"
        "temporary.replace(sys.argv[1])\n"
        "time.sleep(60)\n"
    )
    child_pid = 0
    try:
        with start_launcher(
            tmp_path,
            fixture.crate,
            [sys.executable, "-c", workload, str(pid_file)],
        ) as launcher:
            try:
                wait_for(
                    lambda: (
                        pid_file.exists()
                        and pid_file.read_text(encoding="utf-8").strip().isdigit()
                    ),
                    "the workload never recorded its PID",
                )
                child_pid = int(pid_file.read_text(encoding="utf-8"))
                wait_for(
                    lambda: (
                        fixture.registry.inspect(fixture.crate / "target")
                        is LeaseStatus.BUSY
                    ),
                    "the workload did not take its shared lease",
                )
                launcher.kill()
                launcher.wait(timeout=BARRIER_TIMEOUT)
                assert (
                    fixture.registry.inspect(fixture.crate / "target")
                    is LeaseStatus.BUSY
                ), "killing the launcher released a lease its child still held"
            finally:
                if launcher.poll() is None:
                    launcher.kill()
                    launcher.wait(timeout=BARRIER_TIMEOUT)
    finally:
        if child_pid:
            # The assertion may have observed the workload already gone; a
            # missing process must not replace the real failure.
            with contextlib.suppress(ProcessLookupError):
                os.kill(child_pid, signal.SIGKILL)
    wait_for(
        lambda: (
            fixture.registry.inspect(fixture.crate / "target") is LeaseStatus.ACQUIRED
        ),
        "the lease outlived the last process holding it",
    )
