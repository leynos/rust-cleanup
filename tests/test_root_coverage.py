"""Run the real CLI against a disposable home and assert bounded root counts."""

import contextlib
from pathlib import Path
from unittest import mock

import pytest
import pytest_bdd
from conftest import InactiveBuilds, make_target, recorded_lines
from scan_root_support import CONVENTIONAL_ROOTS
from syrupy.assertion import SnapshotAssertion

from rust_cleanup import cli, discovery, holding, scan_root_expressions, sweep
from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.roots import select_scan_roots

pytest_bdd.scenarios("features/root_coverage.feature")


@pytest.fixture(autouse=True)
def _isolate_xdg(
    isolate_xdg: None,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Avoid host state and disk pressure in the real command."""
    monkeypatch.setattr(sweep, "usage_percent", lambda _: 50.0)
    monkeypatch.setattr(
        ProcActiveBuildDetector, "snapshot", staticmethod(InactiveBuilds)
    )


@pytest_bdd.given(
    "a home with output under all five defaults", target_fixture="targets"
)
def conventional(home: Path) -> list[Path]:
    """Build five marked targets.

    Returns
    -------
    list[Path]
        Expected target paths in discovery order.
    """
    return [make_target(home / name, "project", 1) for name in CONVENTIONAL_ROOTS]


def _run_defaults(*switches: str) -> None:
    """Require success with the five fallback roots and the given switches."""
    assert cli.main(list(switches)) == 0, switches


@pytest_bdd.when("the operator previews cleanup without roots")
def preview() -> None:
    """Invoke the real default selector."""
    _run_defaults("--dry-run")


def _record(stderr: str, operation: str) -> dict[str, object]:
    """Find an operation's single completed record.

    Returns
    -------
    dict[str, object]
        Fields emitted by the operation.
    """
    (record,) = (
        item
        for item in recorded_lines(stderr)
        if item["operation"] == operation and item["lifecycle"] == "finish"
    )
    return record


@pytest_bdd.then("five roots and five targets are scanned")
def all_scanned(
    targets: list[Path], capsys: pytest.CaptureFixture[str], snapshot: SnapshotAssertion
) -> None:
    """Require distinct planned targets and matching human and event counts."""
    output = capsys.readouterr()
    assert all(str(path) in output.out and path.exists() for path in targets), (
        "the preview must include and preserve every marked target"
    )
    selected = _record(output.err, "root_selection")
    walked = _record(output.err, "discovery")
    assert selected["origin"] == "builtin", "unexpected configuration"
    assert selected["requested_roots"] == selected["roots"] == 5, "wrong selection"
    assert walked["scanned_roots"] == walked["scanned"] == 5, "incomplete preview"
    lines = [line for line in output.err.splitlines() if line.startswith("Scan roots")]
    assert len(lines) == 2, "missing root summary"
    assert lines == snapshot, "operator summary changed"


@pytest_bdd.when("the operator previews cleanup with an empty root list")
def empty_scope(home: Path) -> None:
    """Choose an explicitly empty list even with five available defaults."""
    config = home / "config.toml"
    config.write_text("[scan]\nroots = []\n", encoding="utf-8")
    assert cli.main(["--dry-run", "--config", str(config)]) == 0, "preview failed"


@pytest_bdd.then("no root or target is scanned")
def none_scanned(capsys: pytest.CaptureFixture[str]) -> None:
    """Keep an empty managed scope empty."""
    stderr = capsys.readouterr().err
    selected = _record(stderr, "root_selection")
    walked = _record(stderr, "discovery")
    assert selected["origin"] == "config", "lost configuration"
    assert selected["requested_roots"] == selected["roots"] == 0, "scope widened"
    assert walked["scanned_roots"] == walked["scanned"] == 0, "unexpected scan"


@pytest_bdd.given("two roots with two failures in one", target_fixture="pair")
def two_roots(home: Path) -> list[Path]:
    """Give each root an otherwise removable target.

    Returns
    -------
    list[Path]
        Root directories to pass on the command line.
    """
    roots = [home / "a", home / "b"]
    for root in roots:
        make_target(root, "project", 1)
    return roots


@pytest_bdd.when("the operator runs cleanup on both")
def incomplete_scan(pair: list[Path]) -> None:
    """Expose two inspection errors beside a completely scanned root."""
    complete = discovery.scan_target_dirs(pair[0])
    with mock.patch.object(
        discovery,
        "scan_target_dirs",
        side_effect=[complete, discovery.DiscoveryScan((), 2)],
    ):
        assert cli.main([str(path) for path in pair]) == 1, "incomplete scan succeeded"


@pytest_bdd.then("one root succeeds and neither loses output")
def refused(pair: list[Path], capsys: pytest.CaptureFixture[str]) -> None:
    """Neither two inspections nor one detected target count as two walks."""
    output = capsys.readouterr()
    walked = _record(output.err, "discovery")
    assert walked["failed"] == 2, "lost inspection failures"
    assert walked["scanned_roots"] == walked["failed_roots"] == 1, "wrong totals"
    assert "Scan roots scanned=1 failed=1" in output.err, "partial walk hidden"
    assert all((p / "project/target/build.o").exists() for p in pair), "removed output"


def test_decline_default_alias_to_home(home: Path) -> None:
    """A conventional name may never select the whole home directory."""
    (home / "work").symlink_to(home)
    (home / "Projects").mkdir()
    selection = select_scan_roots(explicit=(), configured=None, home=home)
    assert selection.roots == (home / "Projects",), "walk widened to home"
    assert "unsafe-default" in {s.reason for s in selection.skipped}, "silent skip"


def _unreached_selection(stderr: str) -> dict[str, object]:
    """Reject walk counts on an early exit, such as lock contention.

    Returns
    -------
    dict[str, object]
        The selection that did not reach discovery.
    """
    assert "scanned_roots" not in stderr, "unreached scope counted"
    assert "Scan roots scanned=" not in stderr, "unreached scope reported"
    return _record(stderr, "root_selection")


def test_aliases_and_lock_contention(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Do not count a selected root as walked if the lock was refused."""
    alias = home / "alias"
    alias.symlink_to(home)
    (home / "child").mkdir()
    with mock.patch.object(
        cli, "advisory_lock", return_value=contextlib.nullcontext(enter_result=False)
    ):
        assert cli.main([str(home), str(alias), str(home / "child")]) == 0, (
            "lock failed"
        )
    selected = _unreached_selection(capsys.readouterr().err)
    assert selected["origin"] == "cli", "lost explicit source"
    assert selected["requested_roots"] == 3, "lost explicit alias"
    assert selected["deduplicated_roots"] == 2, "lost nested or duplicate root"
    assert selected["roots"] == 1, "incorrect effective count"


def test_unreadable_configuration_is_not_a_partial_success(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Keep absence, invalidity and a refused sweep distinguishable."""
    loop = home / "loop"
    loop.symlink_to(loop)
    config = home / "config.toml"
    config.write_text(
        '[scan]\nroots = ["~/loop", "~/missing", "~/config.toml", "~"]\n',
        encoding="utf-8",
    )
    with mock.patch.object(cli, "advisory_lock") as lock:
        assert cli.main(["--config", str(config)]) == 1, "inspection failure hidden"
        lock.assert_not_called()
    selected = _unreached_selection(capsys.readouterr().err)
    assert selected["absent_roots"] == 1, "missing path lost"
    assert selected["invalid_roots"] == 2, "loop or ordinary file lost"
    assert selected["outcome"] == "failed", "inspection failure suppressed"


def test_wider_scope_preserves_scratch_and_other_output(home: Path) -> None:
    """Reclaim a cold target beside source and non-Cargo sentinels only."""
    source = make_target(home / "scratch", "sources", 1)
    (source / "Cargo.toml").touch()
    unknown = home / "scratch" / "notes"
    unknown.write_text("retain", encoding="utf-8")
    outside = make_target(home / "outside", "project", 1)
    cold = make_target(home / "work", "project", 1)
    assert cli.main([]) == 0, "cleanup failed"
    assert not cold.exists(), "cold control survived"
    assert (source / "build.o").exists(), "source tree lost"
    assert unknown.read_text(encoding="utf-8") == "retain", "ordinary scratch changed"
    assert (outside / "build.o").exists(), "other project lost"


@pytest.mark.parametrize("missing", [True, False], ids=["absent", "ordinary-file"])
def test_invalid_explicit_selection_stops_at_first_failure(
    home: Path, capsys: pytest.CaptureFixture[str], *, missing: bool
) -> None:
    """Report one known rejection and withhold the rest before loading config."""
    invalid = home / "bad"
    if not missing:
        invalid.touch()
    with (
        mock.patch.object(cli, "load_config") as load,
        mock.patch.object(cli, "advisory_lock") as lock,
    ):
        status = cli.main([str(home), str(invalid), str(home / "unexamined")])
    assert status == 1, "invalid input accepted"
    lock.assert_not_called()
    load.assert_not_called()
    stderr = capsys.readouterr().err
    selected = _unreached_selection(stderr)
    assert selected["origin"] == "cli", "invalid explicit selection lost"
    assert selected["outcome"] == "failed", "rejected selection reported success"
    assert selected["requested_roots"] == 3, "argument count changed"
    assert selected["roots"] == 0, "refused inputs became effective"
    assert selected["absent_roots"] == int(missing), "misclassified absence"
    assert selected["invalid_roots"] == int(not missing), "misclassified invalidity"
    assert selected["withheld_roots"] == 2, "unexamined entries were classified"
    assert "Scan roots origin=cli requested=3 effective=0" in stderr, "missing summary"


@pytest_bdd.when("the operator previews cleanup with the former defaults")
def former_defaults() -> None:
    """Seed the legacy declarations without overriding fallback selection."""
    with mock.patch.object(
        scan_root_expressions,
        "DEFAULT_SCAN_ROOT_EXPRESSIONS",
        ("~/.lody/repos", "~/Projects"),
    ):
        preview()


@pytest_bdd.then("only the first two targets appear in the preview")
def only_two(targets: list[Path], capsys: pytest.CaptureFixture[str]) -> None:
    """Demonstrate the original coverage gap against the same five outputs."""
    output = capsys.readouterr()
    selected = _record(output.err, "root_selection")
    walked = _record(output.err, "discovery")
    assert selected["origin"] == "builtin", "overrode the fallback"
    assert selected["requested_roots"] == 2, "failed to seed the former defaults"
    assert walked["scanned_roots"] == walked["scanned"] == 2, "wrong coverage"
    assert [p for p in targets if str(p) in output.out] == targets[:2], "wrong scope"
    assert all(p.exists() for p in targets), "preview removed a target"


@pytest.mark.parametrize("builtin", [True, False])
def test_holding_root_is_neither_walked_nor_failed(
    home: Path, capsys: pytest.CaptureFixture[str], *, builtin: bool
) -> None:
    """An excluded holding root differs from a walk containing a holding."""
    ordinary = home / "Projects"
    aside = home / "detached/.rust-cleanup-removing-1"
    for path in (aside, ordinary / ".rust-cleanup-removing-2"):
        path.mkdir(parents=True)
        (path / holding.MARKER_NAME).write_bytes(holding.marker_text(path))
    buried = make_target(aside, "hidden", 1)
    (home / "work").symlink_to(aside)
    assert cli.main([] if builtin else [str(aside), str(ordinary)]) == 0, "failed"
    stderr = capsys.readouterr().err
    walked = _record(stderr, "discovery")
    assert (buried / "build.o").exists(), "removed protected output"
    assert walked["roots"] == 2, "lost a selected root"
    assert walked["scanned_roots"] == 1, "counted an excluded holding as walked"
    assert walked["failed_roots"] == walked["failed"] == walked["scanned"] == 0, (
        "a holding exclusion must neither fail nor discover targets"
    )
    assert "Scan roots scanned=1 failed=0" in stderr, "incorrect human coverage"


def test_home_inspection_failure(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed safety check withholds every usable default without side effects."""
    projects = home / "Projects"
    projects.mkdir()
    resolve = Path.resolve

    def resolve_except_home(path: Path, *, strict: bool = False) -> Path:
        """Simulate lost access during the final home boundary check.

        Returns
        -------
        Path
            The ordinary resolution for every other call.

        Raises
        ------
        PermissionError
            On strict inspection of the home directory.
        """
        if path == home and strict:
            raise PermissionError
        return resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_except_home)
    selection = select_scan_roots(explicit=(), configured=None, home=home)
    assert selection.inspection_failed, "lost home inspection failure"
    assert not selection.roots, "unsafe scope"
    assert len(selection.skipped) == 5, "incomplete accounting"
    assert list(home.rglob("*")) == [projects], "selection wrote state"


@pytest.mark.parametrize("root", CONVENTIONAL_ROOTS)
def test_custody_pending_under_each_default(
    root: str, home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A real pending link vetoes the same target until custody ends."""
    registry = LeaseRegistry()
    assert registry.directory.is_relative_to(tmp_path), "unconfined registry"
    targets = {
        name: make_target(home / name, "crate", 1) for name in CONVENTIONAL_ROOTS
    }
    protected = targets.pop(root)
    status, handle = registry.try_exclusive(protected)
    assert status is LeaseStatus.ACQUIRED, "setup refused"
    assert handle is not None, "setup lost the lock"
    handle.release()
    (lock,) = registry.directory.glob("*.lock")
    fence = lock.with_suffix(".pending")
    fence.hardlink_to(lock)
    assert registry.inspect(protected) is LeaseStatus.FENCED, "missing fence"

    _run_defaults("--artefacts")
    observed = capsys.readouterr()
    assert _record(observed.err, "discovery")["scanned_roots"] == 5, "missing root"
    assert (protected / "build.o").read_bytes() == b"crate", "lost output"
    assert not any(path.exists() for path in targets.values()), "surviving control"
    fence.unlink()
    _run_defaults("--artefacts")
    assert not protected.exists(), "target still vetoed after custody ended"
