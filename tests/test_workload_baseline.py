"""The baseline sweeps for real, so its child refuses every tree but its own.

Also how the measurement names the filesystem it ran on, and keeps to its own
configuration.
"""

import asyncio
import contextlib
import os
import shlex
import signal
import time
import typing as typ

import baseline_admission as admission
import baseline_record
import checked_run
import pytest
import test_baseline_counts as counts
import workload_baseline as baseline
from cuprum import Program, ProgramCatalogue, ProjectSettings, sh

from rust_cleanup.config_loading import default_config_path, load_config
from scripts import process_run

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cmd_mox import CmdMox, Invocation
    from cuprum import SafeCmd


class _Harness(typ.NamedTuple):
    """A generated tree, its token, and the calls to the cleanup command."""

    tree: Path
    token: str
    swept: list[object]


@pytest.fixture
def harness(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Harness:
    """Lay out what the parent hands its child, with the sweep replaced.

    Returns
    -------
    _Harness
        The tree the child would admit.
    """
    work = tmp_path.resolve() / "work"
    monkeypatch.setattr(admission, "WORK", work)
    tree = work / "run" / "tree"
    baseline.generate(tree, 1, 1)
    for name, value in admission.environment(work / "run" / "xdg", os.environ).items():
        monkeypatch.setenv(name, value)
    swept: list[object] = []
    monkeypatch.setattr(baseline.cli, "main", swept.append)
    return _Harness(tree, admission.mark(tree), swept)


def _child(tree: Path, token: str, message: str) -> None:
    """Call the script's child entry point and require a refusal."""
    with pytest.raises(ValueError, match=message):
        baseline.app(["--child", str(tree), "--token", token])


def _refused_revision(error: type[Exception], message: str) -> None:
    """Require that no revision is named."""
    with pytest.raises(error, match=message):
        baseline_record.measured_revision(baseline.ROOT)


def test_the_harness_tree_is_admitted(harness: _Harness) -> None:
    """The refusals below are not refusals of everything."""
    admission.admit(harness.tree, harness.token, os.environ)


def test_an_outside_tree_is_refused(
    harness: _Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tree elsewhere is refused even with a marker of its own."""
    outside = tmp_path.resolve() / "outside" / "run" / "tree"
    baseline.generate(outside, 1, 1)

    _child(outside, admission.mark(outside), "not a tree the harness")

    assert not harness.swept, "the cleanup command was called"


@pytest.mark.parametrize("marker", [None, "another"], ids=["missing", "wrong"])
def test_a_tree_without_the_marker_is_refused(
    marker: str | None, harness: _Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the token the parent wrote admits the tree."""
    (harness.tree / admission.MARKER).unlink()
    if marker is not None:
        (harness.tree / admission.MARKER).write_text(marker, "utf-8")

    _child(harness.tree, harness.token, "marker")

    assert not harness.swept, "the cleanup command was called"


@pytest.mark.parametrize("linked", ["tree", "marker"])
def test_a_symlink_is_refused(
    linked: str, harness: _Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither the tree nor its marker may lead elsewhere."""
    path = harness.tree if linked == "tree" else harness.tree / admission.MARKER
    moved = tmp_path.resolve() / "moved"
    path.rename(moved)
    path.symlink_to(moved)

    message = "not a tree" if linked == "tree" else "no marker"
    _child(harness.tree, harness.token, message)

    assert not harness.swept, "the cleanup command was called"


@pytest.mark.parametrize(
    "name", ["XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR"]
)
def test_a_directory_that_is_not_private_is_refused(
    name: str, harness: _Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The child must run on the parent's configuration and state."""
    monkeypatch.setenv(name, str(tmp_path))

    _child(harness.tree, harness.token, "not the private")

    assert not harness.swept, "the cleanup command was called"


def test_a_private_configuration_naming_another_root_is_refused(
    harness: _Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The configured roots are checked again in the child."""
    config = harness.tree.parent / "xdg" / "rust-cleanup" / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text(f'[scan]\nroots = ["{tmp_path}"]\n', "utf-8")

    _child(harness.tree, harness.token, "also names")

    assert not harness.swept, "the cleanup command was called"


def test_the_child_admits_what_the_parent_hands_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cmd_mox: CmdMox
) -> None:
    """The parent's words and environment pass the child's refusal."""
    monkeypatch.setattr(admission, "WORK", tmp_path / "work")
    monkeypatch.setitem(baseline.SIZES, "tiny", (1, 1))
    stand_in = Program("measured-child")
    project = ProjectSettings("stand-in", (stand_in,), (), ())
    monkeypatch.setattr(baseline, "PYTHON", stand_in)
    monkeypatch.setattr(baseline, "CATALOGUE", ProgramCatalogue(projects=[project]))
    admitted: list[Path] = []

    def child(invocation: Invocation) -> tuple[str, str, int]:
        """Do what the child does before it sweeps, and no more.

        Returns
        -------
        tuple[str, str, int]
            A finished process that reports nothing.
        """
        tree, token = baseline.Path(invocation.args[-3]), invocation.args[-1]
        admission.admit(tree, token, invocation.env)
        admitted.append(tree)
        return "{}\n", "", 0

    cmd_mox.stub(stand_in).runs(child)

    baseline._sweep_once("tiny")

    assert admitted, "the parent never started its child"
    assert not admitted[0].exists(), "the parent left its tree behind"


@pytest.mark.parametrize("changed", ["", " M rust_cleanup/sweep.py"])
def test_a_revision_is_named_only_for_committed_code(
    changed: str, cmd_mox: CmdMox
) -> None:
    """A record must not credit a commit with code it does not hold."""
    head = "a" * 40

    def git(invocation: Invocation) -> tuple[str, str, int]:
        """Answer as git would.

        Returns
        -------
        tuple[str, str, int]
            The finished query.
        """
        answer = changed if "status" in invocation.args else f"{head}\n"
        return answer, "", 0

    cmd_mox.stub("git").runs(git)

    if not changed:
        assert baseline_record.measured_revision(baseline.ROOT) == head, (
            "another revision"
        )
        return
    _refused_revision(ValueError, "commit before measuring")


def test_a_failing_command_fails_its_caller(cmd_mox: CmdMox) -> None:
    """Cuprum only reports an exit status, so the helpers must act on it."""
    cmd_mox.stub("git").returns(stderr="not a repository", exit_code=128)

    _refused_revision(RuntimeError, "exit 128\nnot a repository")


def _shell(script: str) -> SafeCmd:
    """Build a command that runs ``script`` in ``sh``.

    Returns
    -------
    SafeCmd
        The command.
    """
    project = ProjectSettings("shell", (Program("sh"),), (), ())
    shell = sh.make(Program("sh"), catalogue=ProgramCatalogue(projects=[project]))
    return shell("-c", script)


@pytest.mark.parametrize(
    ("first", "limit", "stopped"),
    [("", 2, TimeoutError), ("kill -INT $PPID; ", None, KeyboardInterrupt)],
    ids=["deadline", "interrupt"],
)
def test_a_command_that_is_stopped_leaves_no_child(
    first: str,
    limit: float | None,
    stopped: type[BaseException],
    tmp_path: Path,
) -> None:
    """The child starts, and is gone when the call returns."""
    noted = tmp_path / "pid"
    script = f"echo $$ > {shlex.quote(str(noted))}; {first}exec sleep 60"

    with pytest.raises(stopped):
        checked_run.run_checked(_shell(script), timeout=limit)

    child = int(noted.read_text())  # which only a started child wrote
    with pytest.raises(ProcessLookupError):
        os.kill(child, 0)


def _holding_a_pipe(noted: Path, child: str) -> SafeCmd:
    """Leave a descendant that ignores TERM holding the pipes, and note its pid.

    Returns
    -------
    SafeCmd
        A command whose own shell then runs ``child``.
    """
    pid_file = shlex.quote(str(noted))
    script = f"(trap '' TERM; exec sleep 20) & echo $! > {pid_file}; {child}"
    return _shell(script)


def _end_descendant(noted: Path) -> None:
    """End the descendant a case left behind."""
    with contextlib.suppress(ProcessLookupError):
        os.kill(int(noted.read_text()), signal.SIGKILL)


# The call may take its deadline and the allowance. The margin is for starting a
# shell and being scheduled on a busy host, which takes well under a second even
# at a load of twice the processors; a call that waits for the descendant takes
# its 20 seconds, so the margin cannot hide that.
_DEADLINE = 0.5
_PROMPT = _DEADLINE + checked_run.ALLOWANCE + 3


@pytest.mark.parametrize("child", ["exec sleep 20", "exit 0"], ids=["runs", "gone"])
def test_a_descendant_holding_a_pipe_does_not_hold_the_deadline(
    child: str, tmp_path: Path
) -> None:
    """One that ignores TERM keeps both pipes open long after the child."""
    noted = tmp_path / "pid"
    started = time.monotonic()

    try:
        with pytest.raises(TimeoutError):
            checked_run.run_checked(_holding_a_pipe(noted, child), timeout=_DEADLINE)
        assert time.monotonic() - started < _PROMPT, "it waited for the descendant"
    finally:
        _end_descendant(noted)


class _Stubborn:
    """A command whose run swallows every cancellation for twenty seconds."""

    argv_with_program = ("stubborn",)
    started = finished = False
    cancelled = 0

    async def run(self, **_: object) -> None:
        """Sleep on, however often told to stop."""
        self.started = True
        end = time.monotonic() + 20
        while time.monotonic() < end:
            try:
                await asyncio.sleep(end - time.monotonic())
            except asyncio.CancelledError:
                self.cancelled += 1
        self.finished = True


def test_a_run_that_will_not_be_cancelled_is_left_behind() -> None:
    """Neither the cancellations nor closing the loop may wait for it."""
    stubborn = _Stubborn()
    started = time.monotonic()

    with pytest.raises(TimeoutError):
        checked_run.run_checked(typ.cast("SafeCmd", stubborn), timeout=_DEADLINE)

    assert time.monotonic() - started < _PROMPT, "it was waited for"
    assert stubborn.started, "the run never began"
    assert stubborn.cancelled == 2, "not cancelled twice"
    assert not stubborn.finished, "it had ended when the call returned"


def test_an_outer_cancellation_is_not_hidden(tmp_path: Path) -> None:
    """An interrupt cancels the waiter; it must end, and as a cancellation."""
    noted = tmp_path / "pid"

    async def interrupted() -> None:
        """Cancel the waiter once the child has started."""
        running = _holding_a_pipe(noted, "exec sleep 20").run()
        waiter = asyncio.ensure_future(process_run._within(running, None))
        for _ in range(200):
            if noted.exists():
                break
            await asyncio.sleep(0.05)
        assert noted.exists(), "the child never started"
        waiter.cancel()
        await waiter

    started = time.monotonic()
    try:
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(interrupted())
        assert time.monotonic() - started < _PROMPT, "it waited for the descendant"
    finally:
        _end_descendant(noted)


def _config(directory: Path, root: str) -> Path:
    """Write a user's configuration that names a scan root.

    Returns
    -------
    Path
        The ``XDG_CONFIG_HOME`` that holds it.
    """
    (directory / "rust-cleanup").mkdir(parents=True)
    path = directory / "rust-cleanup/config.toml"
    path.write_text(f'[scan]\nroots = ["{root}"]\n', "utf-8")
    return directory


def test_the_baseline_refuses_a_configuration_naming_another_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The measurement deletes, so only the generated tree may be named."""
    home = _config(tmp_path / "config", str(tmp_path / "elsewhere"))
    monkeypatch.setattr(
        admission, "environment", lambda *_: {"XDG_CONFIG_HOME": str(home)}
    )
    generated: list[object] = []
    monkeypatch.setattr(baseline, "generate", lambda *made: generated.append(made))

    counts.refused_run("also names")

    assert not generated, "work began before the configuration was checked"


def test_the_baseline_does_not_read_the_users_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A user's own settings cannot widen what is measured."""
    home = _config(tmp_path / "config", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home))
    in_force = load_config(default_config_path(os.environ)).scan.roots

    private = admission.environment(tmp_path / "private", os.environ)

    config = load_config(default_config_path(private))
    admission.check_roots(config, tmp_path / "tree")
    assert in_force, "the user's configuration was never in force"
    assert config.scan.roots is None, "a configured root survived"
