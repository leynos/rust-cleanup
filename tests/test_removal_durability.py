"""Held content is deleted only once the renames that hid it are on disk.

A lost rename cannot be modelled here, so what is tested is the order: both
directory syncs come before the first deletion, and a failed sync deletes
nothing.
"""

import errno
import os
import shutil
import stat
from pathlib import Path

import pytest
from conftest import RecordingSink
from removal_support import Fault, Killed, contents, held, make_target, stop_at
from sweep_support import inert_sweep

from rust_cleanup import CleanupError
from rust_cleanup.diagnostics import DECISION_DELETED_IN_PLACE
from rust_cleanup.observability import EventEmitter
from rust_cleanup.removal import delete_directory

ROUTES = ("unmovable-entry", "earlier-holding", "leftover-pass")


def _stop_after_two_moves(target: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Leave a holding directory as a killed removal would.

    Returns
    -------
    Path
        The holding directory.
    """
    stop_at(target, monkeypatch, Fault(Killed(), frozenset({3}), steps=("rename",)))
    (holding,) = held(target)
    return holding


def _arrange(route: str, target: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Put ``target`` where ``route`` is about to delete held content."""
    if route == "unmovable-entry":
        Fault(OSError(errno.EBUSY, "busy"), frozenset({3}), steps=("rename",)).install(
            monkeypatch
        )
    else:
        _stop_after_two_moves(target, monkeypatch)


def _take(route: str, target: Path, root: Path) -> None:
    """Delete held content by ``route``.

    Raises
    ------
    CleanupError
        If a route that should succeed does not.
    """
    if route == "leftover-pass":
        inert_sweep(root, root, activity_getter=lambda _path: 9999.0)
        return
    try:
        delete_directory(target)
    except CleanupError:
        if route != "unmovable-entry":
            raise


def _record_order(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """Log every directory sync, unlink and recursive removal.

    Returns
    -------
    list[tuple[str, str]]
        ``(step, path)`` in the order they happen.
    """
    log: list[tuple[str, str]] = []
    fsync, unlink, rmtree = os.fsync, os.unlink, shutil.rmtree

    def sync(descriptor: int) -> None:
        """Log a directory sync."""
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            log.append(("sync", str(Path(f"/proc/self/fd/{descriptor}").readlink())))
        fsync(descriptor)

    def remove(path: str, *, dir_fd: int | None = None) -> None:
        """Log an unlink."""
        log.append(("delete", str(path)))
        unlink(path, dir_fd=dir_fd)

    def remove_tree(path: Path) -> None:
        """Log a recursive removal."""
        log.append(("delete", str(path)))
        rmtree(path)

    monkeypatch.setattr(os, "fsync", sync)
    monkeypatch.setattr(os, "unlink", remove)
    monkeypatch.setattr(shutil, "rmtree", remove_tree)
    return log


@pytest.mark.parametrize("route", ROUTES)
def test_both_directories_are_synced_before_anything_held_is_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, route: str
) -> None:
    """A deletion must not outlive the renames that made it safe."""
    target = make_target(tmp_path)
    _arrange(route, target, monkeypatch)
    log = _record_order(monkeypatch)

    _take(route, target, tmp_path)

    first = next(index for index, (step, _) in enumerate(log) if step == "delete")
    synced = [path for step, path in log[:first] if step == "sync"]
    assert synced[0] == str(target), "the parent holds the old names"
    assert Path(synced[1]).parent == target, "the holding directory has the new ones"


@pytest.mark.parametrize("route", ROUTES)
def test_a_failed_sync_keeps_everything_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, route: str
) -> None:
    """Without durable renames nothing held may go."""
    target = make_target(tmp_path)
    _arrange(route, target, monkeypatch)
    real = os.fsync

    def fail_on_directories(descriptor: int) -> None:
        """Fail every directory sync inside the target.

        Raises
        ------
        OSError
            For such a directory.
        """
        path = Path(f"/proc/self/fd/{descriptor}").readlink()
        if path.is_dir() and path.is_relative_to(target):
            raise OSError(errno.EIO, "io")
        real(descriptor)

    monkeypatch.setattr(os, "fsync", fail_on_directories)
    sink = RecordingSink()

    if route == "leftover-pass":
        outcome = inert_sweep(
            tmp_path,
            tmp_path,
            activity_getter=lambda _path: 9999.0,
            events=EventEmitter(sink),
        )
        assert outcome.leftovers.failures, "the failure reaches the caller"
    else:
        with pytest.raises(CleanupError, match="sync"):
            delete_directory(target)

    survivors = {name.rsplit("a-1/", 1)[-1] for name in contents(target)}
    assert {"lib-a", "out/gen.rs"} <= survivors, "what was moved is still there"


def test_a_failed_sync_on_a_full_disk_does_not_delete_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a lack of room justifies giving up on the holding directory."""
    target = make_target(tmp_path)
    before = contents(target)
    Fault(OSError(errno.ENOSPC, "full"), frozenset({1}), steps=("mkdir",)).install(
        monkeypatch
    )
    real = os.fsync

    def fail_on_directories(descriptor: int) -> None:
        """Fail every directory sync.

        Raises
        ------
        OSError
            For a directory.
        """
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise OSError(errno.EIO, "io")
        real(descriptor)

    monkeypatch.setattr(os, "fsync", fail_on_directories)

    with pytest.raises(CleanupError, match="sync"):
        delete_directory(target)

    survivors = {name for name in contents(target) if name.endswith("gen.rs")}
    assert survivors, "held content survives a failed sync"
    assert len(contents(target)) < len(before) + 2, "only fingerprints and a marker"


def test_a_short_marker_write_counts_as_a_full_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A truncated marker would leave moved content unrecognized for ever."""
    target = make_target(tmp_path)
    write = os.write
    monkeypatch.setattr(os, "write", lambda fd, data: write(fd, data[:-1]))
    moved: list[str] = []
    monkeypatch.setattr(os, "rename", lambda source, _to: moved.append(str(source)))

    result = delete_directory(target)

    assert result == DECISION_DELETED_IN_PLACE, "a short write means no room"
    assert not moved, "nothing may move behind a marker that is incomplete"


def test_a_leftover_that_cannot_be_deleted_is_counted_in_telemetry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Operators see leftover failures where they see other failed deletions."""
    target = make_target(tmp_path)
    _stop_after_two_moves(target, monkeypatch)

    def refuse(_path: Path) -> None:
        """Keep the held tree.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.EBUSY, "busy")

    monkeypatch.setattr(shutil, "rmtree", refuse)
    sink = RecordingSink()

    inert_sweep(
        tmp_path,
        tmp_path,
        activity_getter=lambda _path: 9999.0,
        events=EventEmitter(sink),
    )

    finish = next(
        record
        for record in sink.for_operation("deletion")
        if record["lifecycle"] == "finish"
    )
    assert finish["failed"] == 1, "the leftover failure is counted"
    assert finish["outcome"] == "failed", "and the record says it failed"
