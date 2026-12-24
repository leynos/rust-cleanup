"""Whole-target removal stays recoverable wherever it stops."""

import contextlib
import errno
import os
import shutil
import typing as typ

import pytest
from removal_support import (
    IDENTITY_FILES,
    Fault,
    Killed,
    assert_whole_or_absent,
    contents,
    held,
    make_target,
)

from rust_cleanup import CleanupError
from rust_cleanup.diagnostics import DECISION_DELETED_IN_PLACE
from rust_cleanup.holding import HOLDING_PREFIX, holding_state
from rust_cleanup.removal import delete_directory

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_an_uninterrupted_removal_leaves_nothing(tmp_path: Path) -> None:
    """The end state is that of a plain recursive removal."""
    target = make_target(tmp_path)

    assert delete_directory(target) is True, (
        "The end state is that of a plain recursive removal"
    )
    assert not target.exists(), "The end state is that of a plain recursive removal"


@pytest.mark.parametrize("step", range(1, 60))
def test_a_removal_killed_at_any_step_leaves_no_partial_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: int
) -> None:
    """Each visible entry is whole and what is left is recognized."""
    target = make_target(tmp_path)
    before = contents(target)
    fault = Fault(Killed(), frozenset({step}))
    with monkeypatch.context() as patch:
        fault.install(patch)
        with contextlib.suppress(Killed):
            delete_directory(target)

    assert_whole_or_absent(target, before)
    for holding in held(target):
        assert holding_state(holding) is not None, "leftover is not recognized"
    if target.exists():
        delete_directory(target)
        assert not target.exists(), "a later removal must finish the job"


@pytest.mark.parametrize("code", [errno.ENOSPC, errno.EDQUOT])
@pytest.mark.parametrize("step", ["mkdir", "open", "rename"])
def test_a_full_disk_still_removes_the_target_and_says_how(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str, code: int
) -> None:
    """A full disk or quota at any holding step still frees the target."""
    target = make_target(tmp_path)
    error = OSError(code, os.strerror(code))
    Fault(error, frozenset(range(1, 1000)), steps=(step,)).install(monkeypatch)

    assert delete_directory(target) == DECISION_DELETED_IN_PLACE, (
        "A full disk or quota at any holding step still frees the target"
    )
    assert not target.exists(), (
        "A full disk or quota at any holding step still frees the target"
    )


def test_fingerprints_go_first_when_the_disk_is_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a fingerprint a build script is run again."""
    target = make_target(tmp_path)
    Fault(OSError(errno.ENOSPC, "full"), frozenset({1, 2}), steps=("mkdir",)).install(
        monkeypatch
    )
    seen: list[set[str]] = []
    real = shutil.rmtree

    def record(path: Path) -> None:
        """Note what the target held when it was removed in place."""
        if path == target:
            seen.append(contents(target))
        real(path)

    monkeypatch.setattr(shutil, "rmtree", record)

    delete_directory(target)

    assert seen, "the fallback removes in place"
    assert not {name for name in seen[-1] if "fingerprint" in name}, (
        "Without a fingerprint a build script is run again"
    )
    assert "debug/build/a-1/out/gen.rs" in seen[-1], (
        "Without a fingerprint a build script is run again"
    )


def test_the_retry_after_fingerprints_is_used_when_it_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the holding directory is tried again before deleting in place."""
    target = make_target(tmp_path)
    Fault(OSError(errno.ENOSPC, "full"), frozenset({2}), steps=("rename",)).install(
        monkeypatch
    )

    assert delete_directory(target) is True, (
        "Only the holding directory is tried again before deleting in place"
    )
    assert not target.exists(), (
        "Only the holding directory is tried again before deleting in place"
    )


@pytest.mark.parametrize("code", [errno.EROFS, errno.EACCES, errno.EPERM])
def test_a_refused_holding_directory_deletes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """A read-only or forbidding target is left exactly as it was."""
    target = make_target(tmp_path)
    before = contents(target)
    Fault(OSError(code, "no"), frozenset({1}), steps=("mkdir",)).install(monkeypatch)

    with pytest.raises(CleanupError):
        delete_directory(target)

    assert contents(target) == before, (
        "A read-only or forbidding target is left exactly as it was"
    )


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
    assert not (target / "debug").exists(), (
        "What moved was approved and whole, so it does not wait"
    )
    assert (target / "release/deps/liba.rlib").is_file(), (
        "What moved was approved and whole, so it does not wait"
    )
    assert (target / "x86_64-unknown-linux-gnu").is_dir(), (
        "What moved was approved and whole, so it does not wait"
    )
    assert all((target / name).is_file() for name in IDENTITY_FILES), (
        "What moved was approved and whole, so it does not wait"
    )


def test_a_failed_sync_leaves_the_content_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is deleted before the moves are durable."""
    target = make_target(tmp_path)
    # The first fsync is the marker's.
    Fault(OSError(errno.EIO, "io"), frozenset({2}), steps=("fsync",)).install(
        monkeypatch
    )

    with pytest.raises(CleanupError, match="sync"):
        delete_directory(target)

    (holding,) = held(target)
    assert "release/deps/liba.rlib" in contents(holding), (
        "Nothing is deleted before the moves are durable"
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

    assert (target / "debug").is_dir(), (
        "A build that starts meanwhile keeps its identified target"
    )
    assert all((target / name).is_file() for name in IDENTITY_FILES), (
        "A build that starts meanwhile keeps its identified target"
    )


def test_a_users_directory_with_the_reserved_name_is_not_recognized(
    tmp_path: Path,
) -> None:
    """The reserved name alone does not mark a directory as ours."""
    mine = tmp_path / f"{HOLDING_PREFIX}mine"
    mine.mkdir()
    (mine / "notes").write_text("keep", encoding="utf-8")

    assert holding_state(mine) is None, (
        "The reserved name alone does not mark a directory as ours"
    )
