"""Compare design §11.2's selection with cargo-sweep 0.8.0 on recorded trees.

The default tests need no cargo-sweep. Set ``RUST_CLEANUP_SWEEP_WITNESS`` to
have the pinned binary reproduce the recorded selections.
"""

import os
import shutil
import tempfile
import time
from pathlib import Path

import pytest
import upstream_corpus_support as support

MODE_VARIABLE = "RUST_CLEANUP_SWEEP_WITNESS"
# Recorded differences that the native selection has and cargo-sweep's lacks.
OURS_ONLY = {"per-unit-layout"}
TREES = pytest.mark.parametrize(
    "tree", support.CORPUS["trees"], ids=[t["name"] for t in support.CORPUS["trees"]]
)


@TREES
def test_our_selection_is_as_recorded(tree: dict, tmp_path: Path) -> None:
    """The production age rule over §11.2's groups gives the recorded set."""
    now = float(int(time.time()))  # whole seconds, so the limit is exact
    target = support.build_tree(tree, tmp_path, now)
    written = [name for name in tree["files"] if (target / name).is_file()]

    assert written == list(tree["files"]), "the tree was not written"
    assert written, "an empty tree shows nothing"
    assert support.select(target, now) == set(tree["ours_selected"]), tree["why"]


@TREES
def test_every_difference_from_upstream_is_labelled(tree: dict) -> None:
    """A unit selected by one side only names why."""
    ours = set(tree["ours_selected"])
    upstream = set(tree["upstream_selected"])
    differences = tree["differences"]

    assert ours ^ upstream == set(differences), f"unlabelled in {tree['name']}"
    for path, label in differences.items():
        assert label in support.CORPUS["labels"], label
        assert (path in ours) == (label in OURS_ONLY), f"{path}: wrong side"


def test_every_label_is_used() -> None:
    """A label that no tree shows is a claim nobody checks."""
    used = {
        label
        for tree in support.CORPUS["trees"]
        for label in tree["differences"].values()
    }

    assert used, "no difference is recorded at all"
    assert used == set(support.CORPUS["labels"]), "unused or unknown label"


def test_cargo_sweep_is_refused_outside_the_build_directory(tmp_path: Path) -> None:
    """A project elsewhere is never handed to the binary."""
    with pytest.raises(ValueError, match="only runs below"):
        support.upstream_select(tmp_path, "cargo")


@pytest.fixture
def cargo() -> str:
    """Resolve the tools of the witness, or skip or fail as the mode says.

    Returns
    -------
    str
        The ``cargo`` that cargo-sweep asks for the target directory.
    """
    mode = os.environ.get(MODE_VARIABLE)
    if not mode:
        pytest.skip(f"set {MODE_VARIABLE}=1 to run cargo-sweep")
    found = shutil.which("cargo")
    if not support.installed() or found is None:
        reason = "pinned cargo-sweep or cargo is missing: make cargo-sweep-pinned"
        if mode == "required":
            pytest.fail(reason)
        pytest.skip(reason)
    return found


@TREES
def test_cargo_sweep_selects_what_is_recorded(tree: dict, cargo: str) -> None:
    """The pinned binary reproduces the upstream set."""
    support.BUILD.mkdir(exist_ok=True)
    project = Path(tempfile.mkdtemp(prefix="sweep-witness-", dir=support.BUILD))
    support.build_tree(tree, project, float(int(time.time())))

    selected = support.upstream_select(project, cargo)

    assert selected == set(tree["upstream_selected"]), tree["why"]
    shutil.rmtree(project)
