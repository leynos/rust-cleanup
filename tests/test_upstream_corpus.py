"""Compare design §11.2's selection with cargo-sweep 0.8.0 on recorded trees.

The default tests need no cargo-sweep. Set ``RUST_CLEANUP_SWEEP_WITNESS`` to
have the pinned binary reproduce the recorded selections.
"""

import hashlib
import io
import os
import shutil
import tarfile
import tempfile
import time
import typing as typ
from pathlib import Path

import pytest
import upstream_corpus_support as support

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from cmd_mox import CmdMox, Invocation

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


@pytest.fixture
def project() -> cabc.Iterator[Path]:
    """Lend a directory below ``build/``, where cargo-sweep may run.

    Yields
    ------
    Path
        The directory, removed however the case ends.
    """
    support.BUILD.mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="sweep-witness-", dir=support.BUILD))
    try:
        yield directory
    finally:
        shutil.rmtree(directory)


@TREES
def test_cargo_sweep_selects_what_is_recorded(
    tree: dict, cargo: str, project: Path
) -> None:
    """The pinned binary reproduces the upstream set."""
    support.build_tree(tree, project, float(int(time.time())))

    selected = support.upstream_select(project, cargo)

    assert selected == set(tree["upstream_selected"]), tree["why"]


@pytest.fixture
def build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Give the installer a throwaway build directory and a local crate.

    Returns
    -------
    Path
        The build directory.
    """
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:gz") as archive:
        archive.addfile(tarfile.TarInfo("package/Cargo.toml"))
    crate = packed.getvalue()
    monkeypatch.setitem(support.PINNED, "sha256", hashlib.sha256(crate).hexdigest())
    monkeypatch.setattr(support, "BUILD", tmp_path)
    monkeypatch.setattr(support, "BINARY", tmp_path / "cargo-sweep/bin/cargo-sweep")
    monkeypatch.setattr(support, "_STAMP", tmp_path / "cargo-sweep/sha256")
    fetch = "urllib.request.urlopen"
    monkeypatch.setattr(fetch, lambda *_, **__: io.BytesIO(crate))
    return tmp_path


@pytest.mark.parametrize("status", [0, 101], ids=["builds", "fails"])
def test_the_installer_stamps_only_what_cargo_built(
    status: int, build: Path, cmd_mox: CmdMox
) -> None:
    """The pinned crate goes to ``cargo install``, whose failure is the caller's."""
    asked: list[list[str]] = []

    def cargo(invocation: Invocation) -> tuple[str, str, int]:
        """Stand in for ``cargo install``, which makes its root.

        Returns
        -------
        tuple[str, str, int]
            A finished build.
        """
        asked.append(list(invocation.args))
        (build / "cargo-sweep").mkdir(exist_ok=True)
        return "", "", status

    cmd_mox.stub("cargo").runs(cargo)

    if status:
        with pytest.raises(RuntimeError, match="exit 101"):
            support.install()
    else:
        support.install()

    source = build / "cargo-sweep-source"
    words = [
        "install",
        "--locked",
        "--force",
        f"--path={source}/cargo-sweep-{support.PINNED['version']}",
        f"--root={build / 'cargo-sweep'}",
        f"--target-dir={build / 'cargo-sweep-target'}",
    ]
    assert asked == [words], "cargo was asked for something else"
    assert support._STAMP.is_file() == (not status), "stamped wrongly"
    assert not source.exists(), "the unpacked crate was left behind"
