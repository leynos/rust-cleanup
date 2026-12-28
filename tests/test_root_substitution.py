"""Keep the selected canonical scope fixed until the first root walk."""

import dataclasses
import itertools
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from conftest import InactiveBuilds, make_target, synthetic_identity
from test_root_coverage import _record

from rust_cleanup import cli, discovery, sweep, sweep_discovery
from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.statsd_endpoint import STATSD_ENDPOINT_VARIABLE

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup import CleanupOutcome, CleanupRun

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


def _observe_walk(home: Path, patch: pytest.MonkeyPatch) -> list[Path]:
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
    real_sweep = cli.cleanup_scan_roots
    walked = _observe_walk(home, monkeypatch)
    refused = mock.Mock(return_value=False)

    def substitute(roots: tuple[Path, ...], run: CleanupRun) -> CleanupOutcome:
        """Change only the selected directory after taking the invocation lock.

        Returns
        -------
        CleanupOutcome
            The original sweep's result with a recording, inert deletion port.
        """
        assert roots == (root,), roots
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
        return real_sweep(roots, private)

    monkeypatch.setattr(cli, "cleanup_scan_roots", substitute)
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
