"""Installed console registration reaches armed custody without host delegation.

A synthetic scope identity supplies deterministic population evidence. Actual
forks, rights transfer, registry fences and the registered callable stay real.
The injected workload returns rather than replacing the pytest interpreter.
"""

import dataclasses as dc
import importlib.metadata
import os
import socket
import typing as typ

from cargo_resolution_support import make_workspace
from custody_support import track_custody_process
from test_lease_custody import _arm, _fixture_scope
from test_lease_workflow_support import launcher_environment

from rust_cleanup.custody_process import PROCESS
from rust_cleanup.custody_protocol import CONTROL
from rust_cleanup.lease_launch_dependencies import LaunchDependencies
from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    import pytest


def launch_with_armed_custody(
    events: Path,
    launch: cabc.Callable[[LaunchDependencies], int],
    while_armed: cabc.Callable[[], None],
) -> None:
    """Run a strict launch whose workload arms a real custodian, then reap it.

    ``launch`` calls an entrypoint with the supplied dependencies, and
    ``while_armed`` checks the registry from inside the workload.
    """
    events.write_bytes(b"populated 1\n")
    process, children = track_custody_process(
        dc.replace(PROCESS, kernel=_fixture_scope(events))
    )

    def workload(
        _command: cabc.Sequence[str], environment: cabc.Mapping[str, str]
    ) -> int:
        """Require acknowledgement, then check before returning.

        Returns
        -------
        int
            The fixture workload status.
        """
        descriptor = int(environment[CONTROL].removeprefix("v1:"))
        with socket.fromfd(descriptor, socket.AF_UNIX, socket.SOCK_SEQPACKET) as peer:
            _arm(peer, events)
        while_armed()
        return 17

    try:
        status = launch(LaunchDependencies(process=process, workload=workload))
        assert status == 17, "the entrypoint preserves the workload status"
        assert len(children) == 1, "one custodian, whose exit is checked below"
    finally:
        events.write_bytes(b"populated 0\n")
        for child in children:
            _, result = os.waitpid(child, 0)
            assert os.waitstatus_to_exitcode(result) == 0, "custodian completes"


def test_installed_console_callable_reaches_armed_custody(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The registered strict entrypoint executes only behind a durable fence."""
    entry = next(
        ep
        for ep in importlib.metadata.entry_points(group="console_scripts")
        if ep.name == "rust-cleanup-lease"
    )
    workspace = make_workspace(tmp_path / "workspace")
    monkeypatch.chdir(workspace)
    registry = LeaseRegistry(tmp_path / "registry")

    def while_armed() -> None:
        """Require a durable fence that a cleaner honours."""
        assert list(registry.directory.glob("*.pending")), "armed publishes a fence"
        assert registry.try_exclusive(workspace / "target")[0].name == "FENCED", (
            "cleanup refuses the armed tree"
        )

    launch_with_armed_custody(
        tmp_path / "events",
        lambda dependencies: entry.load()(
            ["--lease-handoff", "v1", "--", "cargo", "build"],
            lease_registry=registry,
            environment=launcher_environment(tmp_path, workspace),
            dependencies=dependencies,
        ),
        while_armed,
    )
    assert not list(registry.directory.glob("*.pending")), "completion removes fences"
