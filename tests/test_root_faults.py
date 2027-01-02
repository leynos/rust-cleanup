"""Each root that is not completely walked says why, without a path in telemetry.

The roots are changed on disk at the moment the walk first looks inside them,
and the sweep is run from the command line.
"""

import errno
import os
import typing as typ
from pathlib import Path

import pytest

from rust_cleanup import cli, holding, root_walks
from rust_cleanup.errors import UninspectedSelectionError
from rust_cleanup.root_coverage import FAULT_COUNTERS, RootFault
from rust_cleanup.roots import select_scan_roots
from rust_cleanup.run import CleanupRun
from rust_cleanup.sweep import cleanup_selected_roots
from tests.conftest import InactiveBuilds, make_target, recorded_lines

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _remove(root: Path, spare: Path) -> None:
    """Move the root away."""
    root.rename(spare / "moved")


def _linked_away(path: Path, spare: Path, destination: Path) -> None:
    """Move ``path`` away and leave a link to ``destination`` in its place."""
    _remove(path, spare)
    path.symlink_to(destination, target_is_directory=True)


def _redirect(root: Path, spare: Path) -> None:
    """Leave a link where the root was."""
    _linked_away(root, spare, spare / "moved")


def _loop(root: Path, spare: Path) -> None:
    """Leave a link to itself where the root was."""
    _linked_away(root, spare, root)


def _link_parent(root: Path, spare: Path) -> None:
    """Leave a link where the root's parent was."""
    _linked_away(root.parent, spare, spare / "moved")


def _seal_parent(root: Path, _: Path) -> None:
    """Take away the right to look below the root's parent."""
    root.parent.chmod(0)


def _refuse(root: Path, _: Path) -> None:
    """Make one directory inside the root unreadable."""
    (root / "brief").chmod(0)


def _changed_mid_walk(
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
    change: cabc.Callable[[Path, Path], None],
    spare: Path,
) -> None:
    """Apply ``change`` as the walk, having listed ``brief``, checks it."""
    real = holding.is_holding

    def changing(path: Path) -> bool:
        """Change the tree between two steps of the walk.

        Returns
        -------
        bool
            What the real check answered.
        """
        held = real(path)
        if path == root / "brief":
            change(root, spare)
        return held

    monkeypatch.setattr(holding, "is_holding", changing)


@pytest.mark.parametrize(
    "case",
    [
        (_redirect, RootFault.REDIRECTED),
        (_loop, RootFault.REDIRECTED),
        (_link_parent, RootFault.PARENT_LINKED),
        (_remove, RootFault.MISSING),
        pytest.param(
            (_seal_parent, RootFault.UNINSPECTABLE),
            marks=pytest.mark.skipif(
                os.geteuid() == 0, reason="root may search any directory"
            ),
        ),
        pytest.param(
            (_refuse, RootFault.WALK_FAILED),
            marks=pytest.mark.skipif(
                os.geteuid() == 0, reason="root may list any directory"
            ),
        ),
    ],
    ids=[
        "redirected",
        "loop",
        "parent-linked",
        "missing",
        "uninspectable",
        "walk-failed",
    ],
)
def test_a_failed_root_is_named_with_its_reason(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: tuple[cabc.Callable[[Path, Path], None], RootFault],
) -> None:
    """The warning names the root; the event counts the reason only."""
    change, fault = case
    root, spare = tmp_path / "parent" / "root", tmp_path / "spare"
    (root / "brief").mkdir(parents=True)
    spare.mkdir()
    make_target(root, "kept", 1.0)
    _changed_mid_walk(monkeypatch, root, change, spare)

    try:
        status = cli.main(["--dry-run", str(root)], usage_getter=lambda _: 50.0)
    finally:
        if fault is RootFault.UNINSPECTABLE:
            root.parent.chmod(0o755)
        if fault is RootFault.WALK_FAILED:
            (root / "brief").chmod(0o755)

    stderr = capsys.readouterr().err
    discovery = next(
        record
        for record in recorded_lines(stderr)
        if record["operation"] == "discovery"
    )
    counted = {
        key: discovery[key] for key in FAULT_COUNTERS.values() if key in discovery
    }
    assert status == 1, "an unwalked root must fail the sweep"
    assert counted == {FAULT_COUNTERS[fault]: 1}, "the event must count the reason"
    assert str(root) not in str(discovery), "the event must not name the path"
    assert (
        f"Warning: scan root {root} was not completely walked ({fault})"
        in stderr.splitlines()
    ), "the operator must be told which root and why"


def test_a_name_that_leads_to_itself_has_no_fault(tmp_path: Path) -> None:
    """The control for the reasons above."""
    assert root_walks.root_fault(tmp_path) is None, "an ordinary directory is sound"


def _failing_lstat(
    monkeypatch: pytest.MonkeyPatch, refused: Path, code: int
) -> None:
    """Make every ``lstat`` of ``refused`` raise the error for ``code``."""
    real = Path.lstat

    def lstat(path: Path) -> os.stat_result:
        """Fail for the one path, as a filesystem would.

        Returns
        -------
        os.stat_result
            What the real call answered for any other path.

        Raises
        ------
        OSError
            For the refused path.
        """
        if path == refused:
            raise OSError(code, os.strerror(code), str(path))
        return real(path)

    monkeypatch.setattr(Path, "lstat", lstat)


@pytest.mark.parametrize("where", ["root", "parent"])
@pytest.mark.parametrize(
    "case",
    [
        (errno.EACCES, RootFault.UNINSPECTABLE),
        (errno.EIO, RootFault.UNINSPECTABLE),
        (errno.ENOENT, RootFault.MISSING),
        (errno.ENOTDIR, RootFault.MISSING),
    ],
    ids=["denied", "io", "absent", "not-a-directory"],
)
def test_an_inspection_error_is_not_mistaken_for_absence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    where: str,
    case: tuple[int, RootFault],
) -> None:
    """Holds even for a superuser, whom permission bits do not stop."""
    code, fault = case
    root = tmp_path / "parent" / "root"
    root.mkdir(parents=True)
    _failing_lstat(monkeypatch, root if where == "root" else root.parent, code)

    assert root_walks.root_fault(root) is fault, "wrong reason for the error"


def test_a_root_replaced_by_a_file_is_missing(tmp_path: Path) -> None:
    """The name leads to something that cannot be walked."""
    root = tmp_path / "root"
    root.write_text("", encoding="utf-8")

    assert root_walks.root_fault(root) is RootFault.MISSING, "a file is no root"


@pytest.mark.parametrize("dry_run", [False, True], ids=["sweep", "dry-run"])
def test_the_library_sweep_refuses_a_selection_it_could_not_inspect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, dry_run: bool
) -> None:
    """Nothing is walked or deleted, though another root holds a cold target."""
    other, loop = tmp_path / "other", tmp_path / "loop"
    target = make_target(other, "project", 1.0)
    loop.symlink_to(loop)  # uninspectable whoever runs the test
    selection = select_scan_roots(
        explicit=(), configured=(loop, other), home=tmp_path / "home"
    )
    events: list[object] = []
    run = CleanupRun(
        dry_run=dry_run,
        usage_getter=lambda _: 99.0,
        active_build_detector=InactiveBuilds(),
    )

    monkeypatch.setattr(
        "rust_cleanup.discovery.scan_target_dirs",
        lambda *args, **_: events.append(args),
    )
    with pytest.raises(UninspectedSelectionError, match="could not be inspected"):
        cleanup_selected_roots(selection, run)

    assert selection.roots == (other.resolve(),), "the fixture lost its good root"
    assert not events, "a refused selection was walked"
    assert target.is_dir(), "a refused selection deleted a target"


def test_the_refused_target_is_otherwise_deleted(tmp_path: Path) -> None:
    """The control: the same tree without the loop is reclaimed."""
    other = tmp_path / "other"
    target = make_target(other, "project", 1.0)
    selection = select_scan_roots(
        explicit=(), configured=(other,), home=tmp_path / "home"
    )

    cleanup_selected_roots(
        selection,
        CleanupRun(
            usage_getter=lambda _: 99.0, active_build_detector=InactiveBuilds()
        ),
    )

    assert not target.exists(), "the refusal test's target was never at risk"
