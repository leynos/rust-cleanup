"""Check the scan boundary and count partitions over disposable declarations."""

import contextlib
import json
import tempfile
import typing as typ
from pathlib import Path
from unittest import mock

from conftest import RecordingSink, make_target
from hypothesis import event, example, given
from hypothesis import strategies as st
from scan_root_support import CONVENTIONAL_ROOTS
from test_root_substitution import _observe_walk

from rust_cleanup import cli, discovery, root_coverage, sweep_discovery
from rust_cleanup.roots import ScanRootError, select_scan_roots

if typ.TYPE_CHECKING:
    import pytest

_NAMES = st.lists(
    st.sampled_from(("top", "top/sub", "alias", "missing", "file")),
    min_size=1,
    max_size=8,
)


def _selection_record(
    home: Path, paths: tuple[Path, ...], *, explicit: bool
) -> dict[str, object]:
    """Capture pre-lock events without any walk.

    Returns
    -------
    dict[str, object]
        The selection record, including for a rejected argument.
    """
    config = home / "config.toml"
    values = [str(path) for path in paths]
    config.write_text(f"[scan]\nroots = {json.dumps(values)}\n", encoding="utf-8")
    sink = RecordingSink()
    args = values if explicit else []
    with (
        mock.patch.object(cli, "configured_event_sink", return_value=sink),
        mock.patch.object(cli, "lock_path", return_value=home / "lock"),
        mock.patch.object(
            cli,
            "advisory_lock",
            return_value=contextlib.nullcontext(enter_result=False),
        ),
    ):
        cli.main(["--config", str(config), "--dry-run", *args])
    (record,) = (r for r in sink.records if r["operation"] == "root_selection")
    return record


@given(_NAMES)
@example(["top/sub", "top", "alias", "top", "file", "missing"])
@example(["alias", "top/sub", "top"])
def test_root_partition(names: list[str]) -> None:
    """Cross-check domain counts and emitted events against the declared shapes."""
    with tempfile.TemporaryDirectory() as directory:
        home = Path(directory)
        (home / "top/sub").mkdir(parents=True)
        (home / "alias").symlink_to(home / "top")
        (home / "file").touch()
        paths = tuple(home / name for name in names)
        for explicit in (True, False):
            record = _selection_record(home, paths, explicit=explicit)
            _check_partition(names, paths, record, explicit=explicit)


def _check_partition(
    names: list[str],
    paths: tuple[Path, ...],
    record: dict[str, object],
    *,
    explicit: bool,
) -> None:
    """All real declarations share one outermost root when any are usable."""
    assert record["requested_roots"] == len(names), "lost declarations"
    assert record["origin"] == ("cli" if explicit else "config"), "lost origin"
    try:
        selection = select_scan_roots(
            explicit=paths if explicit else (),
            configured=paths,
            home=paths[0].parent,
        )
    except ScanRootError as error:
        event("refused positional input")
        first = next(n for n in names if n in {"file", "missing"})
        refusal = root_coverage.refused(len(names), error.reason)
        assert explicit, "rejected configuration"
        assert record["absent_roots"] == refusal.absent == int(first == "missing"), (
            "absence"
        )
        assert record["invalid_roots"] == refusal.invalid == int(first == "file"), (
            "invalidity"
        )
        assert record["withheld_roots"] == refusal.withheld == len(names) - 1, (
            "withheld"
        )
        assert record["roots"] == refusal.effective == 0, "accepted a rejected root"
        return
    event("accepted positional input" if explicit else "configured input")
    counts = root_coverage.selected(selection)
    usable = len(names) - names.count("missing") - names.count("file")
    assert record["roots"] == counts.effective == int(usable > 0), "wrong scope"
    assert record["absent_roots"] == counts.absent == names.count("missing"), "absence"
    assert record["invalid_roots"] == counts.invalid == names.count("file"), (
        "invalidity"
    )
    assert record["deduplicated_roots"] == counts.deduplicated == max(0, usable - 1), (
        "aliases"
    )


# What selection says of a default of each shape other than a directory.
_SKIPPED_AS = {
    "home": "unsafe-default",
    "ancestor": "unsafe-default",
    "dangling": "missing",
    "loop": "unreadable",
}


def _populate_default(home: Path, path: Path, shape: str) -> Path:
    """Create one conventional name as a directory or an alias.

    A loop is unreadable whoever runs the test: it has no canonical form.

    Returns
    -------
    Path
        The path selection names if it skips this default.
    """
    path.parent.mkdir(exist_ok=True)
    if shape == "dir":
        path.mkdir()
        return path
    links = {"home": home, "ancestor": home.parent, "dangling": home / "gone"}
    destination = links.get(shape, path)
    path.symlink_to(destination)
    return path if shape == "loop" else destination.resolve()


def _populate_defaults(home: Path, shapes: list[str]) -> dict[str, list[Path]]:
    """Create a directory or alias for each conventional name.

    Returns
    -------
    dict[str, list[Path]]
        The paths expected to be skipped, by reason, in declaration order.
    """
    skipped: dict[str, list[Path]] = {reason: [] for reason in _SKIPPED_AS.values()}
    for name, shape in zip(CONVENTIONAL_ROOTS, shapes, strict=True):
        event(shape)
        named = _populate_default(home, home / name, shape)
        if shape != "dir":
            skipped[_SKIPPED_AS[shape]].append(named)
    return skipped


@given(
    st.lists(
        st.sampled_from(("dir", "home", "ancestor", "dangling", "loop")),
        min_size=5,
        max_size=5,
    )
)
@example(["home", "dir", "dir", "ancestor", "home"])
@example(["dangling", "dir", "loop", "dangling", "home"])
def test_default_containment(shapes: list[str]) -> None:
    """Every alias encompassing home is unsafe, even when aliases repeat.

    A dangling default is reported as missing, and one that cannot be resolved
    as an inspection failure; neither costs the safe defaults.
    """
    with tempfile.TemporaryDirectory() as directory:
        home = Path(directory) / "home"
        home.mkdir()
        expected = _populate_defaults(home, shapes)
        selection = select_scan_roots(explicit=(), configured=None, home=home)
        assert not any(home.resolve().is_relative_to(r) for r in selection.roots), (
            "unsafe root"
        )
        assert len(selection.roots) == shapes.count("dir"), "lost safe defaults"
        for reason, paths in expected.items():
            assert [s.path for s in selection.skipped if s.reason == reason] == paths, (
                f"missed {reason} aliases"
            )
        assert selection.inspection_failed == ("loop" in shapes), "lost a failure"


@given(st.lists(st.integers(min_value=-1, max_value=3), max_size=8))
@example([-1, 0, 2])
def test_walk_partition(results: list[int]) -> None:
    """Use -1 for excluded holdings, zero for successful walks and positive failures."""
    roots = [Path(str(i)) for i in range(len(results))]
    scans = [
        discovery.DiscoveryScan((), max(0, n), leftovers=(root,) if n < 0 else ())
        for root, n in zip(roots, results, strict=True)
    ]
    with mock.patch.object(discovery, "scan_target_dirs", side_effect=scans):
        scan = sweep_discovery.scan_roots(roots, check=lambda _: None)
    assert scan.scanned_roots == results.count(0), "wrong completion count"
    assert scan.failed_roots == sum(n > 0 for n in results), "wrong failure count"
    assert scan.failures == sum(max(n, 0) for n in results), "lost inspection errors"


def test_parent_redirected_during_its_walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Discard the only walk when its parent changes under it and stays changed."""
    parent, other = tmp_path / "parent", tmp_path / "other"
    root = parent / "projects"
    make_target(root, "project", 1)
    replacement = make_target(other / "projects", "project", 1)

    def redirect() -> None:
        """Point the parent elsewhere within this fixture, and leave it there."""
        parent.rename(tmp_path / "moved")
        parent.symlink_to(other, target_is_directory=True)

    walked = _observe_walk(tmp_path, monkeypatch, after_root=redirect)
    scan = sweep_discovery.scan_roots((root,))
    assert walked[0] == root, walked
    assert parent.is_symlink(), "substitution was not reached"
    assert not scan.complete, scan
    assert (scan.scanned_roots, scan.failed_roots) == (0, 1), scan
    assert not scan.targets, scan
    assert not scan.base_accepted, scan
    assert replacement.is_dir(), replacement
