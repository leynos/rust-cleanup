"""The baseline sweeps for real, so its child refuses every tree but its own.

Also how the measurement names the filesystem it ran on, and keeps to its own
configuration.
"""

import contextlib
import os
import signal
import time
import typing as typ

import mount_entry
import pytest
import test_baseline_counts as counts
import workload_baseline as baseline
from checked_run import run_checked
from cuprum import Program, ProgramCatalogue, ProjectSettings, sh

from rust_cleanup.config_loading import default_config_path, load_config

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cmd_mox import CmdMox, Invocation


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
    monkeypatch.setattr(baseline, "WORK", work)
    tree = work / "run" / "tree"
    baseline.generate(tree, 1, 1)
    for name, value in baseline.environment(work / "run" / "xdg").items():
        monkeypatch.setenv(name, value)
    swept: list[object] = []
    monkeypatch.setattr(baseline.cli, "main", swept.append)
    return _Harness(tree, baseline.mark(tree), swept)


def _child(tree: Path, token: str, message: str) -> None:
    """Call the script's child entry point and require a refusal."""
    with pytest.raises(ValueError, match=message):
        baseline.app(["--child", str(tree), "--token", token])


def _refused_run(message: str) -> None:
    """Require that a measurement stops with ``message``."""
    with pytest.raises(ValueError, match=message):
        baseline.run("default")


def _refused_revision(error: type[Exception], message: str) -> None:
    """Require that no revision is named."""
    with pytest.raises(error, match=message):
        baseline.measured_revision()


def test_the_harness_tree_is_admitted(harness: _Harness) -> None:
    """The refusals below are not refusals of everything."""
    baseline.admit(harness.tree, harness.token, os.environ)


def test_an_outside_tree_is_refused(
    harness: _Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tree elsewhere is refused even with a marker of its own."""
    outside = tmp_path.resolve() / "outside" / "run" / "tree"
    baseline.generate(outside, 1, 1)

    _child(outside, baseline.mark(outside), "not a tree the harness")

    assert not harness.swept, "the cleanup command was called"


@pytest.mark.parametrize("marker", [None, "another"], ids=["missing", "wrong"])
def test_a_tree_without_the_marker_is_refused(
    marker: str | None, harness: _Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the token the parent wrote admits the tree."""
    (harness.tree / baseline.MARKER).unlink()
    if marker is not None:
        (harness.tree / baseline.MARKER).write_text(marker, "utf-8")

    _child(harness.tree, harness.token, "marker")

    assert not harness.swept, "the cleanup command was called"


@pytest.mark.parametrize("linked", ["tree", "marker"])
def test_a_symlink_is_refused(
    linked: str, harness: _Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither the tree nor its marker may lead elsewhere."""
    path = harness.tree if linked == "tree" else harness.tree / baseline.MARKER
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
    monkeypatch.setattr(baseline, "WORK", tmp_path / "work")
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
        baseline.admit(tree, token, invocation.env)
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
        assert baseline.measured_revision() == head, "another revision"
        return
    _refused_revision(ValueError, "commit before measuring")


def test_a_failing_command_fails_its_caller(cmd_mox: CmdMox) -> None:
    """Cuprum only reports an exit status, so the helpers must act on it."""
    cmd_mox.stub("git").returns(stderr="not a repository", exit_code=128)

    _refused_revision(RuntimeError, "exit 128\nnot a repository")


def test_a_command_past_its_deadline_is_stopped() -> None:
    """The deadline is the helpers' own too."""
    python = sh.make(baseline.PYTHON, catalogue=baseline.CATALOGUE)

    with pytest.raises(TimeoutError):
        run_checked(python("-c", "import time; time.sleep(60)"), timeout=0.5)


@pytest.mark.parametrize("child", ["exec sleep 20", "exit 0"], ids=["runs", "gone"])
def test_a_descendant_holding_a_pipe_does_not_hold_the_deadline(
    child: str, tmp_path: Path
) -> None:
    """One that ignores TERM keeps both pipes open long after the child."""
    project = ProjectSettings("shell", (Program("sh"),), (), ())
    shell = sh.make(Program("sh"), catalogue=ProgramCatalogue(projects=[project]))
    noted = tmp_path / "pid"
    script = f"(trap '' TERM; exec sleep 20) & echo $! > {noted}; {child}"
    started = time.monotonic()

    try:
        with pytest.raises(TimeoutError):
            run_checked(shell("-c", script), timeout=0.5)
        assert time.monotonic() - started < 10, "it waited for the descendant"
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.kill(int(noted.read_text()), signal.SIGKILL)


def test_the_filesystem_is_found_by_mount_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A device number that no entry lists, as on a subvolume, is no matter."""
    descriptor = os.open(tmp_path, os.O_DIRECTORY)
    try:
        wanted = mount_entry.mount_id(descriptor)
    finally:
        os.close(descriptor)
    table = tmp_path / "mountinfo"
    table.write_text(
        f"{wanted + 1} 1 0:998 / /other rw - ext4 /dev/sda rw\n"
        f"{wanted} 1 0:999 / /mnt rw shared:1 - btrfs /dev/loop0 rw\n",
        "utf-8",
    )
    monkeypatch.setattr(mount_entry, "MOUNTINFO", table)

    context = baseline.context(tmp_path)

    assert context["filesystem"] == "btrfs", "wrong entry"
    assert set(context) == counts.CONTEXT_FIELDS, "the record's context is not this"


def test_an_unmatched_mount_stops_the_run_before_any_sweep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure to say what the run is on must cost nothing."""
    table = tmp_path / "mountinfo"
    table.write_text("", "utf-8")
    monkeypatch.setattr(mount_entry, "MOUNTINFO", table)
    monkeypatch.setattr(baseline, "WORK", tmp_path / "work")
    swept: list[str] = []
    monkeypatch.setattr(baseline, "_sweep_once", swept.append)

    _refused_run("no single mountinfo entry")

    assert not swept, "a sweep ran first"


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
        baseline, "environment", lambda _: {"XDG_CONFIG_HOME": str(home)}
    )
    generated: list[object] = []
    monkeypatch.setattr(baseline, "generate", lambda *made: generated.append(made))

    _refused_run("also names")

    assert not generated, "work began before the configuration was checked"


def test_the_baseline_does_not_read_the_users_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A user's own settings cannot widen what is measured."""
    home = _config(tmp_path / "config", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home))
    in_force = load_config(default_config_path(os.environ)).scan.roots

    private = baseline.environment(tmp_path / "private")

    config = load_config(default_config_path(private))
    baseline.check_roots(config, tmp_path / "tree")
    assert in_force, "the user's configuration was never in force"
    assert config.scan.roots is None, "a configured root survived"


@pytest.mark.parametrize(
    "run_unit",
    [
        ("build/a-0123456789abcdef", ".fingerprint/a-0123456789abcdef"),
        ("build/a/0123456789abcdef", "build/a/0123456789abcdef/fingerprint"),
    ],
    ids=["legacy", "per-unit"],
)
def test_the_share_under_build_script_run_units(
    run_unit: tuple[str, str], tmp_path: Path
) -> None:
    """Bytes of run units count against the whole target, in either layout."""
    unit, fingerprint = (tmp_path / "debug" / part for part in run_unit)
    (unit / "out").mkdir(parents=True)
    fingerprint.mkdir(parents=True, exist_ok=True)
    (unit / "out/gen.rs").write_bytes(b"x" * 30)
    (fingerprint / "run-build-script-build-script-build").write_bytes(b"x" * 10)
    (tmp_path / "debug/other").write_bytes(b"x" * 60)

    assert baseline.build_script_share(tmp_path) == pytest.approx(0.4), "share"


@pytest.mark.parametrize("linked", ["output", "marker"])
def test_a_link_is_not_a_file_of_a_run_unit(linked: str, tmp_path: Path) -> None:
    """A link's size is not counted, and a linked marker marks no unit."""
    unit = tmp_path / "debug/build/a/0123456789abcdef"
    (unit / "fingerprint").mkdir(parents=True)
    marker = unit / "fingerprint/run-build-script-build-script-build"
    elsewhere = tmp_path / "debug/elsewhere"
    elsewhere.write_bytes(b"x" * 100)
    if linked == "marker":
        marker.symlink_to(elsewhere)
        (unit / "output").write_bytes(b"x" * 100)
    else:
        marker.write_bytes(b"x" * 100)
        (unit / "output").symlink_to(elsewhere)

    share = baseline.build_script_share(tmp_path)

    assert share == pytest.approx(0.5 if linked == "output" else 0.0), "share"
