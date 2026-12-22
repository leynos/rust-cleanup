"""What the unleased path reports and holds: failures, reasons and locks."""

import datetime as dt
import errno
import os
import stat
import subprocess  # ruff: ignore[suspicious-subprocess-import] - it runs the launcher under test.
import sys
import typing as typ

import pytest
from cargo_resolution_support import make_workspace
from fault_support import open_descriptors
from lease_arrangement import exclusive_is_refused, incompatible_registry
from refusal_support import LAUNCHER_TIMEOUT
from test_lease_workflow_support import (
    LAUNCHER,
    launcher_environment,
    terminate_launcher,
    wait_for,
)

from rust_cleanup import lease_lock_targets
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_journal import record_unleased
from rust_cleanup.lease_launcher import main
from rust_cleanup.lease_lock_targets import Workload, lock_targets
from rust_cleanup.lease_marker import MARKER_NAME
from rust_cleanup.lease_refusal import RefusalClass
from rust_cleanup.lease_unleased_locks import hold_reachable_locks
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.lease_registry import LeaseRegistry

_OPTION = "--unleased-on-refusal"


def _launch(tmp_path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run the real launcher in a workspace with another release's registry.

    Returns
    -------
    subprocess.CompletedProcess[str]
        The finished process.
    """
    workspace = make_workspace(tmp_path / "ws")
    incompatible_registry(tmp_path)
    return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        [sys.executable, "-c", LAUNCHER, *arguments],
        cwd=workspace,
        env=launcher_environment(tmp_path, workspace),
        timeout=LAUNCHER_TIMEOUT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_an_unrecognized_executable_is_reported_not_raised(tmp_path: Path) -> None:
    """``ENOEXEC`` gets the shell's status on the unleased path too."""
    program = tmp_path / "program"
    program.write_bytes(b"\x00\x01\x02")
    program.chmod(0o755)

    completed = _launch(tmp_path, _OPTION, str(tmp_path / "log"), "--", str(program))

    assert completed.returncode == 126, completed.stderr
    assert "unrecognized executable format" in completed.stderr, completed.stderr


def test_a_long_reason_with_control_characters_stays_one_short_line(
    tmp_path: Path,
) -> None:
    """Configuration text cannot break or flood the journal."""
    journal = tmp_path / "log"

    record_unleased(
        journal,
        RefusalClass.UNRESOLVED,
        "bad\x1b[31m\nvalue\t\u00e9" * 40,
        now=lambda: dt.datetime(2026, 1, 2, 3, 4, 5, tzinfo=dt.UTC),
    )

    line = journal.read_bytes()
    detail = line.removesuffix(b"\n").split(b" detail=", 1)[1]
    assert line.startswith(b"2026-01-02T03:04:05Z kind=refused "), line
    assert line.count(b"\n") == 1, "the reason broke the line"
    assert len(detail) == 200, "the reason was not bounded"
    assert all(0x20 <= byte < 0x7F for byte in detail), "a raw byte got through"


def test_printing_the_units_never_starts_or_journals(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--print-units`` reports the refusal as it would without the option."""
    journal = tmp_path / "log"

    status = main([
        "--print-units",
        _OPTION,
        str(journal),
        "--",
        "cargo",
        "build",
        "--config",
        "a=b",
    ])

    assert status == 2, "the unresolvable command was not refused"
    assert not journal.exists(), "a listing was journalled as a run"
    assert "without a lease" not in capsys.readouterr().err, "it claimed to start"


def _resolved(tmp_path: Path, workspace: Path) -> Workload:
    """Describe the launcher's workload the way the launcher resolves it.

    Returns
    -------
    Workload
        A plain command in the workspace with the launcher's environment.
    """
    environment = launcher_environment(tmp_path, workspace)
    return Workload([sys.executable], environment, workspace)


class _Seen(typ.NamedTuple):
    """What a cleaner met while the workload ran."""

    locks: list[Path]
    refused: list[bool]
    status: LeaseStatus


def _probe_as_cleaner(registry: LeaseRegistry, target: Path) -> _Seen:
    """Try every lock, then ask a compatible release's cleaner for ``target``.

    Returns
    -------
    _Seen
        What was refused.
    """
    locks = sorted(registry.directory.glob("*.lock"))
    refused = [exclusive_is_refused(lock) for lock in locks]
    (registry.directory / MARKER_NAME).unlink()
    status, _ = registry.try_exclusive(target)
    return _Seen(locks, refused, status)


def test_an_unleased_workload_holds_its_trees_against_a_cleaner(
    tmp_path: Path,
) -> None:
    """A cleaner cannot take any reached lock until the workload has exited."""
    workspace = make_workspace(tmp_path / "ws")
    registry = incompatible_registry(tmp_path)
    ready = tmp_path / "ready"
    release = tmp_path / "release"
    workload = (
        "import pathlib, time\n"
        f"pathlib.Path({str(ready)!r}).touch()\n"
        f"while not pathlib.Path({str(release)!r}).exists():\n"
        "    time.sleep(0.01)\n"
    )
    # The test drives the workload across a barrier, so no ``with`` block.
    # pylint: disable-next=consider-using-with
    launcher = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        [
            sys.executable,
            "-c",
            LAUNCHER,
            _OPTION,
            str(tmp_path / "log"),
            "--",
            sys.executable,
            "-c",
            workload,
        ],
        cwd=workspace,
        env=launcher_environment(tmp_path, workspace),
        start_new_session=True,
    )
    try:
        wait_for(ready.exists, "the workload never started")
        seen = _probe_as_cleaner(registry, workspace / "target")
        release.touch()
        assert launcher.wait(timeout=LAUNCHER_TIMEOUT) == 0, "the workload failed"
    finally:
        terminate_launcher(launcher)

    assert len(seen.locks) == len(lock_targets(_resolved(tmp_path, workspace))), (
        "a tree has no lock"
    )
    assert all(seen.refused), "a cleaner could take a lock the workload relies on"
    assert seen.status is LeaseStatus.BUSY, "the cleaner was not refused"
    assert not any(map(exclusive_is_refused, seen.locks)), "a lock outlived the run"
    after, lease = registry.try_exclusive(workspace / "target")
    assert after is LeaseStatus.ACQUIRED, "the cleaner stayed refused"
    assert lease is not None, "no lease came with the grant"
    lease.release()


@pytest.mark.parametrize("fault", ["resolution", "examination"])
def test_a_host_failure_before_locking_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Failing to name or examine a tree says nothing about a cleaner."""
    workspace = make_workspace(tmp_path / "ws")
    registry = incompatible_registry(tmp_path)
    failure = OSError(errno.EMFILE, "too many open files")

    def failing(*_arguments: object, **_keywords: object) -> typ.NoReturn:
        """Fail the way an exhausted process does.

        Raises
        ------
        LeaseIdentityError
            For resolution.
        """
        if fault == "resolution":
            msg = "cannot resolve"
            raise LeaseIdentityError(msg) from failure
        raise failure

    if fault == "resolution":
        monkeypatch.setattr(lease_lock_targets, "build_lease_units", failing)
    else:
        real = os.fstat

        def examining(descriptor: int) -> os.stat_result:
            """Fail for a lock file only, leaving directories readable.

            Returns
            -------
            os.stat_result
                The real status of anything else.
            """
            status = real(descriptor)
            if stat.S_ISREG(status.st_mode):
                failing()
            return status

        monkeypatch.setattr(os, "fstat", examining)
    workload = Workload(["cargo", "build"], {}, workspace)
    monkeypatch.chdir(workspace)
    before = open_descriptors()

    held = hold_reachable_locks(registry.directory, workload, wait=False)
    monkeypatch.undo()

    assert held.status is LeaseStatus.UNKNOWN, "the start was allowed"
    assert "too many open files" in held.reason, held.reason
    assert open_descriptors() == before, "a descriptor was left open"
