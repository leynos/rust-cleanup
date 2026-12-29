"""Opt-in real launcher and adapter contract in a disposable systemd scope.

Set BUILDLIMITS_CONTRACT_ROOT to a verified companion checkout. Its harness
creates uniquely named user units and a local pool. This test never changes
installed host services or the host's compiler budget.
"""

import fcntl
import importlib
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - executes the launcher under test.
import sys
import typing as typ
from contextlib import closing
from pathlib import Path

import pytest
from test_lease_workflow import _workflow_fixture
from test_lease_workflow_support import SweepOptions, run_sweep, wait_for

from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from test_lease_workflow import _WorkflowFixture

    from rust_cleanup.lease_registry import LeaseRegistry

_WRITER_SCRIPT = """from pathlib import Path
import time,os
Path('writer').write_text(str(os.getpid()))
for _ in range(1200):
    if Path('done').exists():
        break
    time.sleep(.1)
Path('finished').touch()
"""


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

    fixture = _workflow_fixture(tmp_path)
    project = fixture.leased
    launcher = Path(__file__).resolve().parents[1] / ".venv/bin/rust-cleanup-lease"
    assert launcher.is_file(), "test the installed entry point"
    with closing(companion.Harness(1)) as harness:
        harness.start()
        environment = {
            **harness.env,
            "XDG_STATE_HOME": str(tmp_path / "state"),
            "CARGO_TARGET_DIR": str(project / "target"),
        }
        command = [
            str(launcher),
            "--lease-handoff",
            "v1",
            "--",
            str(harness.adapter),
            sys.executable,
            "-c",
            _WRITER_SCRIPT,
        ]
        with subprocess.Popen(command, cwd=project, env=environment) as child:  # ruff: ignore[subprocess-without-shell-equals-true] - verified fixture argv.
            try:
                assert companion.wait_for((project / "writer").exists), (
                    "writer starts after arm"
                )
                if lose_owners:
                    _kill_verified_custodian(child.pid, project)
                    harness.kill_supervisor()
                    assert child.wait(timeout=20) != 0, (
                        "lost supervisor refuses adapter"
                    )
                _sweep_protected(fixture)
            finally:
                (project / "done").touch()
            _finish_writer(fixture, child, lose_owners=lose_owners)
        assert companion.wait_for(
            lambda: not list(fixture.registry.directory.glob("*.pending"))
        ), "completion or manual recovery clears fences"
        assert (
            run_sweep(
                project.parent,
                SweepOptions(fixture.registry.directory, fixture.state_path),
            ).deleted
            == 1
        ), "cleaner reclaims after verified completion"
        assert not (project / "target").exists(), "released tree is deleted"


def _sweep_protected(fixture: _WorkflowFixture) -> None:
    """Use the real cleaner while a stale equal control demonstrates progress."""
    outcome = run_sweep(
        fixture.leased.parent,
        SweepOptions(fixture.registry.directory, fixture.state_path),
    )
    assert not (fixture.control / "target").exists(), "equal control is reclaimed"
    assert (fixture.leased / "target/build.o").exists(), "writer tree survives cleaner"
    assert Path("/proc", (fixture.leased / "writer").read_text()).exists(), (
        "writer remains alive after the cleaner runs"
    )
    assert outcome.protection_reasons["lease-custody-pending"] == 1, (
        "custody protection is counted"
    )


def _finish_writer(
    fixture: _WorkflowFixture, child: subprocess.Popen[bytes], *, lose_owners: bool
) -> None:
    """Confirm writer exit before releasing or manually recovering protection."""
    project = fixture.leased
    wait_for((project / "finished").exists, "writer finishes")
    wait_for(
        lambda: not Path("/proc", (project / "writer").read_text()).exists(),
        "writer exits before recovery",
    )
    if lose_owners:
        assert (
            run_sweep(
                project.parent,
                SweepOptions(fixture.registry.directory, fixture.state_path),
            ).deleted
            == 0
        ), "fence alone blocks cleaner after writer exit"
        _recover_fenced_tree(fixture.registry, project / "target")
    else:
        assert child.wait(timeout=20) == 0, "workload status survives handoff"


def _recover_fenced_tree(registry: LeaseRegistry, target: Path) -> None:
    """Verify that the fence alone blocks cleanup before manual recovery."""
    fences = list(registry.directory.glob("*.pending"))
    assert fences, "custodian loss leaves a durable interlock"
    assert registry.inspect(target) is LeaseStatus.FENCED, "persistent fence"
    assert registry.try_exclusive(target) == (LeaseStatus.FENCED, None), (
        "the fence alone must prevent reclamation"
    )
    for pending in fences:
        with pending.open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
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
