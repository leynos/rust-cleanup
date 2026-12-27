"""The open guard sees each way of opening, and sees it renew."""

import builtins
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


@pytest.mark.parametrize(
    "read",
    [_by_builtin_open, _by_descriptor, _by_path_open, _by_relative_name],
    ids=["builtins.open", "dir_fd", "io.open", "relative"],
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
