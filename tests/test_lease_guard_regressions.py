"""Guard unsafe fallback and refusal-marker inheritance on strict launches.

These regressions protect refusal and ownership checks before the wider
custody lifecycle tests exercise successful handoff.
"""

import dataclasses as dc
import os
import socket
import typing as typ
from unittest import mock

from fault_support import fail_with_os_error
from lease_support import held_shared_lease
from test_lease_workflow_support import launcher_environment

from rust_cleanup import (
    lease_custody,
    lease_launch_execution,
    lease_launch_refusal,
    lease_launcher,
)
from rust_cleanup.custody_process import PROCESS
from rust_cleanup.lease_launch_dependencies import LaunchDependencies
from rust_cleanup.lease_launch_state import Execution
from rust_cleanup.lease_refusal import RefusalChannel
from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    import collections.abc as cabc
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

    unexpected_start = mock.Mock(
        side_effect=AssertionError("strict refusal must not launch work")
    )
    registry = LeaseRegistry(tmp_path / "registry")
    # The fallback execs on its own, so the workload stub alone cannot see it.
    unexpected_fallback = mock.Mock(
        side_effect=AssertionError("strict refusal must not run unleased")
    )
    monkeypatch.setattr(lease_launch_refusal, "start_unleased", unexpected_fallback)

    status = lease_launcher.main(
        [
            "--lease-handoff",
            "v1",
            "--unleased-on-refusal",
            str(journal),
            "--",
            "true",
        ],
        lease_registry=registry,
        environment=launcher_environment(tmp_path, workspace),
        dependencies=LaunchDependencies(
            workload=unexpected_start,
            # Custody cannot start either, so a launch that passed preflight
            # would reach the fallback and not a waiting custodian.
            process=dc.replace(
                PROCESS, socketpair=fail_with_os_error("no custody channel")
            ),
        ),
    )

    assert status == lease_launcher.EXIT_REFUSED, "strict refusal exits refused"
    assert not journal.exists(), "strict refusal did not record an unleased run"


def test_strict_workload_cannot_inherit_the_refusal_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The strict exec boundary closes the marker before starting work."""
    registry, unit, lease = held_shared_lease(tmp_path)
    marker_read, marker_write = os.pipe()
    control_child = socket.socketpair()[1]
    observed: list[bool] = []

    def inspect(
        _command: cabc.Sequence[str], _environment: cabc.Mapping[str, str]
    ) -> int:
        """Record descriptor inheritance at the workload boundary.

        Returns
        -------
        int
            Successful fixture workload status.
        """
        observed.append(os.get_inheritable(marker_write))
        return 0

    execution = Execution(
        workload=inspect,
        strict=True,
        command=("true",),
        units=(unit,),
        cwd=tmp_path,
        environment={},
        registry=registry,
        channel=RefusalChannel(marker_write),
        custodian_start=lambda *_: lease_custody.CustodianStart(control_child),
    )
    try:
        inherited_on_entry = True
        os.set_inheritable(marker_write, inherited_on_entry)
        result = lease_launch_execution._run(execution, [lease], registry.directory)
        assert result == 0, "strict workload reaches exec boundary"
        assert observed == [False], "marker cannot be inherited by workload"
    finally:
        lease.release()
        os.close(marker_read)
        os.close(marker_write)
        control_child.close()
