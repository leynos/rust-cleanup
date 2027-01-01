"""Each root that is not completely walked says why, without a path in telemetry.

The roots are changed on disk at the moment the walk first looks inside them,
and the sweep is run from the command line.
"""

import os
import typing as typ

import pytest

from rust_cleanup import cli, holding, root_walks
from rust_cleanup.root_coverage import FAULT_COUNTERS, RootFault
from tests.conftest import make_target, recorded_lines

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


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
            (_refuse, RootFault.WALK_FAILED),
            marks=pytest.mark.skipif(
                os.geteuid() == 0, reason="root may list any directory"
            ),
        ),
    ],
    ids=["redirected", "loop", "parent-linked", "missing", "walk-failed"],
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
