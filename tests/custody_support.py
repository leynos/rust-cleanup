"""Share isolated custody targets and owned-child fork receipts.

Packet and lifecycle tests use these fixtures without changing production
custody policy. Callers must reap the recorded PIDs after observing completion.
"""

import dataclasses as dc
import typing as typ

import pytest

from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.custody_process import CustodyProcess


@pytest.fixture
def custody_target(tmp_path: Path) -> tuple[LeaseRegistry, Path]:
    """Provide a private registry and tree for custody participants.

    Returns
    -------
    tuple[LeaseRegistry, Path]
        Registry and output tree shared by simulated writer owners.
    """
    return LeaseRegistry(tmp_path / "registry"), tmp_path / "target"


def track_custody_process(process: CustodyProcess) -> tuple[CustodyProcess, list[int]]:
    """Record parent-side child PIDs while preserving the injected adapter.

    Returns
    -------
    tuple[CustodyProcess, list[int]]
        Process port and its caller-owned child PID receipt.
    """
    child_pids: list[int] = []

    def fork_and_record() -> int:
        """Fork and record only the parent-side child process ID.

        Returns
        -------
        int
            Zero in the child or its PID in the parent.
        """
        child_pid = process.fork()
        if child_pid:
            child_pids.append(child_pid)
        return child_pid

    return dc.replace(process, fork=fork_and_record), child_pids
