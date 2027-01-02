"""Keep the selected canonical scope fixed until the first root walk."""

import dataclasses
import itertools
import tempfile
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from conftest import InactiveBuilds, make_target, synthetic_identity
from hypothesis import example, given, settings
from hypothesis import strategies as st
from removal_support import contents
from test_late_scope import _arrange, _assert_removed, _during_lease
from test_root_coverage import _record

from rust_cleanup import CleanupRun, cli, discovery, root_walks, sweep, sweep_discovery
from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.statsd_endpoint import STATSD_ENDPOINT_VARIABLE

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup import CleanupOutcome
    from rust_cleanup.root_coverage import RootFault
    from rust_cleanup.roots import RootSelection

pytestmark = pytest.mark.usefixtures("isolate_xdg")


def _arguments(home: Path, source: str, path: Path) -> list[str]:
    """Select a stable explicit alias or rely on the conventional root.

    Returns
    -------
    list[str]
        Explicit config and positional choices resolve to the same directory.
    """
    if source == "builtin":
        return []
    alias = home / "alias"
    alias.symlink_to(path, target_is_directory=True)
    if source == "cli":
        return [str(alias)]
    config = home.parent / "explicit.toml"
    config.write_text('[scan]\nroots = ["~/alias"]\n', encoding="utf-8")
    return ["--config", str(config)]


def _check_origin(errors: str, source: str) -> None:
    """Make every row prove which declaration got as far as the locked sweep."""
    selected = _record(errors, "root_selection")
    assert (selected["origin"], selected["roots"]) == (source, 1), selected
    assert _record(errors, "lock")["outcome"] == "acquired", errors


def _observe_walk(
    home: Path,
    patch: pytest.MonkeyPatch,
    *,
    after_root: cabc.Callable[[], None] | None = None,
) -> list[Path]:
    """Observe the real traversal and refuse to enter a non-fixture tree.

    Returns
    -------
    list[Path]
        Canonical directories reached during this command.
    """
    real_walk = discovery.walk_outside_holdings
    walked: list[Path] = []

    def walk(
        path: Path,
        onerror: cabc.Callable[[OSError], None],
        on_holding: cabc.Callable[[Path], None],
    ) -> cabc.Iterator[tuple[Path, list[str], list[str]]]:
        """Observe the directories actually entered by discovery.

        Yields
        ------
        tuple
            The unaltered walk records, all within this private home.
        """
        assert path.resolve(strict=True).is_relative_to(home), path
        for item in real_walk(path, onerror, on_holding):
            walked.append(item[0].resolve(strict=True))
            yield item
            if after_root and len(walked) == 1:
                after_root()

    patch.setattr(discovery, "walk_outside_holdings", walk)
    return walked


@pytest.mark.parametrize(
    "selection",
    list(itertools.product(("builtin", "config", "cli"), ("Projects", ".lody/repos"))),
)
def test_selected_root_cannot_be_redirected_to_home(
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    selection: tuple[str, str],
) -> None:
    """A link installed after selection must neither widen discovery nor permit work."""
    relative = Path(selection[1])
    root = home / relative
    root.mkdir(parents=True)
    link = home / relative.parts[0]
    outside = make_target(home.joinpath(*relative.parts[1:]) / "outside", "cold", 1)
    monkeypatch.delenv(STATSD_ENDPOINT_VARIABLE, raising=False)
    real_sweep = cli.cleanup_selected_roots
    walked = _observe_walk(home, monkeypatch)
    refused = mock.Mock(return_value=False)

    def substitute(chosen: RootSelection, run: CleanupRun) -> CleanupOutcome:
        """Change only the selected directory after taking the invocation lock.

        Returns
        -------
        CleanupOutcome
            The original sweep's result with a recording, inert deletion port.
        """
        assert chosen.roots == (root,), chosen
        assert root.resolve(strict=True) == root, root
        link.rename(home.parent / "original")
        link.symlink_to(home, target_is_directory=True)
        private = dataclasses.replace(
            run,
            usage_getter=lambda _: 50.0,
            active_build_detector=InactiveBuilds(),
            identity_getter=lambda _: synthetic_identity(home),
            delete_directory=refused,
        )
        return real_sweep(chosen, private)

    monkeypatch.setattr(cli, "cleanup_selected_roots", substitute)
    status = cli.main(_arguments(home, selection[0], root))
    errors = capsys.readouterr().err
    _check_origin(errors, selection[0])
    assert link.is_symlink(), "substitution was not reached"
    assert (outside / "build.o").read_bytes() == b"cold", outside
    assert not walked, (len(walked), refused.call_count, status, refused.call_args_list)
    refused.assert_not_called()
    assert status == 1, errors
    result = _record(errors, "discovery")
    assert result["outcome"] == "incomplete", result
    assert (result["scanned_roots"], result["failed_roots"], result["scanned"]) == (
        0,
        1,
        0,
    ), result


@pytest.mark.parametrize("source", ["config", "cli"])
def test_explicit_home_alias_still_selects_home(
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    source: str,
) -> None:
    """An operator can still explicitly select a stable alias to private HOME."""
    monkeypatch.delenv(STATSD_ENDPOINT_VARIABLE, raising=False)
    target = make_target(home / "outside", "cold", 1)
    args = _arguments(home, source, home)

    monkeypatch.setattr(sweep, "usage_percent", lambda _: 50.0)
    monkeypatch.setattr(
        ProcActiveBuildDetector, "snapshot", staticmethod(InactiveBuilds)
    )
    walked = _observe_walk(home, monkeypatch)
    assert cli.main(["--dry-run", *args]) == 0, args
    assert home in walked, walked
    stream = capsys.readouterr()
    _check_origin(stream.err, source)
    assert str(target) in stream.out, stream.out
    assert (target / "build.o").exists(), target


def test_later_walk_cannot_redirect_a_completed_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Recheck earlier names after the final walk without repeating discovery."""
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    target = make_target(first, "old", 1)
    scan = discovery.scan_target_dirs
    visits = []

    def redirect(
        root: Path, *_args: object, **_kwargs: object
    ) -> discovery.DiscoveryScan:
        """Move the first root only while walking the second.

        Returns
        -------
        discovery.DiscoveryScan
            Original observations from the unchanged walk.
        """
        visits.append(root)
        if root == second:
            first.rename(tmp_path / "moved")
            first.symlink_to(tmp_path, target_is_directory=True)
        return scan(root)

    monkeypatch.setattr(discovery, "scan_target_dirs", redirect)
    result = sweep_discovery.scan_roots((first, second))
    assert visits == [first, second], visits
    assert (result.scanned_roots, result.failed_roots, result.failures) == (1, 1, 1), (
        result
    )
    assert target not in result.targets, result
    assert target not in result.base_accepted, result
    assert not result.complete, result


@settings(max_examples=16)
@example(count=3, position=0, moment="later")
@given(
    count=st.integers(2, 5),
    position=st.integers(0, 4),
    moment=st.sampled_from(("before", "end", "later")),
)
def test_changed_root_loses_its_observations(
    count: int, position: int, moment: str
) -> None:
    """A change at a generated walk boundary cannot widen the selected scope."""
    with tempfile.TemporaryDirectory() as directory:
        home = Path(directory)
        roots = [home / f"p{i}" / "projects" for i in range(count)]
        targets = {root: make_target(root, "old", 1) for root in roots}
        outside = make_target(home / "projects", "outside", 1)
        changed = roots[position % (count - int(moment == "later"))]
        expected = roots.copy()

        def replace_parent() -> None:
            """Redirect the selected name to another directory in this fixture."""
            changed.parent.rename(home / "saved")
            changed.parent.symlink_to(home, target_is_directory=True)

        scan = discovery.scan_target_dirs
        visits = []

        def observe(
            root: Path, *_args: object, **_kwargs: object
        ) -> discovery.DiscoveryScan:
            """Change the name only at the chosen boundary.

            Returns
            -------
            DiscoveryScan
                The actual private traversal.
            """
            visits.append(root)
            assert root.resolve(strict=True) == root, "widened traversal"
            if moment == "later" and root == roots[-1]:
                replace_parent()
            with pytest.MonkeyPatch.context() as patch:
                entered = _observe_walk(home, patch)
                observed = scan(root)
            assert entered == [root, targets[root].parent, targets[root]], entered
            if moment == "end" and root == changed:
                replace_parent()
            return observed

        if moment == "before":
            replace_parent()
            expected.remove(changed)
        with mock.patch.object(discovery, "scan_target_dirs", observe):
            result = sweep_discovery.scan_roots(roots)
        assert visits == expected, visits
        assert changed.parent.readlink() == home, "no redirection"
        assert not result.complete, result
        assert result.failed_roots == 1, result
        assert set(result.targets) == set(targets.values()) - {targets[changed]}, result
        assert (outside / "build.o").exists(), outside
        changed.parent.unlink()
        (home / "saved").rename(changed.parent)
        restored = sweep_discovery.scan_roots(roots)
        assert restored.complete, restored
        assert set(restored.targets) == set(targets.values()), restored


@settings(max_examples=12)
@example(kind="holding", changes=["parent", "root"])
@given(
    kind=st.sampled_from(("target", "holding")),
    changes=st.lists(
        st.sampled_from(("root", "parent", "outside")), min_size=1, max_size=3
    ),
)
def test_each_lease_rechecks_the_restored_name(
    tmp_path_factory: pytest.TempPathFactory, kind: str, changes: list[str]
) -> None:
    """Preserve the original contents through every move until a stable sweep."""
    with pytest.MonkeyPatch.context() as setup:
        root = tmp_path_factory.mktemp("lease-history")
        initial = _arrange(root, setup, kind, "parent")
        registry = LeaseRegistry(root / "registry")
        original = contents(initial.observed)
        assert original, "empty fixture"
        for change in changes:
            source = initial.roots[0] if change == "root" else initial.target.parent
            parent = root if change == "outside" else initial.roots[1]
            move = dataclasses.replace(
                initial, source=source, destination=parent / "moved"
            )
            with pytest.MonkeyPatch.context() as patch:
                _during_lease(patch, registry, move)
                result = move.sweep(registry)
            assert move.moved, change
            assert result.deleted == 0, result
            assert not result.leftovers.removed, result
            actual = move.destination / move.observed.relative_to(source)
            assert contents(actual) == original, change
            move.restore()
        _assert_removed(initial, initial.sweep(registry))


def test_direct_caller_can_select_an_alias(tmp_path: Path) -> None:
    """Resolve a stable direct alias while leaving an empty selection empty."""
    directory = tmp_path / "work"
    directory.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(directory)
    run = CleanupRun(dry_run=True, active_build_detector=InactiveBuilds())
    assert sweep.cleanup_scan_roots((alias,), run).roots == (directory,), alias
    assert not sweep.cleanup_scan_roots((), run).roots, "empty selection widened"


@pytest.mark.parametrize("redirect", [False, True])
def test_change_after_root_yield(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, redirect: bool
) -> None:
    """Reject a persistent change before checking the next selected root."""
    selected, other, last = (tmp_path / name for name in ("selected", "other", "last"))
    last.mkdir()
    original = make_target(selected, "project", 1)
    replacement = make_target(other, "project", 1)
    checked = []

    def change() -> None:
        """Redirect pending child lookups within this fixture only."""
        if redirect:
            selected.rename(tmp_path / "moved")
            selected.symlink_to(other, target_is_directory=True)

    def observing(path: Path) -> RootFault | None:
        """Observe each name check.

        Returns
        -------
        RootFault | None
            What the real check answered.
        """
        checked.append(path)
        return root_walks.root_fault(path)

    walked = _observe_walk(tmp_path, monkeypatch, after_root=change)
    scan = sweep_discovery.scan_roots((selected, last), check=observing)
    assert walked[0] == selected, walked
    assert last in walked, walked
    assert checked[:3] == [selected, selected, last], checked
    assert selected.is_symlink() == redirect, selected
    assert scan.failed_roots == int(redirect), scan
    assert scan.targets == (() if redirect else (original,)), scan
    assert scan.base_accepted == frozenset(scan.targets), scan
    assert replacement.is_dir(), replacement
