"""The open guard sees each way of opening, and sees it renew."""

import builtins
import contextlib
import os
import typing as typ

import pytest
from open_guard_support import note_opens

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def _by_builtin_open(path: Path) -> None:
    """Read as a later reader might, without ``os.open``."""
    with builtins.open(path, "rb"):  # ruff: ignore[builtin-open] - the way under test.
        pass


def _by_descriptor(path: Path) -> None:
    """Read by a name relative to the directory's descriptor."""
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.close(os.open(path.name, os.O_RDONLY, dir_fd=directory))
    finally:
        os.close(directory)


def _by_path_open(path: Path) -> None:
    """Read through ``pathlib``, which opens by ``io.open``."""
    with path.open("rb"):
        pass


def _by_relative_name(path: Path) -> None:
    """Read by a name relative to the working directory."""
    with builtins.open(os.path.relpath(path), "rb"):  # ruff: ignore[builtin-open] - the way under test.
        pass


def _from_a_sibling(path: Path) -> None:
    """Read by a name that climbs out of another directory with ``..``."""
    elsewhere = path.parents[2] / "elsewhere"
    elsewhere.mkdir()
    with contextlib.chdir(elsewhere):
        _by_relative_name(path)


def _through_a_link(path: Path) -> None:
    """Read by a name that goes through a linked directory."""
    link = path.parents[2] / "link"
    link.symlink_to(path.parent)
    with (link / path.name).open("rb"):
        pass


@pytest.mark.parametrize(
    "read",
    [
        _by_builtin_open,
        _by_descriptor,
        _by_path_open,
        _by_relative_name,
        _from_a_sibling,
        _through_a_link,
    ],
    ids=["builtins.open", "dir_fd", "io.open", "relative", "sibling", "linked"],
)
def test_the_guard_notes_a_reader_that_forgets_the_flag(
    read: cabc.Callable[[Path], None],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each way of opening is seen, and seen to renew."""
    unit = tmp_path / "target" / "debug"
    unit.mkdir(parents=True)
    (unit / "record").write_bytes(b"x")
    monkeypatch.chdir(tmp_path)
    seen = note_opens(monkeypatch, tmp_path.resolve())

    read(unit / "record")

    assert seen == {"target/debug/record": False}, seen
