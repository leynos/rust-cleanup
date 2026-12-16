"""Run the real launcher with a caller-owned refusal pipe.

The refusal contract is observable only from outside the process: the line a
caller reads from its pipe, the exit status, and whether the workload started.
These helpers start the installed console script (or an injected ``main``)
with a fresh pipe whose reader the test owns, close the parent's copy of the
writer, and read to end of file under bounded waits.
"""

import contextlib
import dataclasses
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - it starts the launcher under test.
import sys
import typing as typ
from pathlib import Path

from test_lease_workflow_support import launcher_environment

from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.lease_launcher import _Execution

LAUNCH_TIMEOUT = 60.0
# Replaced by the pipe writer's number, which a test cannot know beforehand.
FD_PLACEHOLDER = "{refusal_fd}"
READ_CHUNK = 256


class LauncherRun(typ.NamedTuple):
    """The externally visible result of one launcher process.

    Attributes
    ----------
    status : int
        The launcher's exit status.
    pipe : bytes
        Everything the launcher wrote to the refusal pipe before end of file.
    stderr : str
        The launcher's decoded standard error.
    """

    status: int
    pipe: bytes
    stderr: str


def console_script() -> list[str]:
    """Return the installed ``rust-cleanup-lease`` command.

    Returns
    -------
    list[str]
        The console script beside the running interpreter, or the PATH entry.

    Raises
    ------
    FileNotFoundError
        If the console script is not installed.
    """
    beside = Path(sys.executable).parent / "rust-cleanup-lease"
    found = str(beside) if beside.exists() else shutil.which("rust-cleanup-lease")
    if found is None:
        msg = "the rust-cleanup-lease console script is not installed"
        raise FileNotFoundError(msg)
    return [found]


def state_registry(tmp_path: Path) -> Path:
    """Return the registry directory the isolated environment selects.

    Returns
    -------
    pathlib.Path
        The default registry location below the isolated state home.
    """
    return tmp_path / "state" / "rust-cleanup" / "leases"


def make_workspace(tmp_path: Path) -> Path:
    """Create a manifest-bearing workspace and return its root.

    Returns
    -------
    pathlib.Path
        The workspace root.
    """
    root = tmp_path / "ws"
    root.mkdir()
    (root / "Cargo.toml").write_text("[workspace]\nmembers = []\n", encoding="utf-8")
    return root


def fake_cargo(tmp_path: Path) -> tuple[Path, Path]:
    """Create an executable ``cargo`` that records that it started.

    Returns
    -------
    tuple[pathlib.Path, pathlib.Path]
        The executable and the sentinel it creates when started.
    """
    sentinel = tmp_path / "workload-started"
    executable = tmp_path / "bin" / "cargo"
    executable.parent.mkdir(exist_ok=True)
    executable.write_text(f'#!/bin/sh\ntouch "{sentinel}"\n', encoding="utf-8")
    executable.chmod(0o700)
    return executable, sentinel


@dataclasses.dataclass(frozen=True, slots=True)
class Launch:
    """Everything needed to start one launcher process.

    Attributes
    ----------
    arguments : collections.abc.Sequence[str]
        Launcher arguments after ``--refusal-fd``, usually ending in a workload.
    cwd : pathlib.Path
        Working directory of the launcher.
    environment : collections.abc.Mapping[str, str]
        Environment of the launcher.
    program : collections.abc.Sequence[str] | None
        Command that starts the launcher, or ``None`` for the console script.
    extra_fds : collections.abc.Sequence[int]
        Further descriptors the launcher inherits.
    reader_open : bool
        Whether the caller keeps the read end open; ``False`` simulates a
        caller that has gone away.
    option : bool
        Whether to pass ``--refusal-fd`` at all.
    """

    arguments: cabc.Sequence[str]
    cwd: Path
    environment: cabc.Mapping[str, str]
    program: cabc.Sequence[str] | None = None
    extra_fds: cabc.Sequence[int] = ()
    reader_open: bool = True
    option: bool = True


def run_with_refusal_pipe(launch: Launch) -> LauncherRun:
    """Run the launcher with a fresh refusal pipe and read it to end of file.

    Parameters
    ----------
    launch : Launch
        The process to start.

    Returns
    -------
    LauncherRun
        The status, pipe contents, and standard error.
    """
    reader, writer = os.pipe()
    command = [
        *(launch.program or console_script()),
        *(("--refusal-fd", str(writer)) if launch.option else ()),
        *(
            argument.replace(FD_PLACEHOLDER, str(writer))
            for argument in launch.arguments
        ),
    ]
    if not launch.reader_open:
        os.close(reader)
    try:
        completed = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv under test.
            command,
            cwd=launch.cwd,
            env=dict(launch.environment),
            pass_fds=(writer, *launch.extra_fds),
            capture_output=True,
            timeout=LAUNCH_TIMEOUT,
            check=False,
        )
    finally:
        # The parent's writer must close before reading to end of file.
        os.close(writer)
        text = drain(reader) if launch.reader_open else b""
    return LauncherRun(completed.returncode, text, completed.stderr.decode())


def drain(reader: int) -> bytes:
    """Read ``reader`` to end of file and close it.

    Returns
    -------
    bytes
        Everything written to the pipe.
    """
    chunks: list[bytes] = []
    try:
        while chunk := os.read(reader, READ_CHUNK):
            chunks.append(chunk)
    finally:
        os.close(reader)
    return b"".join(chunks)


# A child that runs the production ``main`` with one fault placed at the real
# operation that fails. After ``main`` returns it proves the shared leases were
# released by taking an exclusive lease on the workspace target, so a leaked
# descriptor shows up as status 99 instead of the refusal status.
FAULTY_LAUNCHER = """
import os, sys
from pathlib import Path
from rust_cleanup.lease_launcher import main
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

fault = os.environ["REFUSAL_FAULT"]
real_set_inheritable = os.set_inheritable
real_acquire = LeaseRegistry.acquire_shared
acquired = []

def acquire_then_reconfigure(self, unit, *, wait=True):
    result = real_acquire(self, unit, wait=wait)
    if not acquired:
        config = Path.cwd() / ".cargo"
        config.mkdir(exist_ok=True)
        (config / "config.toml").write_text(
            '[build]\\ntarget-dir = "changed"\\n', encoding="utf-8"
        )
    acquired.append(unit)
    return result

def refuse_everything(*_arguments, **_keywords):
    raise OSError(9, "not inheritable")

def refuse_inherited_only(descriptor, inheritable=True):
    if descriptor == int(os.environ["RUST_CLEANUP_LEASE_FDS"]):
        raise OSError(9, "not inheritable")
    real_set_inheritable(descriptor, inheritable)

if fault == "reconfigure":
    LeaseRegistry.acquire_shared = acquire_then_reconfigure
elif fault == "new-descriptor":
    os.set_inheritable = refuse_everything
elif fault == "inherited-descriptor":
    os.set_inheritable = refuse_inherited_only
status = main(sys.argv[1:])
os.set_inheritable = real_set_inheritable
LeaseRegistry.acquire_shared = real_acquire
probe, lease = LeaseRegistry().try_exclusive(Path.cwd() / "target")
if probe is not LeaseStatus.ACQUIRED:
    status = 99
raise SystemExit(status)
"""


def faulty_program() -> list[str]:
    """Return the command that runs :data:`FAULTY_LAUNCHER`.

    Returns
    -------
    list[str]
        The interpreter and its inline script.
    """
    return [sys.executable, "-c", FAULTY_LAUNCHER]


class Bench:
    """An isolated workspace, fake Cargo, and environment for launcher runs.

    Attributes
    ----------
    root : pathlib.Path
        The test's temporary directory.
    workspace : pathlib.Path
        Manifest-bearing workspace used as the launcher's working directory.
    sentinel : pathlib.Path
        File the fake Cargo creates when the workload starts.
    environment : dict[str, str]
        Launcher environment with isolated paths and the fake Cargo on PATH.
    """

    def __init__(self, root: Path) -> None:
        """Create the workspace, fake Cargo, and isolated environment.

        Parameters
        ----------
        root : pathlib.Path
            The test's temporary directory.
        """
        self.root = root
        self.workspace = make_workspace(root)
        cargo, self.sentinel = fake_cargo(root)
        self.environment = launcher_environment(root, self.workspace)
        self.environment.pop("RUST_CLEANUP_LEASE_FDS", None)
        self.environment["PATH"] = os.pathsep.join((
            str(cargo.parent),
            self.environment["PATH"],
        ))

    def run(self, arguments: cabc.Sequence[str], /, **overrides: object) -> LauncherRun:
        """Run the launcher with a fresh refusal pipe.

        Parameters
        ----------
        arguments : collections.abc.Sequence[str]
            Launcher arguments after ``--refusal-fd``.
        **overrides : object
            :class:`Launch` fields that replace the bench defaults.

        Returns
        -------
        LauncherRun
            The status, pipe contents, and standard error.
        """
        launch = Launch(arguments, self.workspace, self.environment)
        return run_with_refusal_pipe(dataclasses.replace(launch, **overrides))

    @property
    def workload_started(self) -> bool:
        """Whether the fake Cargo has run.

        Returns
        -------
        bool
            Whether the workload's sentinel exists.
        """
        return self.sentinel.exists()

    def with_variables(self, **variables: str) -> dict[str, str]:
        """Return the environment extended with ``variables``.

        Returns
        -------
        dict[str, str]
            A copy of the launcher environment.
        """
        return {**self.environment, **variables}


@contextlib.contextmanager
def exclusive_holder(bench: Bench) -> cabc.Iterator[None]:
    """Hold a real exclusive lease on the workspace target.

    Parameters
    ----------
    bench : Bench
        The bench whose target is held.

    Yields
    ------
    None
        While another process owns the tree.

    Raises
    ------
    RuntimeError
        If the fixture cannot take the lease.
    """
    registry = LeaseRegistry(state_registry(bench.root))
    status, lease = registry.try_exclusive(bench.workspace / "target")
    if status is not LeaseStatus.ACQUIRED or lease is None:
        msg = "the fixture could not lease the tree"
        raise RuntimeError(msg)
    try:
        yield
    finally:
        lease.release()


def hand_off_only(tmp_path: Path, registry: LeaseRegistry) -> _Execution:
    """Return an invocation whose only step under test is the lease hand-off.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Directory used as the invocation's working directory.
    registry : rust_cleanup.lease_registry.LeaseRegistry
        Registry the invocation names.

    Returns
    -------
    rust_cleanup.lease_launcher._Execution
        A trivial command with an empty environment and no reporting pipe.
    """
    from rust_cleanup.lease_launcher import _Execution

    return _Execution(
        command=["true"],
        units=(),
        cwd=tmp_path,
        environment={},
        registry=registry,
        channel=None,
    )
