"""Asking what a tree holds changes nothing in it."""

import typing as typ

import pytest
from removal_support import Fault, Killed, make_target, stop_at

from rust_cleanup.discovery import scan_target_dirs
from rust_cleanup.holding import (
    HOLDING_PREFIX,
    MARKER_NAME,
    is_holding,
    is_readable_holding,
    walk_outside_holdings,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def _arrange(root: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Build a target with a holding directory and a half-marked one.

    Returns
    -------
    Path
        The target.
    """
    target = make_target(root)
    stop_at(target, monkeypatch, Fault(Killed(), frozenset({3}), steps=("rename",)))
    half = target / f"{HOLDING_PREFIX}half"
    half.mkdir()
    (half / MARKER_NAME).write_bytes(b"rust")
    return target


def _state(path: Path) -> tuple[int, int, bytes]:
    """Record one path's mode, modification time and content.

    Returns
    -------
    tuple[int, int, bytes]
        The three of them.
    """
    status = path.lstat()
    content = path.read_bytes() if path.is_file() else b""
    return status.st_mode, status.st_mtime_ns, content


def _snapshot(root: Path) -> list[tuple[str, int, int, bytes]]:
    """List every path below ``root`` with its state.

    Returns
    -------
    list[tuple[str, int, int, bytes]]
        One row for each path, in name order.
    """
    return sorted((str(path), *_state(path)) for path in root.rglob("*"))


def _ask_each(target: Path) -> None:
    """Put both recognition questions to every entry."""
    for entry in target.iterdir():
        is_holding(entry)
        is_readable_holding(entry)


@pytest.mark.parametrize(
    "read",
    [
        _ask_each,
        lambda target: list(walk_outside_holdings(target, lambda _error: None, [])),
        lambda target: scan_target_dirs(target.parent),
    ],
    ids=["recognition", "walk", "discovery"],
)
def test_reading_leaves_the_tree_unchanged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    read: cabc.Callable[[Path], object],
) -> None:
    """Recognition, the walk and discovery are queries."""
    target = _arrange(tmp_path, monkeypatch)
    before = _snapshot(tmp_path)

    read(target)

    assert _snapshot(tmp_path) == before, "a query must not write"
