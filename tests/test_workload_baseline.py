"""The baseline sweeps for real, so its child refuses every tree but its own.

Also how the measurement names the filesystem it ran on, keeps to its own
configuration, and records what it saw.
"""

import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs the measured child with a driver.
import sys
import types
import typing as typ

import mount_entry
import pytest
import workload_baseline as baseline

from rust_cleanup.config_loading import default_config_path, load_config

if typ.TYPE_CHECKING:
    from pathlib import Path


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


def _child(
    monkeypatch: pytest.MonkeyPatch, tree: Path, token: str, message: str
) -> None:
    """Call the script's child entry point and require a refusal."""
    words = ["workload_baseline.py", "--child", str(tree), "--token", token]
    monkeypatch.setattr(sys, "argv", words)
    with pytest.raises(ValueError, match=message):
        baseline.main()


def _refused_run(message: str) -> None:
    """Require that a measurement stops with ``message``."""
    with pytest.raises(ValueError, match=message):
        baseline.run("default")


def test_the_harness_tree_is_admitted(harness: _Harness) -> None:
    """The refusals below are not refusals of everything."""
    baseline.admit(harness.tree, harness.token, os.environ)


def test_an_outside_tree_is_refused(
    harness: _Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tree elsewhere is refused even with a marker of its own."""
    outside = tmp_path.resolve() / "outside" / "run" / "tree"
    baseline.generate(outside, 1, 1)

    _child(monkeypatch, outside, baseline.mark(outside), "not a tree the harness")

    assert not harness.swept, "the cleanup command was called"


@pytest.mark.parametrize("marker", [None, "another"], ids=["missing", "wrong"])
def test_a_tree_without_the_marker_is_refused(
    marker: str | None, harness: _Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the token the parent wrote admits the tree."""
    (harness.tree / baseline.MARKER).unlink()
    if marker is not None:
        (harness.tree / baseline.MARKER).write_text(marker, "utf-8")

    _child(monkeypatch, harness.tree, harness.token, "marker")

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
    _child(monkeypatch, harness.tree, harness.token, message)

    assert not harness.swept, "the cleanup command was called"


@pytest.mark.parametrize(
    "name", ["XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR"]
)
def test_a_directory_that_is_not_private_is_refused(
    name: str, harness: _Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The child must run on the parent's configuration and state."""
    monkeypatch.setenv(name, str(tmp_path))

    _child(monkeypatch, harness.tree, harness.token, "not the private")

    assert not harness.swept, "the cleanup command was called"


def test_a_private_configuration_naming_another_root_is_refused(
    harness: _Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The configured roots are checked again in the child."""
    config = harness.tree.parent / "xdg" / "rust-cleanup" / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text(f'[scan]\nroots = ["{tmp_path}"]\n', "utf-8")

    _child(monkeypatch, harness.tree, harness.token, "also names")

    assert not harness.swept, "the cleanup command was called"


def test_the_child_admits_what_the_parent_hands_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The parent's words and environment pass the child's refusal."""
    monkeypatch.setattr(baseline, "WORK", tmp_path / "work")
    monkeypatch.setitem(baseline.SIZES, "tiny", (1, 1))
    admitted: list[Path] = []

    def child(
        command: list[str], *, env: dict[str, str], **_: object
    ) -> types.SimpleNamespace:
        """Do what the child does before it sweeps, and no more.

        Returns
        -------
        types.SimpleNamespace
            A finished process that reports nothing.
        """
        tree, token = command[-3], command[-1]
        baseline.admit(baseline.Path(tree), token, env)
        admitted.append(baseline.Path(tree))
        return types.SimpleNamespace(stdout="{}")

    monkeypatch.setattr(baseline.subprocess, "run", child)

    baseline._sweep_once("tiny")

    assert admitted, "the parent never started its child"
    assert not admitted[0].exists(), "the parent left its tree behind"


# Run the measured child with its pre-deletion re-check replaced: it makes the
# given number of extra scans and keeps the target, so nothing is removed.
_DRIVER = """
import os, sys
from pathlib import Path
import workload_baseline as baseline
from rust_cleanup import active_build, deletion_checks, reclaim

tree, token, extra = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])

def protection(self, plan, candidate):
    for _ in range(extra):
        os.listdir(candidate.path)
    print("re-checked", file=sys.stderr)
    return deletion_checks.Protection("active-build", inspection_incomplete=True)

deletion_checks.DeletionChecks.protection = protection
# An uncertain reading of this host's processes would keep the target at
# planning, and there would be no deletion pass to measure.
active_build.ProcActiveBuildDetector.detect = lambda *_: reclaim.BuildStatus.FREE
baseline.WORK = tree.parents[1]
baseline._measure(tree, token)
"""


_RUN_FIELDS = {
    "status",
    "outcomes",
    "modes",
    "planning_scans",
    "process_scans",
    "uncertain_inspections",
    "seconds_to_first_removal",
    "seconds_total",
    "peak_rss_kib",
}
_CONTEXT_FIELDS = {"kernel", "filesystem", "cpus", "memory_gib"}


def _measured(work: Path, extra: int) -> dict[str, typ.Any]:
    """Measure a one-target tree whose deletion pass scans ``extra`` times more.

    Returns
    -------
    dict[str, typing.Any]
        What the child reported.
    """
    tree = work / "tree"
    baseline.generate(tree, 1, 1)
    child = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - this interpreter, a fixed driver.
        [sys.executable, "-c", _DRIVER, str(tree), baseline.mark(tree), str(extra)],
        capture_output=True,
        check=True,
        cwd=baseline.ROOT / "tests",
        env=baseline.environment(work / "xdg"),
        text=True,
        timeout=60,
    )
    assert "re-checked" in child.stderr, "the deletion pass never ran"
    return json.loads(child.stdout.strip().splitlines()[-1])


def test_planning_ends_when_the_deletion_pass_begins(tmp_path: Path) -> None:
    """Scans made before the first removal, but after planning, are not counted."""
    work = tmp_path.resolve() / "work"

    plain = _measured(work / "plain", 0)
    scanning = _measured(work / "scanning", 25)

    assert plain["planning_scans"] > 0, "planning was not seen"
    assert scanning["planning_scans"] == plain["planning_scans"], "counted as planning"
    assert set(plain) == _RUN_FIELDS, "the record's shape is not what is measured"
    assert plain["uncertain_inspections"] == 1, "the uncertain reading was lost"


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
    assert set(context) == _CONTEXT_FIELDS, "the record's context is not this"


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


def test_the_baseline_record_has_the_shape_the_measurement_writes() -> None:
    """A record must say what it ran on, and account for every target."""
    records = json.loads(baseline.RECORD.read_text("utf-8"))["records"]
    assert records, "nothing was recorded"
    for record in records:
        fields = "date size targets files_per_target context repeats runs"
        assert set(record) == set(fields.split()), "fields"
        assert set(record["context"]) == _CONTEXT_FIELDS, "context"
        assert record["repeats"] == len(record["runs"]) > 1, "repeats"
        for run in record["runs"]:
            assert set(run) == _RUN_FIELDS, "run fields"
            # 3 is pressure that the sweep could not resolve: the disk was full
            # before the workload was written.
            assert run["status"] in {0, 3}, "the sweep failed"
            assert run["outcomes"].get("deleted"), "nothing was removed"
            assert sum(run["outcomes"].values()) == record["targets"], "unaccounted"
            assert not [k for k in run["outcomes"] if k.startswith("failed")], run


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
    (fingerprint / "run-build-script-build-script-build").touch()
    (tmp_path / "debug/other").write_bytes(b"x" * 70)

    assert baseline.build_script_share(tmp_path) == pytest.approx(0.3), "share"
