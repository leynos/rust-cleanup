"""Real-process contracts for the launcher's refusal classes.

Each case starts an actual ``rust-cleanup-lease`` process with a marker pipe
and asserts that the class it names matches the fault arranged. A control case
runs a workload that exits 2 under a healthy launcher and asserts the pipe
stays empty, which is the distinction a wrapper depends on.
"""

import contextlib
import subprocess  # ruff: ignore[suspicious-subprocess-import] - it runs the launcher under test.
import sys
import typing as typ
from pathlib import Path

import pytest
from cargo_resolution_support import make_workspace
from lease_arrangement import (
    exclusive_tree,
    hold_exclusive,
    incompatible_registry,
)
from refusal_support import (
    LAUNCHER_TIMEOUT,
    WORKLOAD_EXIT_2,
    MarkerPipe,
    marker_text,
    observed,
)
from test_lease_workflow_support import LAUNCHER, launcher_environment, wait_for

from rust_cleanup.lease_identity import reclaim_unit
from rust_cleanup.lease_launcher import EXIT_REFUSED
from rust_cleanup.lease_refusal import RefusalClass
from rust_cleanup.lease_registry import LOCK_SUFFIX, LeaseRegistry
from rust_cleanup.lease_sidecar import digest

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_SUCCESS = ["--", sys.executable, "-c", "pass"]
_UNRESOLVABLE = ["--", "cargo", "build", "--config", "build.target-dir=elsewhere"]


class _Marker(typ.NamedTuple):
    """The launcher's outcome and the marker it wrote.

    Attributes
    ----------
    status : int
        The launcher's exit status.
    text : str
        Everything the launcher wrote to the marker descriptor.
    """

    status: int
    text: str


class _Launch(typ.NamedTuple):
    """Everything one real launcher run needs beside its arguments.

    Attributes
    ----------
    cwd : pathlib.Path
        Working directory the launcher resolves Cargo from.
    environment : dict[str, str]
        Isolated environment the launcher inherits.
    pipe : refusal_support.MarkerPipe
        Pipe whose write end the launcher names a refusal on.
    """

    cwd: Path
    environment: dict[str, str]
    pipe: MarkerPipe


def _launch(tmp_path: Path, pipe: MarkerPipe) -> _Launch:
    """Return the isolated launch settings for a real launcher process.

    Returns
    -------
    _Launch
        The workspace, its isolated environment, and the marker pipe.
    """
    workspace = make_workspace(tmp_path / "ws")
    return _Launch(
        cwd=workspace,
        environment=launcher_environment(tmp_path, workspace),
        pipe=pipe,
    )


def _command(
    pipe: MarkerPipe, arguments: cabc.Sequence[str], *, prelude: str = ""
) -> list[str]:
    """Return a launcher invocation with the marker option first.

    Returns
    -------
    list[str]
        Interpreter, optional prelude, entry point, marker, and arguments.
    """
    script = f"{prelude}\n{LAUNCHER}\n"
    return [
        sys.executable,
        "-c",
        script,
        "--refusal-fd",
        str(pipe.write_end),
        *arguments,
    ]


def _start(
    launch: _Launch, arguments: cabc.Sequence[str] = _SUCCESS
) -> subprocess.Popen[bytes]:
    """Start a launcher process with the marker descriptor inherited.

    Returns
    -------
    subprocess.Popen[bytes]
        The running launcher, whose pipes the caller must drain.
    """
    return subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        _command(launch.pipe, arguments),
        cwd=launch.cwd,
        env=launch.environment,
        pass_fds=(launch.pipe.write_end,),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _run(
    launch: _Launch, arguments: cabc.Sequence[str], *, prelude: str = ""
) -> _Marker:
    """Run one launcher to completion and collect its marker.

    Returns
    -------
    _Marker
        The launcher's status and marker text.
    """
    with subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        _command(launch.pipe, arguments, prelude=prelude),
        cwd=launch.cwd,
        env=launch.environment,
        pass_fds=(launch.pipe.write_end,),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as launcher:
        _out, _error = _finish(launcher)
    return _Marker(launcher.returncode or 0, observed(launch.pipe, 128))


def _assert_named(result: _Marker, refusal: RefusalClass) -> None:
    """Assert one refusal status and exactly the expected marker line."""
    assert result.status == EXIT_REFUSED, "the real launcher did not refuse"
    assert result.text == marker_text(refusal), (
        "the real launcher named the wrong refusal class"
    )


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(_UNRESOLVABLE, id="config-override"),
        pytest.param([], id="no-workload"),
    ],
)
def test_the_real_launcher_names_an_unresolved_refusal(
    tmp_path: Path, marker_pipe: MarkerPipe, arguments: list[str]
) -> None:
    """Every pre-lease resolution failure names ``unresolved``."""
    _assert_named(
        _run(_launch(tmp_path, marker_pipe), arguments),
        RefusalClass.UNRESOLVED,
    )


def test_the_real_launcher_names_a_registry_refusal(
    tmp_path: Path, marker_pipe: MarkerPipe
) -> None:
    """An incompatible registry is refused as ``registry-unavailable``."""
    incompatible_registry(tmp_path)

    result = _run(_launch(tmp_path, marker_pipe), _SUCCESS)

    _assert_named(result, RefusalClass.REGISTRY_UNAVAILABLE)


def test_the_real_launcher_names_a_busy_refusal(
    tmp_path: Path, marker_pipe: MarkerPipe
) -> None:
    """A held exclusive lease makes ``--no-wait`` report ``busy``."""
    launch = _launch(tmp_path, marker_pipe)
    registry = LeaseRegistry(tmp_path / "state" / "rust-cleanup" / "leases")
    with exclusive_tree(registry, launch.cwd / "target"):
        result = _run(launch, ["--no-wait", *_SUCCESS])

    _assert_named(result, RefusalClass.BUSY)


def test_the_real_launcher_names_an_environment_refusal(
    tmp_path: Path, marker_pipe: MarkerPipe
) -> None:
    """A workspace renamed during the lease wait is refused as changed.

    The launcher captures its working directory before it waits. Renaming that
    directory once the launcher has reached the blocked lease acquisition makes
    the post-acquisition re-check see a different directory, with no injected
    code in the launcher at all.
    """
    launch = _launch(tmp_path, marker_pipe)
    registry = LeaseRegistry(tmp_path / "state" / "rust-cleanup" / "leases")
    lease = hold_exclusive(registry, launch.cwd / "target")
    launcher = _start(launch)
    try:
        _wait_until_blocked(registry, launch.cwd / "target")
        launch.cwd.rename(tmp_path / "ws-moved")
        lease.release()
        _out, error = _finish(launcher)
    finally:
        lease.release()
        _terminate(launcher)

    assert b"working directory changed" in error, error.decode()
    _assert_named(
        _Marker(launcher.returncode or 0, observed(launch.pipe, 128)),
        RefusalClass.ENVIRONMENT_CHANGED,
    )


def _wait_until_blocked(registry: LeaseRegistry, target: Path) -> None:
    """Wait until the launcher is queued behind the held exclusive lease.

    The kernel lists a blocked ``flock`` request in ``/proc/locks`` with a
    ``->`` prefix. Seeing the unit's lock inode there proves the launcher has
    already captured its working directory and is now waiting, which a fixed
    pause cannot guarantee.
    """
    wait_for(
        lambda: _has_blocked_waiter(registry, target),
        "the launcher never blocked on the held lease",
    )


def _has_blocked_waiter(registry: LeaseRegistry, target: Path) -> bool:
    """Report whether a blocked ``flock`` request names ``target``'s unit.

    A waiting request is listed with a ``->`` marker on the same line as the
    lock's inode, so that line is the launcher's own blocked request.

    Returns
    -------
    bool
        Whether ``/proc/locks`` lists a waiting request for the unit's lock.
    """
    lock = registry.directory / f"{digest(reclaim_unit(target))}{LOCK_SUFFIX}"
    try:
        identity = str(lock.stat().st_ino)
        table = Path("/proc/locks").read_text(encoding="ascii", errors="replace")
    except OSError:
        return False
    return any("->" in line and identity in line for line in table.splitlines())


def _finish(launcher: subprocess.Popen[bytes]) -> tuple[bytes, bytes]:
    """Wait for a launcher within the timeout, terminating it if it overruns.

    Returns
    -------
    tuple[bytes, bytes]
        The launcher's collected standard output and standard error.

    Raises
    ------
    AssertionError
        If the launcher does not finish within the timeout.
    """
    try:
        return launcher.communicate(timeout=LAUNCHER_TIMEOUT)
    except subprocess.TimeoutExpired as error:
        _terminate(launcher)
        msg = "the launcher did not finish after its lease was released"
        raise AssertionError(msg) from error


def _terminate(launcher: subprocess.Popen[bytes]) -> None:
    """Kill and reap a launcher so no case leaves a child behind."""
    if launcher.poll() is None:
        launcher.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        launcher.communicate(timeout=5)


def test_the_real_launcher_names_a_hand_off_refusal(
    tmp_path: Path, marker_pipe: MarkerPipe
) -> None:
    """A descriptor that cannot be made inheritable names ``descriptor-handoff``.

    A healthy kernel never refuses ``set_inheritable`` on a lease descriptor,
    so the fault is injected ahead of the entry point; resolution, acquisition,
    the hand-off check, and the marker all remain the real code.
    """
    prelude = (
        "import errno, os\n"
        "def refuse(*_arguments, **_keywords):\n"
        "    raise OSError(errno.EBADF, 'not inheritable')\n"
        "os.set_inheritable = refuse\n"
    )

    result = _run(_launch(tmp_path, marker_pipe), _SUCCESS, prelude=prelude)

    _assert_named(result, RefusalClass.DESCRIPTOR_HANDOFF)


def test_a_workload_status_2_leaves_the_marker_pipe_empty(
    tmp_path: Path, marker_pipe: MarkerPipe
) -> None:
    """The same pipe stays empty when the workload itself exits 2."""
    result = _run(
        _launch(tmp_path, marker_pipe), ["--", sys.executable, "-c", WORKLOAD_EXIT_2]
    )

    assert result.status == 2, "the workload's own status was not propagated"
    assert not result.text, "a workload status was reported as a launcher refusal"


def test_the_real_launcher_does_not_leak_the_marker_descriptor(
    tmp_path: Path, marker_pipe: MarkerPipe
) -> None:
    """The workload inherits the leases, never the marker descriptor."""
    launch = _launch(tmp_path, marker_pipe)
    output = tmp_path / "child-descriptor"
    script = (
        "import os, sys\n"
        "from pathlib import Path\n"
        "try:\n"
        "    os.fstat(int(sys.argv[1]))\n"
        "except OSError:\n"
        "    Path(sys.argv[2]).write_text('closed')\n"
    )

    result = _run(
        launch,
        [
            "--",
            sys.executable,
            "-c",
            script,
            str(marker_pipe.write_end),
            str(output),
        ],
    )

    assert result.status == 0, "the workload did not run"
    assert output.read_text(encoding="utf-8") == "closed", (
        "the marker descriptor leaked into the workload"
    )


@pytest.mark.parametrize("value", ["not-a-number", "1", "0"])
def test_an_unusable_descriptor_stops_the_real_launcher(
    tmp_path: Path, value: str
) -> None:
    """A descriptor that cannot carry a marker is a usage error, not a run."""
    workspace = make_workspace(tmp_path / "ws")

    completed = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        [
            sys.executable,
            "-c",
            LAUNCHER,
            "--refusal-fd",
            value,
            "--",
            sys.executable,
            "-c",
            WORKLOAD_EXIT_2,
        ],
        cwd=workspace,
        env=launcher_environment(tmp_path, workspace),
        timeout=LAUNCHER_TIMEOUT,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == EXIT_REFUSED, "an unusable descriptor was run"
    assert b"argument --refusal-fd" in completed.stderr, (
        "the parser did not explain the rejected descriptor"
    )
