"""When an unleased start may go ahead without a lock, and when it may not.

The rule: a lock is skipped only when no cleaner could be holding it. In every
other case the launcher waits or refuses. Each test drives the launcher past a
registry another release wrote, which sends it down the unleased path.
"""

import errno
import fcntl
import os
import sys
import typing as typ

import pytest
from cargo_resolution_support import make_workspace
from lease_arrangement import incompatible_registry
from test_lease_workflow_support import launcher_environment

from rust_cleanup import lease_launcher
from rust_cleanup.lease_identity import reclaim_unit
from rust_cleanup.lease_sidecar import digest

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.lease_registry import LeaseRegistry


class _Case(typ.NamedTuple):
    """A launcher pointed at a workspace and a registry it cannot use.

    Attributes
    ----------
    workspace : pathlib.Path
        Cargo workspace the launcher runs in.
    registry : LeaseRegistry
        Registry whose marker another release wrote.
    environment : dict[str, str]
        The launcher's environment, which a test may change.
    ran : pathlib.Path
        File the workload writes when it starts.
    journal : pathlib.Path
        Journal for unleased runs.
    """

    workspace: Path
    registry: LeaseRegistry
    environment: dict[str, str]
    ran: Path
    journal: Path

    def run(self, *extra: str, options: tuple[str, ...] = ("--no-wait",)) -> int:
        """Run the launcher in this process around a recording workload.

        The workload is named ``cargo`` words when ``extra`` is given, so the
        launcher resolves them, and really runs a marker writer otherwise.

        Returns
        -------
        int
            The launcher's status.
        """
        write = f"from pathlib import Path; Path({str(self.ran)!r}).touch()"
        workload = [sys.executable, "-c", write]
        if extra:
            program = self.workspace.parent / "bin" / "cargo"
            program.parent.mkdir(exist_ok=True)
            program.write_text(f"#!{sys.executable}\n{write}\n", encoding="utf-8")
            program.chmod(0o755)
            workload = [str(program), *extra]
        return lease_launcher.main([
            *options,
            "--unleased-on-refusal",
            str(self.journal),
            "--",
            *workload,
        ])

    def lock_file(self, target: Path) -> Path:
        """Return the lock file that covers ``target``.

        Returns
        -------
        pathlib.Path
            The entry in the registry directory.
        """
        return self.registry.directory / f"{digest(reclaim_unit(target))}.lock"


@pytest.fixture
def case(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Case:
    """Point this process at an isolated workspace and foreign registry.

    Returns
    -------
    _Case
        The arrangement, now the current directory and environment.
    """
    workspace = make_workspace(tmp_path / "ws")
    environment = launcher_environment(tmp_path, workspace)
    del environment["CARGO_TARGET_DIR"]
    monkeypatch.chdir(workspace)
    monkeypatch.setattr(os, "environ", environment)
    return _Case(
        workspace,
        incompatible_registry(tmp_path),
        environment,
        tmp_path / "ran",
        tmp_path / "unleased.log",
    )


class _Cleaner(typ.NamedTuple):
    """An exclusive holder, as a cleaner of another release would be."""

    descriptor: int

    def release(self) -> None:
        """Drop the lock."""
        os.close(self.descriptor)


def _hold(case: _Case, target: Path) -> _Cleaner:
    """Take the exclusive lock on ``target``'s entry without the registry.

    Returns
    -------
    _Cleaner
        The holder, which the caller must release.
    """
    descriptor = os.open(case.lock_file(target), os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(descriptor, fcntl.LOCK_EX)
    return _Cleaner(descriptor)


def _fail_lock_opens(monkeypatch: pytest.MonkeyPatch, number: int) -> None:
    """Make every writable open of a lock file fail with ``number``."""
    real = os.open

    def opening(path: str, flags: int, *rest: int, **keywords: int) -> int:
        """Fail for a writable open of a lock file.

        Returns
        -------
        int
            The real descriptor for anything else.

        Raises
        ------
        OSError
            For the lock file.
        """
        if str(path).endswith(".lock") and flags & os.O_RDWR:
            raise OSError(number, os.strerror(number))
        return real(path, flags, *rest, **keywords)

    monkeypatch.setattr(os, "open", opening)


def _assert_refused(case: _Case, status: int) -> None:
    """Check that nothing started and nothing was journalled."""
    assert status == lease_launcher.EXIT_REFUSED, f"the launcher returned {status}"
    assert not case.ran.exists(), "the workload started"
    assert not case.journal.exists(), "a refused start was journalled"


def _assert_ran(case: _Case, status: int) -> None:
    """Check that the workload started."""
    assert status == 0, f"the launcher returned {status}"
    assert case.ran.exists(), "the workload did not start"


@pytest.mark.parametrize("number", [errno.EMFILE, errno.ENFILE, errno.EIO])
def test_a_lock_file_that_may_be_held_but_will_not_open_refuses(
    case: _Case, monkeypatch: pytest.MonkeyPatch, number: int
) -> None:
    """A per-process or unexplained failure says nothing about a cleaner."""
    _fail_lock_opens(monkeypatch, number)

    _assert_refused(case, case.run())


@pytest.mark.parametrize(
    "number", [errno.ENOSPC, errno.EDQUOT, errno.EROFS, errno.EACCES]
)
def test_a_lock_file_that_cannot_exist_is_skipped_and_said_so(
    case: _Case,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    number: int,
) -> None:
    """Nothing can hold a file that is not there and cannot be made."""
    _fail_lock_opens(monkeypatch, number)

    _assert_ran(case, case.run())
    assert "no lock taken" in capfd.readouterr().err, "the skip was silent"


@pytest.mark.parametrize("number", [errno.EROFS, errno.EACCES])
def test_an_existing_lock_file_is_still_honoured_when_it_is_not_writable(
    case: _Case, monkeypatch: pytest.MonkeyPatch, number: int
) -> None:
    """A cleaner outside a read-only view of the registry may hold it."""
    cleaner = _hold(case, case.workspace / "target")
    with monkeypatch.context() as broken:
        _fail_lock_opens(broken, number)
        try:
            status = case.run()
        finally:
            cleaner.release()

    _assert_refused(case, status)


@pytest.mark.parametrize("entry", ["symlink", "directory", "fifo"])
def test_an_unsafe_lock_entry_is_skipped(case: _Case, entry: str) -> None:
    """The cleaner refuses the same entry, so it cannot hold it."""
    lock = case.lock_file(case.workspace / "target")
    match entry:
        case "symlink":
            lock.symlink_to(case.workspace / "elsewhere")
        case "directory":
            lock.mkdir()
        case _:
            os.mkfifo(lock)

    _assert_ran(case, case.run())


@pytest.mark.parametrize(
    "number", [errno.ENOLCK, errno.EIO, errno.ENOSYS, errno.EOPNOTSUPP]
)
def test_a_failing_flock_refuses_while_a_cleaner_holds_the_lock(
    case: _Case,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    number: int,
) -> None:
    """A seccomp filter can fail this process's ``flock`` and not a cleaner's."""

    def failing(*_arguments: object) -> typ.NoReturn:
        """Fail the lock.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(number, os.strerror(number))

    cleaner = _hold(case, case.workspace / "target")
    with monkeypatch.context() as broken:
        broken.setattr(fcntl, "flock", failing)
        try:
            status = case.run()
        finally:
            cleaner.release()

    _assert_refused(case, status)
    assert "cannot lock" in capfd.readouterr().err, "the refusal gave no reason"


def test_a_registry_that_cannot_be_opened_for_want_of_descriptors_refuses(
    case: _Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The directory exists, so a cleaner may hold locks inside it."""
    real = os.open

    def opening(path: str, flags: int, *rest: int, **keywords: int) -> int:
        """Fail to open the registry directory.

        Returns
        -------
        int
            The real descriptor for anything else.

        Raises
        ------
        OSError
            For the registry.
        """
        if str(path) == str(case.registry.directory):
            raise OSError(errno.EMFILE, "too many open files")
        return real(path, flags, *rest, **keywords)

    monkeypatch.setattr(os, "open", opening)

    _assert_refused(case, case.run())


@pytest.mark.parametrize(
    "words",
    [
        ("build", "--config", "build.jobs=1"),
        ("build", "--config=build.jobs=1", "--target-dir", "named"),
        ("build", "--config", "a=b", "--build-dir=scratch"),
    ],
    ids=["workspace-default", "target-dir", "build-dir"],
)
def test_a_config_override_does_not_unlock_the_directories_that_are_named(
    case: _Case, words: tuple[str, ...]
) -> None:
    """``--config`` hides only what it redirects itself."""
    held = {"named": "named", "scratch": "scratch"}
    name = words[-1].removeprefix("--build-dir=")
    cleaner = _hold(case, case.workspace / held.get(name, "target"))
    try:
        status = case.run(*words)
    finally:
        cleaner.release()

    _assert_refused(case, status)


def test_a_config_override_still_locks_the_environments_directory(
    case: _Case, tmp_path: Path
) -> None:
    """The environment names a tree whether or not ``--config`` is present."""
    (case.workspace / "Cargo.toml").unlink()
    case.environment["CARGO_TARGET_DIR"] = str(tmp_path / "shared-target")
    cleaner = _hold(case, tmp_path / "shared-target")
    try:
        status = case.run("build", "--config", "a=b")
    finally:
        cleaner.release()

    _assert_refused(case, status)


def _redirect_on_each_lock(
    case: _Case, monkeypatch: pytest.MonkeyPatch, directories: list[str]
) -> None:
    """Change the configured target directory every time a lock is taken."""
    real = fcntl.flock
    config = case.workspace / ".cargo"
    config.mkdir()

    def locking(descriptor: int, operation: int) -> None:
        """Move Cargo's output, then lock."""
        if operation & fcntl.LOCK_SH and directories:
            (config / "config.toml").write_text(
                f'[build]\ntarget-dir = "{directories.pop(0)}"\n', encoding="utf-8"
            )
        real(descriptor, operation)

    monkeypatch.setattr(fcntl, "flock", locking)


def test_a_directory_that_appears_during_the_wait_is_locked_too(
    case: _Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tree the settings moved to, and a cleaner holds, stops the start."""
    cleaner = _hold(case, case.workspace / "moved")
    _redirect_on_each_lock(case, monkeypatch, ["moved"])
    try:
        status = case.run("build")
    finally:
        cleaner.release()

    _assert_refused(case, status)


def test_output_settings_that_never_settle_refuse(
    case: _Case, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """The re-resolution is bounded."""
    _redirect_on_each_lock(
        case, monkeypatch, [f"moved-{index}" for index in range(500)]
    )

    _assert_refused(case, case.run("build"))
    assert "would not settle" in capfd.readouterr().err, "the reason was not given"


def test_a_partly_written_journal_line_is_reported(
    case: _Case,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """A truncated record is not a record."""
    real = os.write

    def short(descriptor: int, line: bytes) -> int:
        """Write only the start of a journal line.

        Returns
        -------
        int
            The number of bytes written.
        """
        return real(descriptor, line[:10] if b"kind=refused" in line else line)

    monkeypatch.setattr(os, "write", short)

    status = case.run()

    assert status == 0, "a journal failure stopped the workload"
    assert "could not record this run" in capfd.readouterr().err, "not reported"
