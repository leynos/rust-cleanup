"""Run the command while a real directory is removed during its scan."""

from pathlib import Path

import pytest
import pytest_bdd

from rust_cleanup import cli
from tests.conftest import InactiveBuilds, make_target, recorded_lines
from tests.test_vanished_directories import _remove_once_listed, _tree

pytest_bdd.scenarios("features/vanished_directories.feature")

type Tree = tuple[Path, Path, Path]


def _sweep(
    capsys: pytest.CaptureFixture[str], *roots: Path
) -> tuple[int, dict[str, object]]:
    """Sweep the roots as a half-full disk.

    Returns
    -------
    tuple[int, dict[str, object]]
        The exit status and the completed discovery event.
    """
    status = cli.main(
        ["--verbose", *map(str, roots)],
        usage_getter=lambda _: 50.0,
        active_build_detector=InactiveBuilds(),
    )
    (finish,) = (
        record
        for record in recorded_lines(capsys.readouterr().err)
        if record["operation"] == "discovery" and record["lifecycle"] == "finish"
    )
    return status, finish


@pytest_bdd.given(
    "a root holding a short-lived directory and a cold target", target_fixture="tree"
)
def first_root(tmp_path: Path) -> Tree:
    """Build the root, its short-lived directory and its target.

    Returns
    -------
    Tree
        The three paths.
    """
    return _tree(tmp_path)


@pytest_bdd.given("a second root holding another cold target", target_fixture="other")
def second_root(tmp_path: Path) -> Path:
    """Give the sweep a target outside the first root.

    Returns
    -------
    Path
        The target, two levels below its own root.
    """
    return make_target(tmp_path / "other", "kept", 1.0)


@pytest_bdd.when(
    "the short-lived directory is removed during the sweep", target_fixture="swept"
)
def lose_subdirectory(
    tree: Tree, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, object]]:
    """Remove it once the walk has listed its name.

    Returns
    -------
    tuple[int, dict[str, object]]
        The exit status and the discovery event.
    """
    root, brief, _ = tree
    _remove_once_listed(monkeypatch, brief, brief)
    return _sweep(capsys, root)


@pytest_bdd.when("the first root is removed during the sweep", target_fixture="swept")
def lose_root(
    tree: Tree,
    other: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> tuple[int, dict[str, object]]:
    """Remove the whole first root while it is being walked.

    Returns
    -------
    tuple[int, dict[str, object]]
        The exit status and the discovery event.
    """
    root, brief, _ = tree
    _remove_once_listed(monkeypatch, brief, root)
    return _sweep(capsys, root, other.parents[1])


@pytest_bdd.then("the sweep succeeds and deletes the cold target")
def deleted_past_it(tree: Tree, swept: tuple[int, dict[str, object]]) -> None:
    """Count the removal, and do not treat it as a failed inspection."""
    status, finish = swept
    assert status == 0, "a vanished directory must not fail the sweep"
    assert (finish["vanished"], finish["failed"]) == (1, 0), "miscounted"
    assert not tree[2].exists(), "the other candidate must be deleted"


@pytest_bdd.then("the sweep fails and deletes nothing")
def refused(other: Path, swept: tuple[int, dict[str, object]]) -> None:
    """Refuse the sweep for every root when one is lost."""
    status, finish = swept
    assert status == 1, "a lost root must fail the sweep"
    assert finish["failed_roots"] == finish["scanned_roots"] == 1, "wrong coverage"
    assert (other / "build.o").exists(), "nothing may be deleted"
