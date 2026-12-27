"""Unknown scope readings keep the real custody fence in place."""

import dataclasses as dc
import fcntl
import os
import socket
import typing as typ
from pathlib import Path

import pytest
from lease_support import held_shared_lease

from rust_cleanup import lease_custody
from rust_cleanup.custody_environment import KERNEL, CustodyEnvironment
from rust_cleanup.custody_process import PROCESS
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.lease_handle import Lease
    from rust_cleanup.lease_registry import LeaseRegistry


class _CustodyState(typ.NamedTuple):
    """Resources owned by the unknown-population scenario."""

    registry: LeaseRegistry
    unit: Path
    events: int
    lease: Lease


@pytest.fixture
def custody_state(tmp_path: Path) -> cabc.Iterator[_CustodyState]:
    """Provide an acquired lock and original events descriptor.

    Yields
    ------
    _CustodyState
        Registry, unit, events descriptor, and held lease.
    """
    registry, unit, lease = held_shared_lease(tmp_path)
    events_path = tmp_path / "cgroup.events"
    events_path.write_bytes(b"populated 1\n")
    events = os.open(events_path, os.O_RDONLY)
    try:
        yield _CustodyState(registry, unit, events, lease)
    finally:
        os.close(events)
        lease.release()


class _UnknownScopeScenario:
    """Drive unknown observations while checking real lease resources."""

    def __init__(self, state: _CustodyState, *, reporter_fails: bool) -> None:
        """Initialize scripted reads and diagnostic behaviour."""
        self.state = state
        self.reporter_fails = reporter_fails
        self.readings = iter([
            b"populated 1\n",
            b"unknown\n",
            b"unknown\n",
            b"populated 0\n",
        ])
        self.received_events: list[int] = []
        self.reports: list[str] = []
        self.sleep_count = 0
        self.event_identity = os.fstat(state.events)

    def _read_events(self, descriptor: int) -> bytes:
        """Return the next population observation through the received fd.

        Returns
        -------
        bytes
            Next scripted population reading.
        """
        self.received_events.append(descriptor)
        return next(self.readings)

    def _readlink(self, descriptor: int) -> Path:
        """Identify the original events descriptor as a cgroup events path.

        Returns
        -------
        Path
            A valid cgroup events path or the descriptor's real link.
        """
        candidate = os.fstat(descriptor)
        if (candidate.st_dev, candidate.st_ino) == (
            self.event_identity.st_dev,
            self.event_identity.st_ino,
        ):
            return Path("/sys/fs/cgroup/fixture/cgroup.events")
        return Path(f"/proc/self/fd/{descriptor}").readlink()

    def _check_fence(self, _duration: float) -> None:
        """Verify each wait keeps both rights and the persistent fence live."""
        self.sleep_count += 1
        assert tuple(self.state.registry.directory.glob("*.pending")), (
            "unknown population retains its persistent fence"
        )
        assert os.fstat(self.state.lease.descriptor), (
            "the registry lock right remains live"
        )
        assert os.fstat(self.received_events[0]), (
            "the original events right remains live"
        )
        assert self.state.registry.inspect(self.state.unit) is LeaseStatus.FENCED, (
            "the cleaner still sees custody"
        )

    def _report(self, category: str) -> None:
        """Record diagnostics and optionally fail the unknown-state report.

        Raises
        ------
        OSError
            When the injected unknown-state diagnostic transport fails.
        """
        self.reports.append(category)
        if category == "scope-unknown" and self.reporter_fails:
            raise OSError

    def kernel(self) -> CustodyEnvironment:
        """Return the kernel port backed by real descriptors and scripted reads.

        Returns
        -------
        CustodyEnvironment
            Test operations using the scenario's scripted observations.
        """
        return dc.replace(
            KERNEL,
            read_events=self._read_events,
            readlink=self._readlink,
            flags=lambda descriptor: fcntl.fcntl(descriptor, fcntl.F_GETFL),
            sleep=self._check_fence,
            report=self._report,
        )

    def close_received_events(self) -> None:
        """Close descriptor copies received over the arm socket."""
        for descriptor in set(self.received_events):
            os.close(descriptor)


@pytest.mark.parametrize("reporter_fails", [False, True])
def test_unknown_population_preserves_fence_until_verified_empty(
    custody_state: _CustodyState, *, reporter_fails: bool
) -> None:
    """Unknown reads retain rights and fence until the empty reading."""
    scenario = _UnknownScopeScenario(custody_state, reporter_fails=reporter_fails)
    process = dc.replace(PROCESS, kernel=scenario.kernel(), report=scenario._report)
    control, peer = socket.socketpair()
    try:
        with control, peer:
            socket.send_fds(peer, [b"arm"], [custody_state.events])
            lease_custody._watch(
                control,
                custody_state.registry.directory,
                custody_state.lease.descriptors,
                process,
            )
        assert scenario.sleep_count == 2, "both unknown states retain custody"
        assert not tuple(custody_state.registry.directory.glob("*.pending")), (
            "verified empty removes the fence"
        )
        custody_state.lease.release()
        assert (
            custody_state.registry.inspect(custody_state.unit) is LeaseStatus.ACQUIRED
        ), "verified empty restores cleaner eligibility"
        assert scenario.reports.count("scope-unknown") == 1, (
            "unknown reporting is attempted once even when the reporter fails"
        )
    finally:
        scenario.close_received_events()
