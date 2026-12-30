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
import typing as typ
from pathlib import Path

import pytest
from test_lease_workflow import _decisions, _workflow_fixture
from test_lease_workflow_support import SweepOptions, run_sweep

from rust_cleanup.custody_environment import KERNEL
from rust_cleanup.custody_fences import _fence
from rust_cleanup.custody_policy import ScopePopulation
from rust_cleanup.custody_scope import read_population
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from test_lease_workflow import _WorkflowFixture

    from rust_cleanup.lease_registry import LeaseRegistry

# Bound the wait so a broken test cannot leave a writer behind.
_WRITER = """
import os
import time
from pathlib import Path

output = Path(os.environ["CARGO_TARGET_DIR"]) / "build.o"
if output != Path.cwd() / "target/build.o":
    raise SystemExit("unexpected target")
with output.open("r+b") as stream:
    original = os.fstat(stream.fileno())
    stream.write(b"contained-writer")
    stream.flush()
    os.utime(stream.fileno(), ns=(original.st_atime_ns, original.st_mtime_ns))
Path("pid").write_text(str(os.getpid()), encoding="ascii")
Path("pid").rename("writer")
for _ in range(1500):
    if Path("release").exists():
        with output.open("rb") as stream:
            if not os.path.samestat(original, os.fstat(stream.fileno())):
                raise SystemExit("output replaced")
            if stream.read() != b"contained-writer":
                raise SystemExit("output changed")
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

    pair = _workflow_fixture(tmp_path)
    project = pair.leased
    original = (project / "target/build.o").stat()
    with contextlib.closing(companion.Harness(1)) as harness:
        harness.start()
        environment = {
            **harness.env,
            "XDG_STATE_HOME": str(tmp_path / "state"),
            "CARGO_TARGET_DIR": str(project / "target"),
        }
        with subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - verified fixture argv.
            _writer_command(harness.adapter), cwd=project, env=environment
        ) as child:
            assert companion.wait_for((project / "writer").exists), (
                "writer starts after arm"
            )
            with _barrier(project) as (descriptor, events):
                links = _check_fence(pair.registry, project, has_lock=True)
                if lose_owners:
                    _kill_verified_custodian(child.pid, project, events)
                    harness.kill_supervisor()
                    assert child.wait(timeout=20) != 0, (
                        "lost supervisor refuses adapter"
                    )
                    assert (
                        _check_fence(pair.registry, project, has_lock=False) == links
                    ), "fence identities changed after owner loss"
                _sweep_pair(pair, original)
                _release_and_observe_exit(project, descriptor)
                if lose_owners:
                    assert companion.wait_for(
                        lambda: read_population(events) is ScopePopulation.EMPTY
                    ), "the original writer scope must be empty"
                    _recover_links(pair, original, links)
                else:
                    assert child.wait(timeout=20) == 0, (
                        "workload status survives the handoff"
                    )
        assert companion.wait_for(
            lambda: pair.registry.inspect(project / "target") is LeaseStatus.ACQUIRED
        ), "empty scope releases custody"
        _sweep_recovered(pair)
    assert not harness.runtime.exists(), "the isolated runtime has been removed"
    assert not harness.work.exists(), "the private work directory has been removed"
    assert not list(pair.registry.directory.glob("*.pending")), (
        "no pending fence remains"
    )


@contextlib.contextmanager
def _barrier(project: Path) -> cabc.Generator[tuple[int, int]]:
    """Keep the original writer and its populated scope identifiable.

    Yields
    ------
    tuple[int, int]
        Process and cgroup events descriptors retained across owner loss.
    """
    writer = int((project / "writer").read_text(encoding="ascii"))
    descriptor = os.pidfd_open(writer)
    try:
        membership = Path(f"/proc/{writer}/cgroup").read_text(encoding="utf-8")
        (scope,) = (
            row[4:] for row in membership.splitlines() if row.startswith("0::/")
        )
        assert scope.endswith(".scope"), "expected a contained writer"
        events = Path("/sys/fs/cgroup") / scope / "cgroup.events"
        with events.open("rb") as stream:
            assert read_population(stream.fileno()) is ScopePopulation.POPULATED, (
                "writer must populate its scope"
            )
            yield descriptor, stream.fileno()
    finally:
        (project / "release").touch()
        os.close(descriptor)


def _sweep_pair(pair: _WorkflowFixture, original: os.stat_result) -> None:
    """Show that only the actual fence explains the writer's survival."""
    target = pair.leased / "target"
    output = target / "build.o"
    other = pair.control / "target"
    options = SweepOptions(pair.registry.directory, pair.state_path)
    assert output.read_bytes() == b"contained-writer", "no target write"
    assert (
        original.st_mtime_ns
        == output.stat().st_mtime_ns
        == (other / "build.o").stat().st_mtime_ns
    ), "unequal activity"
    outcome = run_sweep(pair.leased.parent, options)
    assert tuple(outcome) == (2, 1), "expected only the unleased control to go"
    assert outcome.protection_reasons == {"lease-custody-pending": 1}, "wrong veto"
    assert not other.exists(), "unleased control survived"
    assert os.path.samestat(original, output.stat()), "replaced output"
    assert output.read_bytes() == b"contained-writer", "changed writer output"
    decisions = _decisions(pair.state_path)
    assert (str(target), "lease-custody-pending") in decisions, "missing fence receipt"
    assert (str(other), "deleted") in decisions, "missing control deletion receipt"


def _sweep_recovered(pair: _WorkflowFixture) -> None:
    """Reclaim the unfenced target through the same sweep."""
    target = pair.leased / "target"
    _, held = pair.registry.try_exclusive(target)
    assert held is not None, "cleaner can reclaim after completion"
    held.release()
    options = SweepOptions(pair.registry.directory, pair.state_path)
    outcome = run_sweep(pair.leased.parent, options)
    assert tuple(outcome) == (1, 1), "unexpected recovery counts"
    assert not target.exists(), "recovered target survived"
    assert (str(target), "deleted") in _decisions(pair.state_path), (
        "missing recovery deletion receipt"
    )


def _recover_links(
    pair: _WorkflowFixture,
    output_info: os.stat_result,
    links: dict[Path, os.stat_result],
) -> None:
    """Recover only the fixture's known links to the original lock inodes."""
    assert _check_fence(pair.registry, pair.leased, has_lock=False) == links, (
        "lost original fence"
    )
    outcome = run_sweep(
        pair.leased.parent, SweepOptions(pair.registry.directory, pair.state_path)
    )
    assert tuple(outcome) == (1, 0), "fence must preserve the only remaining target"
    assert outcome.protection_reasons == {"lease-custody-pending": 1}, (
        "wrong veto after exit"
    )
    output = pair.leased / "target/build.o"
    assert os.path.samestat(output_info, output.lstat()), "replaced output after exit"
    assert output.read_bytes() == b"contained-writer", "changed output after exit"
    for path, original in links.items():
        lock = path.with_suffix("").with_suffix(".lock")
        assert os.path.samestat(original, path.lstat()), "replaced pending link"
        assert os.path.samestat(original, lock.lstat()), "unmatched pending link"
    for path in links:
        path.unlink()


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


def _check_fence(
    registry: LeaseRegistry, project: Path, *, has_lock: bool
) -> dict[Path, os.stat_result]:
    """Check the persistent refusal independently of the kernel locks.

    Returns
    -------
    dict[Path, os.stat_result]
        The private pending links and identities observed at the barrier.
    """
    links = {path: path.lstat() for path in registry.directory.glob("*.pending")}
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
    return links


def _release_and_observe_exit(project: Path, descriptor: int) -> None:
    """Release a still-live writer and observe process exit before recovery."""
    poll = select.poll()
    poll.register(descriptor, select.POLLIN)
    assert not poll.poll(0), "writer must still be alive during the lease checks"
    (project / "release").touch()
    assert poll.poll(5000), "the original writer must exit before removing links"
    assert (project / "finished").exists(), "writer completed after release"


def _kill_verified_custodian(adapter: int, project: Path, events: int) -> None:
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
            os.path.samestat(os.fstat(events), entry.stat())
            for entry in (proc / "fd").iterdir()
        ), "custodian has the original scope"
        signal.pidfd_send_signal(descriptor, signal.SIGKILL)
    finally:
        os.close(descriptor)


def test_unheld_fence_requires_another_sweep_before_recovery(tmp_path: Path) -> None:
    """Require a fresh fence receipt after the lock drops, before manual recovery."""
    pair = _workflow_fixture(tmp_path)
    output = pair.leased / "target/build.o"
    original = output.stat()
    output.write_bytes(b"contained-writer")
    os.utime(output, ns=(original.st_atime_ns, original.st_mtime_ns))
    status, held = pair.registry.acquire_shared(output.parent, wait=False)
    assert status is LeaseStatus.ACQUIRED, "shared acquisition refused"
    assert held is not None, "missing shared lease"
    with held:
        _fence(
            pair.registry.directory, held.descriptors, KERNEL, lambda _category: None
        )
        links = _check_fence(pair.registry, pair.leased, has_lock=True)
        _sweep_pair(pair, original)
    # A distinct receipt directory rules out reusing the earlier observation.
    after = pair._replace(state_path=tmp_path / "after/state.json")
    _recover_links(after, original, links)
    assert _decisions(after.state_path) == {
        (str(output.parent), "lease-custody-pending")
    }, "missing independent sweep"
    _sweep_recovered(pair)
