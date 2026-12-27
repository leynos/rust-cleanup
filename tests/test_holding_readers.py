"""Asking what a tree holds changes nothing in it."""

import os
import stat
import typing as typ

import pytest
from ext4_support import requires_git
from fallback_support import partial_target
from git_repo_support import init_repository
from removal_support import make_target, stop_after_two_moves

from rust_cleanup.bounded_reads import unheeded
from rust_cleanup.discovery import scan_target_dirs
from rust_cleanup.fallback import OMIT_FALLBACK_UNREADABLE, fallback_check
from rust_cleanup.holding import (
    HOLDING_PREFIX,
    MARKER_NAME,
    is_holding,
    marker_text,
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
    stop_after_two_moves(target, monkeypatch)
    half = target / f"{HOLDING_PREFIX}half"
    half.mkdir()
    (half / MARKER_NAME).write_bytes(b"rust")
    return target


def _replace(marker: Path, kind: str, elsewhere: Path) -> None:
    """Put something else, or nothing, in the marker's place."""
    marker.unlink()
    match kind:
        case "link":
            marker.symlink_to(elsewhere)
        case "fifo":
            os.mkfifo(marker)  # No writer: a plain open of it would wait.
        case "directory":
            marker.mkdir()
        case "another-file":
            marker.write_bytes(b"not the marker")


@requires_git
@pytest.mark.parametrize(
    ("swap", "declined"),
    [
        (None, None),
        ("link", OMIT_FALLBACK_UNREADABLE),
        ("fifo", OMIT_FALLBACK_UNREADABLE),
        ("directory", OMIT_FALLBACK_UNREADABLE),
        ("another-file", None),
        ("gone", None),
    ],
    ids=["left-alone", "link", "fifo", "directory", "another-file", "gone"],
)
def test_a_marker_replaced_before_its_open_declines_unless_it_is_a_file(
    swap: str | None,
    declined: str | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Not a file declines; a file is judged by content, and gone is not ours."""
    candidate = partial_target(init_repository(tmp_path / "repo"))
    holding = candidate / "debug" / f"{HOLDING_PREFIX}left"
    holding.mkdir()
    marker = holding / MARKER_NAME
    marker.write_bytes(marker_text(holding))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.write_bytes(marker_text(holding))
    looked, opened, seen = type(marker).lstat, os.open, set()

    def swapping(path: Path) -> os.stat_result:
        """Look, and then put something else where the marker was.

        Returns
        -------
        os.stat_result
            What was there.
        """
        found = looked(path)
        if swap is None or path != marker:
            return found
        if stat.S_ISREG(found.st_mode):
            _replace(marker, swap, elsewhere)
        return found

    def noting(path: Path, flags: int, *rest: int, **named: int) -> int:
        """Open, and note which file it was.

        Returns
        -------
        int
            The descriptor.
        """
        descriptor = opened(path, flags, *rest, **named)
        seen.add(os.fstat(descriptor).st_ino)
        return descriptor

    monkeypatch.setattr(type(marker), "lstat", swapping)
    monkeypatch.setattr(os, "open", noting)

    found = fallback_check(candidate)

    assert found == declined, found
    assert elsewhere.stat().st_ino not in seen, "the link's target was opened"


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
    """Ask about every entry."""
    for entry in target.iterdir():
        is_holding(entry, unheeded)


@pytest.mark.parametrize(
    "read",
    [
        _ask_each,
        lambda target: list(
            walk_outside_holdings(target, lambda _error: None, lambda _held: None)
        ),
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
