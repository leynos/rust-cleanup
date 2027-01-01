"""Fixtures shared by the build-lease workflow and race suites.

Both suites start real launcher processes against isolated workspaces and run
the real sweep with deterministic protection ports. This module keeps that
arrangement in one place so neither suite can quietly fork the fixture shape.
"""

import contextlib
import os
import shutil
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - it starts the launcher under test.
import sys
import time
import typing as typ
from pathlib import Path

from conftest import InactiveBuilds, make_target
from proc_support import UnheldLocks
from receipts_support import decode_receipts

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.config import CleanupConfig, PressurePolicy, RetentionPolicy
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.run import CleanupRun
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.diagnostics import CleanupOutcome
    from rust_cleanup.filesystem import DirectoryDeleter
    from rust_cleanup.lease_registry import Lease
    from rust_cleanup.reclaim import LeaseGuard, LeaseStatus

OLD_SECONDS = 100.0
BARRIER_TIMEOUT = 20.0
BLOCK_GRACE_SECONDS = 1.0
LAUNCHER = "from rust_cleanup.lease_launcher import main; raise SystemExit(main())"
SHORT_CONFIG = CleanupConfig(
    normal=RetentionPolicy(stale_after=1),
    pressure=PressurePolicy(stale_after=1, enter_percent=99, exit_percent=98),
    critical=PressurePolicy(stale_after=1, enter_percent=100, exit_percent=99),
)


class SweepOptions(typ.NamedTuple):
    """Paths and optional ports for one deterministic sweep.

    Attributes
    ----------
    registry : pathlib.Path
        Lease registry shared with the launcher under test.
    state_path : pathlib.Path
        State document anchoring receipts and persisted modes.
    dry_run : bool
        Whether the sweep only records its plan.
    delete_directory : DirectoryDeleter | None
        Deletion port, or ``None`` for the real recursive removal.
    lease_guard : LeaseGuard | None
        Lease port, or ``None`` for a registry rooted at ``registry``.
    """

    registry: Path
    state_path: Path
    dry_run: bool = False
    delete_directory: DirectoryDeleter | None = None
    lease_guard: LeaseGuard | None = None


def workspace(root: Path, name: str, activity: float) -> Path:
    """Create one workspace with a prebuilt target and an old artefact.

    Returns
    -------
    pathlib.Path
        The workspace root.
    """
    member = make_target(root, name, activity).parent
    (member / "Cargo.toml").write_text("[workspace]\nmembers = []\n", encoding="utf-8")
    return member


def run_sweep(root: Path, options: SweepOptions) -> CleanupOutcome:
    """Run one deterministic sweep with the registry under test.

    Returns
    -------
    CleanupOutcome
        The completed sweep outcome.
    """
    run = CleanupRun(
        config=SHORT_CONFIG,
        dry_run=options.dry_run,
        state_store=StateStore(options.state_path),
        active_build_detector=InactiveBuilds(),
        lock_probe=UnheldLocks(),
        lease_guard=options.lease_guard or LeaseRegistry(options.registry),
        delete_directory=options.delete_directory,
        correlation="run_leaseworkflow",
        warn=lambda _message: None,
    )
    return cleanup_scan_roots((root,), run)


def receipts(state_path: Path) -> list[dict[str, object]]:
    """Decode every receipt written beside ``state_path``.

    Returns
    -------
    list[dict[str, object]]
        Receipt lines in file order.
    """
    return decode_receipts(state_path.parent / "receipts")


def wait_for(predicate: cabc.Callable[[], bool], message: str) -> None:
    """Wait for ``predicate`` within the bounded barrier timeout.

    Raises
    ------
    AssertionError
        If the predicate never becomes true.
    """
    deadline = time.monotonic() + BARRIER_TIMEOUT
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError(message)


def age_tree(target: Path) -> None:
    """Set every file below ``target`` to an old modification time."""
    when = time.time() - OLD_SECONDS
    for root, _dirs, files in os.walk(target):
        for name in files:
            os.utime(Path(root) / name, (when, when))


class ChildBarrier(typ.NamedTuple):
    """Files a blocked child writes before and after its lease request.

    Attributes
    ----------
    marker : pathlib.Path
        File written once the child proceeds.
    started : pathlib.Path
        File written immediately before the child requests the lease.
    """

    marker: Path
    started: Path


def run_blocked_child(
    command: cabc.Sequence[str],
    barrier: ChildBarrier,
    lease: Lease,
    *,
    timeout: float = BARRIER_TIMEOUT,
) -> None:
    """Run a child that must block until ``lease`` is released, then finish.

    The child reports ``BUSY`` from a non-blocking request and then writes
    ``started`` before its blocking request. Waiting for that file and holding
    the lease through a short grace period proves the child really blocked; a
    non-blocking regression writes the marker inside the grace period.

    Parameters
    ----------
    command : collections.abc.Sequence[str]
        Child command words.
    barrier : ChildBarrier
        Files the child writes before and after its lease request.
    lease : Lease
        Held exclusive lease the child's shared acquisition waits on.
    timeout : float, default=BARRIER_TIMEOUT
        Seconds to wait for the child after releasing the lease.
    """
    try:
        child = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
            list(command),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except BaseException:
        lease.release()
        raise
    with child:
        try:
            wait_for(
                barrier.started.exists, "the child never reached its lease request"
            )
            time.sleep(BLOCK_GRACE_SECONDS)
            assert child.poll() is None, "the child did not block on the lease"
            assert not barrier.marker.exists(), (
                "the child touched the tree while it was leased"
            )
            lease.release()
            _out, error = child.communicate(timeout=timeout)
        except BaseException:
            _terminate(child)
            raise
        finally:
            lease.release()
    assert child.returncode == 0, error.decode()
    assert barrier.marker.exists(), "the child did not run after the lease was released"


def _terminate(child: subprocess.Popen[bytes]) -> None:
    """Kill and reap a blocked child so a failed test cannot hang on exit."""
    if child.poll() is not None:
        return
    child.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        child.wait(timeout=5)


class BarrierBuild(typ.NamedTuple):
    """One managed launcher blocked before its first write.

    Attributes
    ----------
    launcher : subprocess.Popen[bytes]
        Launcher process holding the shared lease.
    ready : pathlib.Path
        File the workload writes once it is waiting at the barrier.
    release : pathlib.Path
        File the test writes to let the workload continue.
    sentinel : pathlib.Path
        Artefact the workload writes after the barrier.
    """

    launcher: subprocess.Popen[bytes]
    ready: Path
    release: Path
    sentinel: Path


def start_barrier_build(tmp_path: Path, target_workspace: Path) -> BarrierBuild:
    """Start one managed launcher whose workload waits without writing.

    Returns
    -------
    BarrierBuild
        The launcher and the barrier files the test drives.
    """
    ready = tmp_path / "ready"
    release = tmp_path / "release"
    sentinel = target_workspace / "target" / "built-after-barrier"
    barrier = (
        "from pathlib import Path\n"
        "import sys, time\n"
        "ready, release, sentinel = map(Path, sys.argv[1:])\n"
        "ready.write_text('ready')\n"
        "while not release.exists():\n"
        "    time.sleep(0.02)\n"
        "artefact = sentinel.parent / 'build.o'\n"
        "assert artefact.read_text() == sentinel.parent.parent.name\n"
        "sentinel.write_text('built')\n"
    )
    launcher = start_launcher(
        tmp_path,
        target_workspace,
        [
            sys.executable,
            "-c",
            barrier,
            str(ready),
            str(release),
            str(sentinel),
        ],
    )
    return BarrierBuild(launcher, ready, release, sentinel)


def launcher_environment(tmp_path: Path, cwd: Path) -> dict[str, str]:
    """Return an isolated environment for one launcher child.

    The target is pinned to the fixture workspace so an ancestor Cargo config
    cannot redirect the lease away from the tree the test seeds.

    Returns
    -------
    dict[str, str]
        The inherited environment with private Cargo, home, and state paths.
    """
    environment: dict[str, str] = {
        **os.environ,
        "CARGO_HOME": str(tmp_path / "cargo-home"),
        "HOME": str(tmp_path / "home"),
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "CARGO_TARGET_DIR": str(cwd / "target"),
    }
    for variable in ("CARGO_BUILD_TARGET_DIR", "CARGO_BUILD_BUILD_DIR"):
        environment.pop(variable, None)
    return environment


def start_launcher(
    tmp_path: Path, cwd: Path, command_tail: cabc.Sequence[str]
) -> subprocess.Popen[bytes]:
    """Start the launcher around ``command_tail`` with isolated paths.

    Returns
    -------
    subprocess.Popen[bytes]
        The running launcher process.
    """
    # The caller drives the launcher's lifetime across barriers, so its
    # constructor cannot be wrapped in a ``with`` block here.
    # pylint: disable-next=consider-using-with
    return subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        [sys.executable, "-c", LAUNCHER, "--", *command_tail],
        cwd=cwd,
        env=launcher_environment(tmp_path, cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )


def terminate_launcher(launcher: subprocess.Popen[bytes]) -> None:
    """Terminate a launcher's process group and reap it.

    The workload replaces the launcher, and anything it starts inherits its
    output pipes, so a timeout must end the whole group.
    """
    if launcher.poll() is None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(launcher.pid, signal.SIGTERM)
    try:
        launcher.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(launcher.pid, signal.SIGKILL)
        launcher.communicate()


class SharedProbeDeleter:
    """Probe the tree's availability while the sweep deletes it."""

    def __init__(self, registry: LeaseRegistry) -> None:
        """Bind the registry observed during the deletion.

        Parameters
        ----------
        registry : LeaseRegistry
            Registry the sweep holds its exclusive lease in.
        """
        self.registry = registry
        self.observed: list[LeaseStatus] = []
        self.deleted: list[Path] = []

    def __call__(self, directory: Path, /) -> bool:
        """Record whether a build could start, then remove the directory.

        Returns
        -------
        bool
            Always ``True``.
        """
        status, lease = self.registry.acquire_shared(directory, wait=False)
        if lease is not None:
            lease.release()
        self.observed.append(status)
        self.deleted.append(directory)
        shutil.rmtree(directory)
        return True
