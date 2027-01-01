"""The query over linked subdirectories changes nothing and returns data."""

import typing as typ
from pathlib import Path

from rust_cleanup.omissions import Omission, linked_candidates

if typ.TYPE_CHECKING:
    import pytest


def test_the_query_returns_its_failures_and_leaves_its_input_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The caller decides what to prune and what to count."""
    output = tmp_path / "output"
    output.mkdir()
    (tmp_path / "target").symlink_to(output)
    (tmp_path / "locked").mkdir()
    real = Path.lstat

    def refusing(path: Path) -> object:
        """Refuse to say what ``locked`` is.

        Returns
        -------
        object
            The real answer for any other path.

        Raises
        ------
        PermissionError
            For ``locked``.
        """
        if path == tmp_path / "locked":
            raise PermissionError(13, "denied", str(path))
        return real(path)

    monkeypatch.setattr(Path, "lstat", refusing)
    dirs = ["locked", "output", "target"]

    linked = linked_candidates(tmp_path, dirs)

    assert dirs == ["locked", "output", "target"], "the input must be unchanged"
    assert linked.omissions == (Omission(tmp_path / "target", "symlink"),), (
        "the linked output must be reported"
    )
    assert [type(error) for error in linked.errors] == [PermissionError], (
        "the failure must come back as data"
    )
    assert linked.unasked == {"locked"}, "the walk must be told what to prune"
