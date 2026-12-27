"""A marker recognizes one directory, and its bytes are a fixed format."""

import typing as typ

from removal_support import make_target, stop_after_two_moves
from sweep_support import inert_sweep

from rust_cleanup.bounded_reads import unheeded
from rust_cleanup.holding import HOLDING_PREFIX, MARKER_NAME, is_holding, marker_text

if typ.TYPE_CHECKING:
    from pathlib import Path

    import pytest

# Written out here so that the implementation is not its own oracle: holding
# directories outlive the version that made them.
_NAME = ".rust-cleanup-removing-0123456789abcdef"
_BYTES = b"rust-cleanup holding directory v1\n.rust-cleanup-removing-0123456789abcdef\n"


def test_the_marker_bytes_are_fixed(tmp_path: Path) -> None:
    """What is written is this, and a directory holding it is recognized."""
    holding = tmp_path / _NAME
    holding.mkdir()
    (holding / MARKER_NAME).write_bytes(_BYTES)

    assert marker_text(holding) == _BYTES, "the format is pinned"
    assert is_holding(holding, unheeded), "and it is read back"


def test_a_marker_copied_elsewhere_recognizes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A marker names the one directory it was written for."""
    holding = stop_after_two_moves(make_target(tmp_path), monkeypatch)
    copy = tmp_path / "project" / f"{HOLDING_PREFIX}copied"
    copy.mkdir()
    (copy / MARKER_NAME).write_bytes((holding / MARKER_NAME).read_bytes())
    (copy / "notes").write_text("keep", encoding="utf-8")

    outcome = inert_sweep(tmp_path, tmp_path)

    assert not is_holding(copy, unheeded), "the name inside does not match"
    assert copy not in outcome.leftovers.removed, "not taken for a stopped removal"
    assert (copy / "notes").is_file(), "left alone"
