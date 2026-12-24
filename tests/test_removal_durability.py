"""Held content is deleted only once the renames that hid it are on disk.

A lost rename cannot be modelled here, so what is tested is the order: both
directory syncs come before the first deletion, and a failed sync deletes
nothing.
"""

import errno
import os
import re
import shutil
from pathlib import Path

import pytest
from conftest import RecordingSink
from removal_support import (
    Fault,
    Killed,
    contents,
    held,
    make_target,
    opened,
    record_order,
    stop_at,
)
from sweep_support import inert_sweep

from rust_cleanup import CleanupError
from rust_cleanup.holding import HOLDING_PREFIX
from rust_cleanup.observability import EventEmitter
from rust_cleanup.removal import delete_directory

ROUTES = ("unmovable-entry", "earlier-holding", "leftover-pass", "freeing-route")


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
    if route == "freeing-route":
        full = OSError(errno.ENOSPC, "full")
        Fault(full, frozenset({1}), steps=("mkdir",)).install(monkeypatch)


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


@pytest.mark.parametrize("route", ROUTES)
def test_both_directories_are_synced_before_anything_held_is_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, route: str
) -> None:
    """A deletion must not outlive the renames that made it safe."""
    target = make_target(tmp_path)
    _arrange(route, target, monkeypatch)
    log = record_order(target, monkeypatch)

    _take(route, target, tmp_path)

    log = [entry for entry in log if entry[0] != "move"]
    steps = [step for step, _ in log]
    assert steps[:3] == ["sync", "sync", "delete"], f"wrong order: {log}"
    assert log[0][1] == target, f"the parent holds the old names: {log}"
    holding = log[1][1]
    assert holding.name.startswith(HOLDING_PREFIX), f"then the new ones: {log}"
    assert log[2][1].is_relative_to(holding), f"only held content goes: {log}"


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
        path = opened(descriptor)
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


@pytest.mark.parametrize("code", [errno.EIO, errno.ENOSPC, errno.EDQUOT])
@pytest.mark.parametrize("call", [2, 3], ids=["target", "holding"])
def test_a_failed_sync_of_the_moves_stops_the_removal_whatever_its_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, call: int
) -> None:
    """A failed sync guarding moves is never read as a lack of room."""
    target = make_target(tmp_path)
    before = contents(target)
    Fault(OSError(code, "no"), frozenset({call}), steps=("fsync",)).install(monkeypatch)

    with pytest.raises(CleanupError, match="sync"):
        delete_directory(target)

    now = {re.sub(rf"^{HOLDING_PREFIX}\w+/", "", name) for name in contents(target)}
    assert before <= now, "moved files are held and none is deleted"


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


def test_another_error_at_the_marker_sync_ends_the_removal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a lack of room is worth freeing space for."""
    target = make_target(tmp_path)
    before = contents(target)
    Fault(OSError(errno.EIO, "io"), frozenset({1}), steps=("fsync",)).install(
        monkeypatch
    )

    with pytest.raises(CleanupError, match="sync the marker"):
        delete_directory(target)

    assert contents(target) == before, "nothing was moved or freed"


@pytest.mark.parametrize("call", range(1, 4))
def test_a_failed_sync_while_freeing_space_removes_no_bulk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, call: int
) -> None:
    """Fingerprints must be gone durably before anything that relies on it."""
    target = make_target(tmp_path)
    Fault(OSError(errno.ENOSPC, "full"), frozenset({1}), steps=("mkdir",)).install(
        monkeypatch
    )
    Fault(OSError(errno.ENOSPC, "no"), frozenset({call}), steps=("fsync",)).install(
        monkeypatch
    )

    with pytest.raises(CleanupError, match="sync"):
        delete_directory(target)

    assert "release/deps/liba.rlib" in contents(target), "the bulk is untouched"


def test_a_marker_written_in_pieces_is_completed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A short write is continued, not mistaken for a full disk."""
    target = make_target(tmp_path)
    write = os.write
    monkeypatch.setattr(os, "write", lambda fd, data: write(fd, data[:5]))

    assert delete_directory(target) is True, "the removal is an ordinary one"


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


@pytest.mark.parametrize("code", [errno.ENOSPC, errno.EDQUOT, errno.EACCES])
def test_a_directory_that_cannot_be_opened_to_sync_is_a_failed_sync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """It guards moves like the sync itself, so nothing is freed on its number."""
    target = make_target(tmp_path)
    holding = _stop_after_two_moves(target, monkeypatch)
    before = contents(target)
    real = os.open

    def refuse_directories(path: Path, flags: int, mode: int = 0o777) -> int:
        """Refuse to open any directory to sync it.

        Returns
        -------
        int
            The descriptor of anything else.

        Raises
        ------
        OSError
            For a directory.
        """
        if flags & os.O_DIRECTORY and Path(path).is_relative_to(target):
            raise OSError(code, "no")
        return real(path, flags, mode)

    monkeypatch.setattr(os, "open", refuse_directories)

    with pytest.raises(CleanupError, match="cannot sync"):
        delete_directory(target)

    assert before <= contents(target), "nothing held or visible may go"
    assert holding in held(target), "the earlier holding stays"


def test_a_full_disk_finishes_every_earlier_holding_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Deleting what an earlier removal held is safe and frees the most."""
    target = make_target(tmp_path)
    holding = _stop_after_two_moves(target, monkeypatch)
    full = OSError(errno.ENOSPC, "full")
    Fault(full, frozenset(range(1, 1000)), steps=("mkdir",)).install(monkeypatch)

    with pytest.raises(CleanupError, match="space was freed"):
        delete_directory(target)

    assert not holding.exists(), "the earlier holding is finished"


def test_freeing_space_never_looks_below_a_reserved_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory with our prefix may hold moves nobody has synced."""
    target = make_target(tmp_path)
    reserved = target / f"{HOLDING_PREFIX}unmarked"
    for name in ("debug/.fingerprint/a/lib", "debug/deps/a.rlib"):
        (reserved / name).parent.mkdir(parents=True, exist_ok=True)
        (reserved / name).touch()
    before = contents(reserved)
    full = OSError(errno.ENOSPC, "full")
    Fault(full, frozenset(range(1, 1000)), steps=("mkdir",)).install(monkeypatch)

    with pytest.raises(CleanupError, match="space was freed"):
        delete_directory(target)

    assert contents(reserved) == before, "nothing below the reserved name may go"
