"""Whole-target removal stays recoverable wherever it stops."""

import errno
import os
import shutil
import typing as typ
from unittest import mock

import pytest
from removal_support import (
    IDENTITY_FILES,
    TOP_LEVEL,
    Fault,
    Killed,
    assert_whole_or_absent,
    contents,
    held,
    make_target,
    record_order,
    stop_at,
)

from rust_cleanup import CleanupError
from rust_cleanup.holding import HOLDING_PREFIX, MARKER_NAME, is_holding
from rust_cleanup.removal import delete_directory

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_an_uninterrupted_removal_leaves_nothing(tmp_path: Path) -> None:
    """The end state is that of a plain recursive removal."""
    target = make_target(tmp_path)

    assert delete_directory(target) is True, "the normal route reports a plain removal"
    assert not target.exists(), "no target directory remains"


def _steps_of_a_removal(root: Path, monkeypatch: pytest.MonkeyPatch) -> int:
    """Count the mutations an uninterrupted removal makes.

    Returns
    -------
    int
        The count.
    """
    target = make_target(root)
    fault = Fault(Killed())
    with monkeypatch.context() as patch:
        fault.install(patch)
        delete_directory(target)
    return fault.calls


def test_a_removal_killed_at_any_step_leaves_no_partial_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each visible entry is whole and what is left is recognized."""
    for step in range(1, _steps_of_a_removal(tmp_path / "count", monkeypatch) + 1):
        target = make_target(tmp_path / str(step))
        before = contents(target)
        stop_at(target, monkeypatch, Fault(Killed(), frozenset({step})))

        assert_whole_or_absent(target, before)
        states = [is_holding(holding) for holding in held(target)]
        for holding in held(target):
            # A stop while making or removing one leaves no content behind.
            unmarked = {path.name for path in holding.iterdir()} - {MARKER_NAME}
            assert is_holding(holding) or not unmarked, (
                f"step {step}: held content is not recognized"
            )
        visible = [name for name in TOP_LEVEL if (target / name).exists()]
        identified = [name for name in IDENTITY_FILES if (target / name).exists()]
        if identified and not visible:
            assert any(states), f"step {step}: nothing marks the unfinished end"
        if target.exists():
            delete_directory(target)
            assert not target.exists(), f"step {step}: it cannot be finished"


def _no_room(monkeypatch: pytest.MonkeyPatch, step: str, code: int) -> None:
    """Refuse every ``step`` for lack of room."""
    error = OSError(code, os.strerror(code))
    Fault(error, frozenset(range(1, 1000)), steps=(step,)).install(monkeypatch)


@pytest.mark.parametrize("code", [errno.ENOSPC, errno.EDQUOT])
@pytest.mark.parametrize("step", ["mkdir", "open", "rename"])
def test_without_room_only_rebuildable_bulk_goes_and_it_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str, code: int
) -> None:
    """A full disk or quota never leads to deleting build script output."""
    target = make_target(tmp_path)
    _no_room(monkeypatch, step, code)

    with pytest.raises(CleanupError, match="space was freed but the target remains"):
        delete_directory(target)

    left = contents(target)
    bulk = {"fingerprint", "incremental"}
    assert not {name for name in left if any(word in name for word in bulk)}, left
    assert "release/deps/liba.rlib" not in left, "legacy dependencies are bulk"
    assert "debug/build/a-1/out/gen.rs" in left, "OUT_DIR stays whole"
    assert "debug/build/deps/1/out/gen.rs" in left, "a package may be named deps"
    assert set(IDENTITY_FILES) <= left, "the target stays identified"


def test_the_retry_after_freeing_space_is_used_when_it_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Freeing the bulk can make room to hold the rest."""
    target = make_target(tmp_path)
    log = record_order(target, monkeypatch)
    Fault(OSError(errno.ENOSPC, "full"), frozenset({2}), steps=("rename",)).install(
        monkeypatch
    )
    warnings: list[str] = []

    removed = delete_directory(target, warn=warnings.append)

    assert removed is True, "a retry that works is a removal"
    assert not target.exists(), "the retry removes the target"
    assert ("delete", target / "debug/.fingerprint") in log, "space was freed first"
    (warning,) = warnings
    assert str(target) in warning, "the freeing in place is reported"


@pytest.mark.parametrize("code", [errno.EROFS, errno.EACCES, errno.EPERM])
def test_a_refused_holding_directory_deletes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """A read-only or forbidding target is left exactly as it was."""
    target = make_target(tmp_path)
    before = contents(target)
    refusal = mock.Mock(side_effect=OSError(code, "no"))
    monkeypatch.setattr(os, "mkdir", refusal)

    with pytest.raises(CleanupError) as raised:
        delete_directory(target)

    assert f"[Errno {code}]" in str(raised.value), "the real reason is reported"
    assert contents(target) == before, "not one file may be lost"


def test_an_entry_that_cannot_move_is_named_and_the_held_ones_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What moved was approved and whole, so it does not wait."""
    target = make_target(tmp_path)
    Fault(OSError(errno.EBUSY, "busy"), frozenset({3}), steps=("rename",)).install(
        monkeypatch
    )

    with pytest.raises(CleanupError, match="release"):
        delete_directory(target)

    assert not held(target), "what was held is deleted"
    assert not (target / "debug").exists(), "the moved host profile is deleted"
    assert (target / "release/deps/liba.rlib").is_file(), (
        "the entry that failed to move is intact"
    )
    assert (target / "x86_64-unknown-linux-gnu").is_dir(), (
        "entries after it are not attempted"
    )
    assert all((target / name).is_file() for name in IDENTITY_FILES), (
        "the target stays identified"
    )


def test_a_failed_sync_leaves_the_content_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is deleted before the moves are durable."""
    target = make_target(tmp_path)
    # The first three fsyncs make the marker and both names durable.
    Fault(OSError(errno.EIO, "io"), frozenset({4}), steps=("fsync",)).install(
        monkeypatch
    )

    with pytest.raises(CleanupError, match="sync"):
        delete_directory(target)

    (holding,) = held(target)
    assert "release/deps/liba.rlib" in contents(holding), (
        "moved files are still in the holding directory"
    )


def test_output_that_appears_during_removal_keeps_the_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A build that starts meanwhile keeps its identified target."""
    target = make_target(tmp_path)
    real = os.fsync

    def build_starts(descriptor: int) -> None:
        """Create a profile while the moves are synced."""
        (target / "debug").mkdir(exist_ok=True)
        real(descriptor)

    monkeypatch.setattr(os, "fsync", build_starts)

    with pytest.raises(CleanupError, match="appeared"):
        delete_directory(target)

    assert (target / "debug").is_dir(), "the new profile is left to its build"
    assert all((target / name).is_file() for name in IDENTITY_FILES), (
        "the new output stays recognizable"
    )


def test_a_users_directory_with_the_reserved_name_is_not_recognized(
    tmp_path: Path,
) -> None:
    """The reserved name alone does not mark a directory as ours."""
    mine = tmp_path / f"{HOLDING_PREFIX}mine"
    mine.mkdir()
    (mine / "notes").write_text("keep", encoding="utf-8")

    assert not is_holding(mine), (
        "The reserved name alone does not mark a directory as ours"
    )


@pytest.mark.parametrize("name", ["doc", "empty"])
def test_an_entry_that_cannot_move_is_never_removed_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """Empty or not, it stays and the failure names it."""
    target = make_target(tmp_path)
    (target / "empty").mkdir()
    real = os.rename

    def refuse(source: Path, destination: Path) -> None:
        """Refuse to move the named entry.

        Raises
        ------
        OSError
            For that entry.
        """
        if source.name == name:
            raise OSError(errno.EBUSY, "busy")
        real(source, destination)

    monkeypatch.setattr(os, "rename", refuse)

    with pytest.raises(CleanupError, match=f"cannot move {name}"):
        delete_directory(target)

    assert (target / name).is_dir(), "no entry is deleted in place"


def test_freeing_is_reported_although_it_then_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Part of the bulk may already be gone when the failure comes."""
    target = make_target(tmp_path)
    _no_room(monkeypatch, "mkdir", errno.ENOSPC)
    monkeypatch.setattr(shutil, "rmtree", mock.Mock(side_effect=OSError("stuck")))
    warnings: list[str] = []

    with pytest.raises(CleanupError, match="stuck"):
        delete_directory(target, warn=warnings.append)

    assert len(warnings) == 1, "the freeing in place is reported"


def test_an_uninterrupted_removal_reports_no_freeing(tmp_path: Path) -> None:
    """Nothing is said when nothing was deleted in place."""
    warnings: list[str] = []

    delete_directory(make_target(tmp_path), warn=warnings.append)

    assert not warnings, "there was room"


@pytest.mark.parametrize("kind", ["file", "directory"])
def test_an_entry_with_the_markers_name_does_not_replace_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """A stop after it has moved still leaves a recognized holding directory."""
    target = make_target(tmp_path)
    entry = target / MARKER_NAME
    if kind == "directory":
        entry.mkdir()
        entry /= "theirs"
    entry.write_text("theirs", encoding="utf-8")
    stop_at(target, monkeypatch, Fault(Killed(), frozenset({3}), steps=("rename",)))

    (holding,) = held(target)
    assert is_holding(holding), "the marker is still ours"
    assert delete_directory(target) is True, "and the target can be removed"
    assert not target.exists(), "nothing is left"
