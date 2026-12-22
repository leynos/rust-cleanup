"""In-process contracts for what the unleased start holds and lets go.

A descriptor left open here is a lock a cleaner cannot take, for as long as the
launcher lives, so every way out of the unleased start is checked by taking the
lock files exclusively afterwards.
"""

import datetime as dt
import errno
import fcntl
import os
import signal
import sys
import typing as typ
from unittest import mock

import pytest
from cargo_resolution_support import make_workspace
from fault_support import fail_with_os_error, open_descriptors
from lease_arrangement import hold_exclusive, launcher_registry
from test_lease_workflow_support import launcher_environment

from rust_cleanup import lease_handoff, lease_launcher, lease_workload
from rust_cleanup.cargo_dirs import build_lease_units
from rust_cleanup.lease_handoff import LEASE_FDS_VARIABLE
from rust_cleanup.lease_identity import reclaim_unit
from rust_cleanup.lease_journal import record_unleased
from rust_cleanup.lease_lock_targets import Workload
from rust_cleanup.lease_marker import MARKER_NAME
from rust_cleanup.lease_refusal import RefusalClass
from rust_cleanup.lease_sidecar import digest
from rust_cleanup.lease_unleased_locks import hold_reachable_locks

# Bound at import, before the autouse stand-in replaces the module attribute.
from rust_cleanup.lease_workload import replace_process
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.lease_registry import LeaseRegistry

_OPTION = "--unleased-on-refusal"


class _Case(typ.NamedTuple):
    """A build workspace whose output takes several locks.

    Attributes
    ----------
    registry : LeaseRegistry
        Registry at the launcher's default location.
    workload : Workload
        A build in the workspace, with separate target and build directories.
    units : tuple[pathlib.Path, ...]
        The managed paths it leases, in the order they are locked.
    journal : pathlib.Path
        Journal for unleased runs.
    """

    registry: LeaseRegistry
    workload: Workload
    units: tuple[Path, ...]
    journal: Path


@pytest.fixture
def case(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Case:
    """Point this process at an isolated workspace and registry.

    Returns
    -------
    _Case
        The arrangement, now the current directory and environment.
    """
    workspace = make_workspace(tmp_path / "ws")
    environment = launcher_environment(tmp_path, workspace)
    environment["CARGO_BUILD_BUILD_DIR"] = str(workspace / "scratch-build")
    monkeypatch.chdir(workspace)
    monkeypatch.setattr(os, "environ", environment)
    workload = Workload(["cargo", "build"], environment, workspace)
    units = build_lease_units(workspace, workload.command, environment)
    assert len(units) > 1, "the case needs one lock to be held before the next"
    return _Case(
        launcher_registry(tmp_path), workload, tuple(units), tmp_path / "unleased.log"
    )


def _assert_every_lock_is_free(registry: LeaseRegistry) -> None:
    """Take each lock file exclusively, as a cleaner would."""
    locks = list(registry.directory.glob("*.lock"))
    assert locks, "nothing was ever locked"
    for lock in locks:
        descriptor = os.open(lock, os.O_RDWR)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(descriptor)


def test_a_busy_tree_closes_what_was_already_held(case: _Case) -> None:
    """A non-waiting caller keeps nothing when a later tree is held."""
    cleaner = hold_exclusive(case.registry, case.units[-1])
    before = open_descriptors()
    try:
        held = hold_reachable_locks(case.registry.directory, case.workload, wait=False)
        after = open_descriptors()
    finally:
        cleaner.release()

    assert held.status is LeaseStatus.BUSY, "a held tree was passed over"
    assert not held.descriptors, "a busy result kept a lock"
    assert after == before, "a descriptor was left open"
    _assert_every_lock_is_free(case.registry)


def test_an_interrupted_wait_closes_what_was_already_held(
    case: _Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A signal during the wait for a later tree leaves no lock behind."""
    real = fcntl.flock
    taken: list[int] = []

    def interrupted(descriptor: int, operation: int) -> None:
        """Grant the first shared lock and interrupt the wait for the second.

        Raises
        ------
        KeyboardInterrupt
            On the second lock.
        """
        if operation & fcntl.LOCK_SH:
            if taken:
                raise KeyboardInterrupt
            taken.append(descriptor)
        real(descriptor, operation)

    monkeypatch.setattr(fcntl, "flock", interrupted)
    before = open_descriptors()

    with pytest.raises(KeyboardInterrupt):
        hold_reachable_locks(case.registry.directory, case.workload, wait=True)

    monkeypatch.undo()
    assert taken, "no lock was held when the wait was interrupted"
    assert open_descriptors() == before, "a descriptor was left open"
    _assert_every_lock_is_free(case.registry)


def test_a_lock_that_cannot_be_taken_is_reported_to_the_caller(
    case: _Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An ``flock`` failure that may hide a holder is an answer, not silence."""
    monkeypatch.setattr(
        fcntl, "flock", fail_with_os_error("no locks available", errno.ENOLCK)
    )
    before = open_descriptors()

    held = hold_reachable_locks(case.registry.directory, case.workload, wait=True)

    assert held.status is LeaseStatus.UNKNOWN, "an unlocked tree was reported held"
    assert not held.descriptors, "a descriptor was handed back"
    assert "no locks available" in held.reason, "the reason was not given"
    assert open_descriptors() == before, "a descriptor was left open"


def test_an_unsafe_lock_entry_does_not_stop_the_other_trees(case: _Case) -> None:
    """A lock name that is not a file is skipped; the rest are still held."""
    case.registry.directory.mkdir(parents=True)
    name = f"{digest(reclaim_unit(case.units[0]))}.lock"
    (case.registry.directory / name).mkdir()

    held = hold_reachable_locks(case.registry.directory, case.workload, wait=False)
    for descriptor in held.descriptors:
        os.close(descriptor)

    files = [p for p in case.registry.directory.glob("*.lock") if p.is_file()]
    assert held.status is LeaseStatus.ACQUIRED, "an unsafe entry stopped the start"
    assert files, "no other tree was locked"
    assert len(held.descriptors) == len(files), "a lockable tree was not held"
    assert len(held.skipped) == 1, "the skipped lock was not reported"


@pytest.mark.parametrize("fault", ["registry-is-a-file", "unresolvable"])
def test_nothing_reachable_holds_nothing(case: _Case, fault: str) -> None:
    """No registry means no lock; ``--config`` alone does not mean that."""
    workload = case.workload
    if fault == "registry-is-a-file":
        case.registry.directory.parent.mkdir(parents=True)
        case.registry.directory.write_text("", encoding="utf-8")
    else:
        workload = workload._replace(command=["cargo", "build", "--config", "a=b"])

    held = hold_reachable_locks(case.registry.directory, workload, wait=False)
    for descriptor in held.descriptors:
        os.close(descriptor)

    assert held.status is LeaseStatus.ACQUIRED, fault
    assert bool(held.descriptors) is (fault == "unresolvable"), fault
    assert bool(held.skipped) is (fault == "registry-is-a-file"), fault


@pytest.mark.parametrize("kind", ["directory", "fifo"])
def test_a_journal_that_is_not_a_file_is_reported_and_left_alone(
    tmp_path: Path, kind: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Recording never blocks on, or writes into, something else."""
    journal = tmp_path / "journal"
    reader = None
    if kind == "fifo":
        os.mkfifo(journal)
        reader = os.open(journal, os.O_RDONLY | os.O_NONBLOCK)
    else:
        journal.mkdir()
    try:
        record_unleased(
            journal,
            RefusalClass.UNRESOLVED,
            "why",
            now=lambda: dt.datetime.now(dt.UTC),
        )
        received = b"" if reader is None else os.read(reader, 4096)
    finally:
        if reader is not None:
            os.close(reader)

    assert f"could not record this run in {journal}" in capsys.readouterr().err, (
        "the unrecorded run was not announced"
    )
    assert not received, "a line was written into a pipe"


@pytest.mark.parametrize("unleased", [False, True], ids=["refused", "unleased"])
def test_an_inherited_lease_that_cannot_be_passed_on(
    case: _Case,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    *,
    unleased: bool,
) -> None:
    """Locks that cannot reach the workload protect nothing, so nothing starts."""
    outer = case.registry.acquire_shared(case.units[0])[1]
    assert outer is not None, "the outer lease was not granted"
    os.environ[LEASE_FDS_VARIABLE] = str(outer.descriptors[0])
    monkeypatch.setattr(lease_handoff, "inherit_descriptors", lambda _: False)
    ran = case.journal.with_name("ran")
    write = f"from pathlib import Path; Path({str(ran)!r}).write_text('ran')"
    options = [_OPTION, str(case.journal)] if unleased else []
    try:
        status = lease_launcher.main([*options, "--", sys.executable, "-c", write])
    finally:
        outer.release()

    assert status == lease_launcher.EXIT_REFUSED, status
    assert not ran.exists(), "the workload started without its locks"
    assert not case.journal.exists(), "a refused start was journalled"
    expected = "held build-tree locks" if unleased else "inherited build-tree lease"
    assert expected in capfd.readouterr().err, "the hand-off failure was not named"
    _assert_every_lock_is_free(case.registry)


def test_a_held_tree_is_refused_even_past_an_unusable_registry(
    case: _Case, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--no-wait`` meets the cleaner of another release and does not start."""
    cleaner = hold_exclusive(case.registry, case.units[-1])
    (case.registry.directory / MARKER_NAME).write_text("other\n", encoding="utf-8")
    try:
        status = lease_launcher.main([
            "--no-wait",
            _OPTION,
            str(case.journal),
            "--",
            "cargo",
            "build",
        ])
    finally:
        cleaner.release()

    assert status == lease_launcher.EXIT_REFUSED, "a held tree was started"
    assert "another holder owns" in capsys.readouterr().err, (
        "the held tree was not named"
    )
    assert not case.journal.exists(), "nothing ran, so nothing is journalled"


def test_an_unleased_reason_does_not_claim_a_refusal(
    case: _Case, capfd: pytest.CaptureFixture[str]
) -> None:
    """The workload is about to start, so neither report says otherwise."""
    case.registry.directory.parent.mkdir(parents=True)
    case.registry.directory.write_text("", encoding="utf-8")

    status = lease_launcher.main([
        _OPTION,
        str(case.journal),
        "--",
        sys.executable,
        "-c",
        "pass",
    ])

    reported = capfd.readouterr().err + case.journal.read_text(encoding="ascii")
    assert status == 0, reported
    assert "the build-tree lease registry is unavailable" in reported, reported
    assert "refusing" not in reported, reported


def _stream(name: str, events: list[str]) -> mock.Mock:
    """Return a stand-in standard stream that records when it is flushed.

    Returns
    -------
    unittest.mock.Mock
        The stream.
    """
    record = mock.Mock(side_effect=lambda: events.append(f"flush {name}"))
    return mock.Mock(flush=record)


def test_the_exec_has_flushed_output_and_default_signals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The workload starts with what a shell would give it; a failure undoes that."""
    numbers = (signal.SIGPIPE, signal.SIGXFSZ)
    events: list[str] = []
    at_exec: list[object] = []
    previous = [signal.signal(number, signal.SIG_IGN) for number in numbers]

    def failing_exec(
        file: str, arguments: list[str], environment: dict[str, str]
    ) -> typ.NoReturn:
        """Record the state the workload would inherit, then fail.

        Raises
        ------
        OSError
            Always.
        """
        events.append(f"exec {file} {arguments} {environment}")
        at_exec.extend(signal.getsignal(number) for number in numbers)
        raise OSError(errno.ENOENT, "no such workload")

    monkeypatch.setattr(os, "execvpe", failing_exec)
    try:
        with (
            mock.patch.object(sys, "stdout", _stream("stdout", events)),
            mock.patch.object(sys, "stderr", _stream("stderr", events)),
            pytest.raises(OSError, match="no such workload"),
        ):
            replace_process(("build", "-q"), {"A": "1"})
        restored = [signal.getsignal(number) for number in numbers]
    finally:
        for number, handler in zip(numbers, previous, strict=True):
            signal.signal(number, handler)

    assert events == [
        "flush stdout",
        "flush stderr",
        "exec build ['build', '-q'] {'A': '1'}",
    ], events
    assert at_exec == [signal.SIG_DFL, signal.SIG_DFL], "Python's ignores leaked"
    assert restored == [signal.SIG_IGN, signal.SIG_IGN], "handlers were not restored"


def test_an_unexpected_start_failure_is_not_given_a_shell_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only the known failures become 126 or 127; the rest stay errors."""

    def too_big(*_: object) -> typ.NoReturn:
        """Fail as an over-long argument list does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.E2BIG, "argument list too long")

    monkeypatch.setattr(lease_workload, "replace_process", too_big)

    with pytest.raises(OSError, match="argument list too long"):
        lease_workload.start_workload(["build"], {})
