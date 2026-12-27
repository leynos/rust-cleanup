"""Guard unsafe fallback and refusal-marker inheritance on strict launches."""

import os
import socket
import typing as typ

from rust_cleanup import lease_custody, lease_launcher
from rust_cleanup.lease_refusal import RefusalChannel
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_strict_refusal_never_runs_the_unleased_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Strict custody refusal cannot start a workload through the fallback."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "Cargo.toml").write_text("[workspace]\nmembers = []\n")
    monkeypatch.chdir(workspace)
    journal = tmp_path / "unleased.log"
    started = tmp_path / "started"
    command = ("/bin/sh", "-c", f"touch {started}")
    monkeypatch.setattr(lease_custody, "offer", lambda *_args: None)
    registry = LeaseRegistry(tmp_path / "registry")

    status = lease_launcher.main(
        [
            "--lease-handoff",
            "v1",
            "--unleased-on-refusal",
            str(journal),
            "--",
            *command,
        ],
        lease_registry=registry,
    )

    assert status == lease_launcher.EXIT_REFUSED, "strict refusal exits refused"
    assert not started.exists(), "unsafe fallback did not run the workload"
    assert not journal.exists(), "strict refusal did not record an unleased run"


def test_strict_workload_cannot_inherit_the_refusal_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The strict exec boundary closes the marker before starting work."""
    registry = LeaseRegistry(tmp_path / "registry")
    unit = tmp_path / "target"
    unit.mkdir()
    status, lease = registry.acquire_shared(unit)
    assert status is LeaseStatus.ACQUIRED, "the fixture requires an acquired lease"
    assert lease is not None, "the fixture requires a live descriptor"
    marker_read, marker_write = os.pipe()
    control_child = socket.socketpair()[1]
    observed: list[bool] = []

    def inspect(_command: tuple[str, ...], _environment: dict[str, str]) -> int:
        """Record descriptor inheritance at the workload boundary.

        Returns
        -------
        int
            Successful fixture workload status.
        """
        observed.append(os.get_inheritable(marker_write))
        return 0

    monkeypatch.setattr(lease_custody, "offer", lambda *_args: control_child)
    monkeypatch.setattr(lease_launcher, "start_workload", inspect)
    execution = lease_launcher._Execution(
        strict=True,
        command=("true",),
        units=(unit,),
        cwd=tmp_path,
        environment={},
        registry=registry,
        channel=RefusalChannel(marker_write),
    )
    try:
        result = lease_launcher._run(execution, [lease], registry.directory)
        assert result == 0, "strict workload reaches exec boundary"
        assert observed == [False], "marker cannot be inherited by workload"
    finally:
        lease.release()
        os.close(marker_read)
        os.close(marker_write)
        control_child.close()
