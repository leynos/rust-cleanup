"""Opt-in real launcher and adapter contract in a disposable systemd scope.

Set BUILDLIMITS_CONTRACT_ROOT to a verified companion checkout. Its harness
creates uniquely named user units and a local pool. This test never changes
installed host services or the host's compiler budget.
"""

import contextlib
import fcntl
import importlib
import os
import select
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - executes the launcher under test.
import sys
from pathlib import Path

import pytest
from cargo_resolution_support import make_workspace

from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

# Bound the wait so a broken test cannot leave a writer behind.
_WRITER = """
import os
import time
from pathlib import Path

Path("pid").write_text(str(os.getpid()), encoding="ascii")
Path("pid").rename("writer")
for _ in range(1500):
    if Path("release").exists():
        Path("finished").touch()
        break
    time.sleep(0.01)
else:
    raise SystemExit(1)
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

    project = make_workspace(tmp_path / "project")
    registry = LeaseRegistry(tmp_path / "state/rust-cleanup/leases")
    with contextlib.closing(companion.Harness(1)) as harness:
        harness.start()
        environment = {
            **harness.env,
            "XDG_STATE_HOME": str(tmp_path / "state"),
            "CARGO_TARGET_DIR": str(project / "target"),
        }
        command = _writer_command(harness.adapter)
        with subprocess.Popen(command, cwd=project, env=environment) as child:  # ruff: ignore[subprocess-without-shell-equals-true] - verified fixture argv.
            assert companion.wait_for((project / "writer").exists), (
                "writer starts after arm"
            )
            writer = int((project / "writer").read_text(encoding="ascii"))
            descriptor = os.pidfd_open(writer)
            try:
                _check_fence(registry, project, has_lock=True)
                if lose_owners:
                    _kill_verified_custodian(child.pid, project)
                    harness.kill_supervisor()
                    assert child.wait(timeout=20) != 0, (
                        "lost supervisor refuses adapter"
                    )
                    _check_fence(registry, project, has_lock=False)
                _release_and_observe_exit(project, descriptor)
            finally:
                (project / "release").touch()
                os.close(descriptor)
            if lose_owners:
                for pending in registry.directory.glob("*.pending"):
                    pending.unlink()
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
    assert not harness.runtime.exists(), "the isolated runtime has been removed"
    assert not harness.work.exists(), "the private work directory has been removed"
    assert not list(registry.directory.glob("*.pending")), "no pending fence remains"


def _writer_command(adapter: Path) -> list[str]:
    """Run the barrier writer through the installed v1 launcher and adapter.

    Returns
    -------
    list[str]
        The command that must wait until the custodian acknowledges the arm.
    """
    launcher = Path(__file__).resolve().parents[1] / ".venv/bin/rust-cleanup-lease"
    assert launcher.is_file(), "test the installed entry point"
    return [
        str(launcher),
        "--lease-handoff",
        "v1",
        "--",
        str(adapter),
        sys.executable,
        "-c",
        _WRITER,
    ]


def _check_fence(registry: LeaseRegistry, project: Path, *, has_lock: bool) -> None:
    """Check the persistent refusal independently of the kernel locks."""
    links = list(registry.directory.glob("*.pending"))
    assert links, "a live writer must have durable custody"
    for pending in links:
        expected = (
            pytest.raises(BlockingIOError) if has_lock else contextlib.nullcontext()
        )
        with pending.open("rb") as stream, expected:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert registry.try_exclusive(project / "target") == (LeaseStatus.FENCED, None), (
        "the upgraded cleaner must honour the fence even without a lock"
    )


def _release_and_observe_exit(project: Path, descriptor: int) -> None:
    """Release a still-live writer and observe process exit before recovery."""
    poll = select.poll()
    poll.register(descriptor, select.POLLIN)
    assert not poll.poll(0), "writer must still be alive during the lease checks"
    (project / "release").touch()
    assert poll.poll(5000), "the original writer must exit before removing links"
    assert (project / "finished").exists(), "writer completed after release"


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
