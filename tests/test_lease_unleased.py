"""Contracts for starting a workload unleased after a refusal.

``--unleased-on-refusal`` is for a wrapper that stands in front of every build
and must not stop one. The launcher records the refusal in the caller's journal
and execs the workload, but it still waits for any tree a cleaner holds.
"""

import os
import re
import subprocess  # ruff: ignore[suspicious-subprocess-import] - it runs the launcher under test.
import sys
import typing as typ
from unittest import mock

import pytest
from cargo_resolution_support import make_workspace
from fault_support import refuse_set_inheritable
from lease_arrangement import (
    exclusive_tree,
    hold_exclusive,
    incompatible_registry,
    launcher_registry,
    redirect_output_on_acquisition,
    wait_until_blocked,
)
from refusal_support import LAUNCHER_TIMEOUT
from test_lease_workflow_support import (
    LAUNCHER,
    launcher_environment,
    terminate_launcher,
)

from rust_cleanup.lease_launcher import EXIT_REFUSED, main
from rust_cleanup.lease_marker import MARKER_NAME

if typ.TYPE_CHECKING:
    from pathlib import Path

_OPTION = "--unleased-on-refusal"
# Records that it ran, then exits with a status of its own.
_WORKLOAD = (
    "import sys\n"
    "from pathlib import Path\n"
    "Path(sys.argv[1]).write_text('ran')\n"
    "raise SystemExit(7)\n"
)
_LINE = re.compile(
    r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ kind=refused pid=\d+ "
    r"class=(?P<class>[a-z-]+) detail=(?P<detail>[ -~]{1,200})$"
)


class _Case(typ.NamedTuple):
    """One isolated launcher arrangement.

    Attributes
    ----------
    workspace : pathlib.Path
        Cargo workspace the launcher runs in.
    journal : pathlib.Path
        Journal named to the launcher; its directory does not exist yet.
    ran : pathlib.Path
        File the workload writes when it starts.
    tmp_path : pathlib.Path
        Test directory holding the state home.
    """

    workspace: Path
    journal: Path
    ran: Path
    tmp_path: Path

    def command(self, *options: str) -> list[str]:
        """Return a real launcher invocation around the recording workload.

        Returns
        -------
        list[str]
            Interpreter, launcher, options, and workload.
        """
        return [
            sys.executable,
            "-c",
            LAUNCHER,
            *options,
            "--",
            sys.executable,
            "-c",
            _WORKLOAD,
            str(self.ran),
        ]

    def run(
        self, *options: str, pass_fds: tuple[int, ...] = ()
    ) -> subprocess.CompletedProcess[str]:
        """Run the launcher to completion.

        Returns
        -------
        subprocess.CompletedProcess[str]
            The finished process.
        """
        return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
            self.command(*options),
            cwd=self.workspace,
            env=launcher_environment(self.tmp_path, self.workspace),
            timeout=LAUNCHER_TIMEOUT,
            capture_output=True,
            text=True,
            check=False,
            pass_fds=pass_fds,
        )

    def classes(self) -> list[str]:
        """Return the refusal class of every journal line, checking its shape.

        Returns
        -------
        list[str]
            One class per line; empty when nothing was journalled.
        """
        if not self.journal.exists():
            return []
        lines = self.journal.read_text(encoding="ascii").removesuffix("\n")
        matches = [_LINE.match(line) for line in lines.split("\n")]
        assert all(matches), f"a journal line is malformed: {lines!r}"
        return [match["class"] for match in matches if match]


@pytest.fixture
def case(tmp_path: Path) -> _Case:
    """Return an isolated workspace, journal, and workload marker.

    Returns
    -------
    _Case
        The arrangement.
    """
    return _Case(
        make_workspace(tmp_path / "ws"),
        tmp_path / "journal-dir" / "unleased.log",
        tmp_path / "ran",
        tmp_path,
    )


def _break_registry(tmp_path: Path) -> None:
    """Put a file where the registry's parent directory belongs."""
    state = tmp_path / "state"
    state.mkdir()
    (state / "rust-cleanup").write_text("", encoding="utf-8")


def test_an_unusable_registry_still_refuses_by_default(case: _Case) -> None:
    """Without the option the launcher stays fail-closed."""
    _break_registry(case.tmp_path)

    completed = case.run()

    assert completed.returncode == EXIT_REFUSED, completed.stderr
    assert not case.ran.exists(), "the workload started without a lease"


def test_an_unusable_registry_runs_unleased_and_is_journalled(case: _Case) -> None:
    """With the option the workload runs, its status passes, and one line is kept."""
    _break_registry(case.tmp_path)

    completed = case.run(_OPTION, str(case.journal))

    assert completed.returncode == 7, completed.stderr
    assert case.ran.exists(), "the workload did not start"
    assert case.classes() == ["registry-unavailable"], "the refusal was not kept"
    assert "without a lease" in completed.stderr, "the run was not announced"


def test_an_unresolvable_invocation_runs_unleased(case: _Case) -> None:
    """A workload with no resolvable target runs, journalled as unresolved."""
    (case.workspace / "Cargo.toml").unlink()
    environment = launcher_environment(case.tmp_path, case.workspace)
    del environment["CARGO_TARGET_DIR"]

    completed = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        case.command(_OPTION, str(case.journal)),
        cwd=case.workspace,
        env=environment,
        timeout=LAUNCHER_TIMEOUT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 7, completed.stderr
    assert case.classes() == ["unresolved"], "the refusal was not kept"


def test_a_healthy_lease_journals_nothing(case: _Case) -> None:
    """The option changes nothing when the lease can be taken."""
    completed = case.run(_OPTION, str(case.journal))

    assert completed.returncode == 7, completed.stderr
    assert not case.journal.exists(), "a leased run was journalled"


@pytest.mark.parametrize("fault", ["healthy", "incompatible-marker"])
def test_a_tree_a_cleaner_holds_is_still_waited_for(case: _Case, fault: str) -> None:
    """The workload never starts while an exclusive holder has its tree.

    An incompatible marker makes the registry unusable to the launcher while a
    cleaner of the other version may still hold a lock in it.
    """
    registry = launcher_registry(case.tmp_path)
    lease = hold_exclusive(registry, case.workspace / "target")
    if fault == "incompatible-marker":
        (registry.directory / MARKER_NAME).write_text("another\n", encoding="utf-8")
    # The case drives the launcher's lifetime across a barrier, so its
    # constructor cannot be wrapped in a ``with`` block here.
    # pylint: disable-next=consider-using-with
    launcher = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        case.command(_OPTION, str(case.journal)),
        cwd=case.workspace,
        env=launcher_environment(case.tmp_path, case.workspace),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        wait_until_blocked(registry, case.workspace / "target", launcher.pid)
        assert not case.ran.exists(), "the workload started under an exclusive lease"
        lease.release()
        status = launcher.wait(timeout=LAUNCHER_TIMEOUT)
    finally:
        lease.release()
        terminate_launcher(launcher)

    assert status == 7, "the workload did not run after the cleaner finished"
    expected = [] if fault == "healthy" else ["registry-unavailable"]
    assert case.classes() == expected, "the wrong runs were journalled"


@pytest.mark.parametrize("fault", ["healthy", "incompatible-marker"])
def test_a_busy_tree_is_never_started_unleased(case: _Case, fault: str) -> None:
    """``--no-wait`` against a held tree stays a refusal with the option."""
    registry = launcher_registry(case.tmp_path)
    with exclusive_tree(registry, case.workspace / "target"):
        if fault == "incompatible-marker":
            (registry.directory / MARKER_NAME).write_text("x\n", encoding="utf-8")
        completed = case.run("--no-wait", _OPTION, str(case.journal))

    assert completed.returncode == EXIT_REFUSED, completed.stderr
    assert not case.ran.exists(), "the workload started against a held tree"


def test_an_unleased_workload_still_protects_what_it_can(case: _Case) -> None:
    """Reachable lock files are held shared for the unleased workload."""
    registry = incompatible_registry(case.tmp_path)
    probe = (
        "import fcntl, os, sys\n"
        "descriptors = os.environ['RUST_CLEANUP_LEASE_FDS'].split(',')\n"
        "for value in descriptors:\n"
        "    fcntl.flock(int(value), fcntl.LOCK_SH | fcntl.LOCK_NB)\n"
    )

    completed = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        [
            sys.executable,
            "-c",
            LAUNCHER,
            _OPTION,
            str(case.journal),
            "--",
            sys.executable,
            "-c",
            probe,
        ],
        cwd=case.workspace,
        env=launcher_environment(case.tmp_path, case.workspace),
        timeout=LAUNCHER_TIMEOUT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert list(registry.directory.glob("*.lock")), "no lock was held"


def test_an_empty_workload_is_still_refused(case: _Case) -> None:
    """There is nothing to start, so the refusal stands."""
    status = main([_OPTION, str(case.journal)])

    assert status == EXIT_REFUSED, "an empty workload was accepted"
    assert not case.journal.exists(), "nothing ran, so nothing is journalled"


def test_the_option_cannot_be_combined_with_a_refusal_marker(case: _Case) -> None:
    """A marker means the workload did not start, which the option would belie."""
    read_end, write_end = os.pipe()
    try:
        completed = case.run(
            _OPTION,
            str(case.journal),
            "--refusal-fd",
            str(write_end),
            pass_fds=(write_end,),
        )
    finally:
        os.close(read_end)
        os.close(write_end)

    assert completed.returncode == EXIT_REFUSED, completed.stderr
    assert "not allowed with" in completed.stderr, completed.stderr
    assert not case.ran.exists(), "a usage error started the workload"


def test_an_unwritable_journal_is_announced_and_the_workload_still_runs(
    case: _Case,
) -> None:
    """A run that cannot be counted is said so, not stopped."""
    _break_registry(case.tmp_path)
    case.journal.mkdir(parents=True)

    completed = case.run(_OPTION, str(case.journal))

    assert completed.returncode == 7, completed.stderr
    assert "could not record this run" in completed.stderr, completed.stderr


@pytest.fixture
def in_process(case: _Case, monkeypatch: pytest.MonkeyPatch) -> _Case:
    """Point an in-process launcher at the isolated workspace.

    Returns
    -------
    _Case
        The arrangement, now the current environment.
    """
    monkeypatch.chdir(case.workspace)
    environment = launcher_environment(case.tmp_path, case.workspace)
    del environment["CARGO_TARGET_DIR"]
    monkeypatch.setattr(os, "environ", environment)
    return case


def _run_in_process(case: _Case) -> int:
    """Run the launcher in this process around the recording workload.

    Returns
    -------
    int
        The launcher's status.
    """
    return main([
        _OPTION,
        str(case.journal),
        "--",
        sys.executable,
        "-c",
        _WORKLOAD,
        str(case.ran),
    ])


def test_changed_output_settings_run_unleased(
    in_process: _Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A change seen after the wait is journalled and the workload runs."""
    redirect_output_on_acquisition(monkeypatch, in_process.workspace / ".cargo")

    status = _run_in_process(in_process)

    assert status == 7, "the workload did not run"
    assert in_process.classes() == ["environment-changed"], "wrong class"
    locks = launcher_registry(in_process.tmp_path).directory.glob("*.lock")
    assert list(locks), "the redirected trees were not held"


def test_a_failed_descriptor_hand_off_runs_unleased(in_process: _Case) -> None:
    """A lease that cannot be inherited does not stop the workload."""
    with mock.patch.object(os, "set_inheritable", refuse_set_inheritable):
        status = _run_in_process(in_process)

    assert status == 7, "the workload did not run"
    assert in_process.classes() == ["descriptor-handoff"], "wrong class"
