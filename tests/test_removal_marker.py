"""The marker is whole, and durable by name, before anything moves in."""

import errno
import os
import shutil
import typing as typ

import pytest
from removal_support import (
    Fault,
    Killed,
    contents,
    held,
    make_target,
    opened,
    stop_at,
)

from rust_cleanup import CleanupError
from rust_cleanup.bounded_reads import unheeded
from rust_cleanup.holding import MARKER_NAME, is_holding, marker_text
from rust_cleanup.removal import delete_directory

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("code", [errno.ENOSPC, errno.EDQUOT])
def test_a_full_disk_at_the_marker_sync_frees_space(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """Delayed allocation may first report a full disk there, before any move."""
    target = make_target(tmp_path)
    Fault(OSError(code, "full"), frozenset({1}), steps=("fsync",)).install(monkeypatch)
    freed: list[str] = []
    real = shutil.rmtree

    def remove_tree(path: Path) -> None:
        """Note what is freed."""
        freed.append(path.name)
        real(path)

    monkeypatch.setattr(shutil, "rmtree", remove_tree)

    assert delete_directory(target) is True, "the retry had room"
    assert "incremental" in freed, "space was freed before trying again"


def test_a_marker_written_in_pieces_is_completed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A short write is continued, not mistaken for a full disk."""
    target = make_target(tmp_path)
    write = os.write
    monkeypatch.setattr(os, "write", lambda fd, data: write(fd, data[:5]))

    stop_at(target, monkeypatch, Fault(Killed(), frozenset({1}), steps=("rename",)))

    (holding,) = held(target)
    assert is_holding(holding, unheeded), "a short write is continued"
    assert (holding / MARKER_NAME).read_bytes() == marker_text(holding), "whole"


@pytest.mark.parametrize(
    "outcome", [0, errno.EIO], ids=["writes-nothing", "input-output-error"]
)
def test_a_marker_that_cannot_be_written_fails_and_moves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: int
) -> None:
    """The real reason is reported and no space is freed on a guess."""
    target = make_target(tmp_path)
    before = contents(target)

    def write(_descriptor: int, _data: bytes) -> int:
        """Write nothing, with or without saying why.

        Returns
        -------
        int
            Zero.

        Raises
        ------
        OSError
            When a number was asked for.
        """
        if outcome:
            raise OSError(outcome, os.strerror(outcome))
        return 0

    monkeypatch.setattr(os, "write", write)

    with pytest.raises(CleanupError) as raised:
        delete_directory(target)

    assert "No space" not in str(raised.value), "no full disk is invented"
    assert contents(target) == before, "nothing moved or was freed"


def test_the_marker_and_both_names_are_durable_before_the_first_move(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A power loss that keeps a move must keep what recognizes it.

    What a sync of a directory makes durable is the entries it holds then, so
    the entries are noted at each sync and read back at the first rename.
    """
    target = make_target(tmp_path)
    steps: list[Path] = []
    durable: dict[Path, set[str]] = {}
    fsync, rename = os.fsync, os.rename

    def sync(descriptor: int) -> None:
        """Note what is synced."""
        path = opened(descriptor)
        steps.append(path)
        if path.is_dir():
            durable[path] = {entry.name for entry in path.iterdir()}
        fsync(descriptor)

    def move(source: Path, destination: Path) -> None:
        """Stop at the first rename.

        Raises
        ------
        Killed
            Always.
        """
        rename(source, destination)
        raise Killed

    monkeypatch.setattr(os, "fsync", sync)
    monkeypatch.setattr(os, "rename", move)

    with pytest.raises(Killed):
        delete_directory(target)

    (holding,) = held(target)
    expected = [holding / MARKER_NAME, holding, target]
    assert steps == expected, "the file, then each directory that names what is above"
    assert MARKER_NAME in durable[holding], "the marker's entry is durable"
    assert holding.name in durable[target], "the holding directory's entry is durable"


@pytest.mark.parametrize("code", [errno.ENOSPC, errno.EDQUOT])
@pytest.mark.parametrize("call", [2, 3], ids=["holding", "target"])
def test_a_full_disk_at_a_directory_sync_before_moves_frees_space(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, call: int, code: int
) -> None:
    """Nothing has moved yet, so it is treated like the marker's own sync."""
    target = make_target(tmp_path)
    full = Fault(OSError(code, "full"), frozenset({call}), steps=("fsync",))
    full.install(monkeypatch)
    warnings: list[str] = []

    assert delete_directory(target, warn=warnings.append) is True, "the retry had room"
    assert len(warnings) == 1, "space was freed first"


@pytest.mark.parametrize("code", [errno.EIO, errno.EACCES])
@pytest.mark.parametrize("call", [1, 2, 3], ids=["file", "holding", "target"])
def test_another_error_at_a_marker_sync_ends_the_removal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, call: int, code: int
) -> None:
    """Only a lack of room is worth freeing space for."""
    target = make_target(tmp_path)
    untouched = contents(target)
    refusal = Fault(OSError(code, "no"), frozenset({call}), steps=("fsync",))
    refusal.install(monkeypatch)

    with pytest.raises(CleanupError, match="sync the marker"):
        delete_directory(target)

    assert not held(target), "the unused holding directory is discarded"
    assert contents(target) == untouched, "nothing was moved or freed"
