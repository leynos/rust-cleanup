"""Opt-in real launcher and adapter contract in a disposable systemd scope.

Set BUILDLIMITS_CONTRACT_ROOT to a verified companion checkout. Its harness
creates uniquely named user units and a local pool. This test never changes
installed host services or the host's compiler budget.
"""

import contextlib
import importlib
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - executes the launcher under test.
import sys
from pathlib import Path

import pytest
from cargo_resolution_support import make_workspace

from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus


@pytest.mark.parametrize("lose_owners", [False, True])
def test_real_launcher_retains_custody_until_scope_exit(
    tmp_path: Path, *, lose_owners: bool
) -> None:
    """The installed CLI retains the tree during a real admitted writer."""
    root = os.environ.get("BUILDLIMITS_CONTRACT_ROOT")
    if not root or os.environ.get("BUILD_LIMITS_HOST_ACCEPTANCE") != "1":
        pytest.skip(
            "requires a verified companion and isolated user systemd acceptance"
        )
    sys.path.insert(0, str(Path(root) / "tests"))
    companion = importlib.import_module("systemd_harness")

    project = make_workspace(tmp_path / "project")
    registry = LeaseRegistry(tmp_path / "state/rust-cleanup/leases")
    launcher = Path(__file__).resolve().parents[1] / ".venv/bin/rust-cleanup-lease"
    assert launcher.is_file(), "test the installed entry point"
    with contextlib.closing(companion.Harness(1)) as harness:
        harness.start()
        environment = {
            **harness.env,
            "XDG_STATE_HOME": str(tmp_path / "state"),
            "CARGO_TARGET_DIR": str(project / "target"),
        }
        script = (
            "from pathlib import Path; import time; "
            "Path('writer').touch(); time.sleep(2); Path('finished').touch()"
        )
        command = [
            str(launcher),
            "--lease-handoff",
            "v1",
            "--",
            str(harness.adapter),
            sys.executable,
            "-c",
            script,
        ]
        with subprocess.Popen(command, cwd=project, env=environment) as child:  # ruff: ignore[subprocess-without-shell-equals-true] - verified fixture argv.
            assert companion.wait_for((project / "writer").exists), (
                "writer starts after arm"
            )
            assert registry.try_exclusive(project / "target")[1] is None, (
                "live writer is protected"
            )
            if lose_owners:
                _kill_verified_custodian(child.pid, project)
                harness.kill_supervisor()
                assert child.wait(timeout=20) != 0, "lost supervisor refuses adapter"
                assert registry.try_exclusive(project / "target")[1] is None, (
                    "writer loss must leave its tree protected"
                )
                assert companion.wait_for((project / "finished").exists), (
                    "the owned writer must finish before manual recovery"
                )
                _recover_fenced_tree(registry, project / "target")
            else:
                assert child.wait(timeout=20) == 0, (
                    "workload status survives the handoff"
                )
        assert companion.wait_for(
            lambda: registry.inspect(project / "target") is LeaseStatus.ACQUIRED
        ), "empty scope releases custody"
        _, held = registry.try_exclusive(project / "target")
        assert held is not None, "cleaner can reclaim after completion"
        held.release()


def _recover_fenced_tree(registry: LeaseRegistry, target: Path) -> None:
    """Verify that the fence alone blocks cleanup before manual recovery."""
    fences = list(registry.directory.glob("*.pending"))
    assert fences, "custodian loss leaves a durable interlock"
    assert registry.inspect(target) is LeaseStatus.FENCED, "persistent fence"
    assert registry.try_exclusive(target) == (LeaseStatus.FENCED, None), (
        "the fence alone must prevent reclamation"
    )
    for pending in fences:
        pending.unlink()


def _kill_verified_custodian(adapter: int, project: Path) -> None:
    """Signal only the fixture's child after checking its retained scope handle."""
    children = Path(f"/proc/{adapter}/task/{adapter}/children")
    (custodian,) = map(int, children.read_text(encoding="utf-8").split())
    descriptor = os.pidfd_open(custodian)
    try:
        proc = Path(f"/proc/{custodian}")
        assert (proc / "cwd").resolve() == project, "owned fixture process"
        assert os.getsid(custodian) == custodian, "independent custodian session"
        assert str(custodian) in children.read_text(encoding="utf-8").split(), (
            "still our child"
        )
        assert any(
            str(entry.readlink()).endswith(".scope/cgroup.events")
            for entry in (proc / "fd").iterdir()
        ), "custodian has the original scope"
        signal.pidfd_send_signal(descriptor, signal.SIGKILL)
    finally:
        os.close(descriptor)
