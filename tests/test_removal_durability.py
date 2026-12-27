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
    contents,
    held,
    make_target,
    opened,
    record_order,
    stop_after_two_moves,
)
from sweep_support import inert_sweep

from rust_cleanup import CleanupError
from rust_cleanup.bounded_reads import unheeded
from rust_cleanup.holding import HOLDING_PREFIX, MARKER_NAME, is_holding
from rust_cleanup.observability import EventEmitter
from rust_cleanup.removal import delete_directory

ROUTES = ("unmovable-entry", "earlier-holding", "leftover-pass", "freeing-route")


def _arrange(route: str, target: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Put ``target`` where ``route`` is about to delete held content."""
    if route == "unmovable-entry":
        Fault(OSError(errno.EBUSY, "busy"), frozenset({3}), steps=("rename",)).install(
            monkeypatch
        )
    else:
        stop_after_two_moves(target, monkeypatch)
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
    first = next(index for index, (step, _) in enumerate(log) if step == "delete")
    log = log[first - 2 :]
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
@pytest.mark.parametrize("call", [4, 5], ids=["target", "holding"])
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


def test_a_leftover_that_cannot_be_deleted_is_counted_in_telemetry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Operators see leftover failures where they see other failed deletions."""
    target = make_target(tmp_path)
    stop_after_two_moves(target, monkeypatch)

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
    holding = stop_after_two_moves(target, monkeypatch)
    before = contents(target)
    real = os.open
    opens: list[Path] = []

    def refuse_directories(path: Path, flags: int, mode: int = 0o777) -> int:
        """Refuse to open the target to sync it, once past the marker.

        Returns
        -------
        int
            The descriptor of anything else.

        Raises
        ------
        OSError
            For a directory.
        """
        if flags & os.O_DIRECTORY and Path(path) == target:
            opens.append(path)
            if len(opens) > 1:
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
    holding = stop_after_two_moves(target, monkeypatch)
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


def test_the_marker_outlives_the_deletions_on_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A power loss must not keep the marker's removal and lose a deletion."""
    target = make_target(tmp_path)
    log = record_order(target, monkeypatch)

    delete_directory(target)

    deleted = [index for index, (step, _) in enumerate(log) if step == "delete"]
    marker = next(i for i in deleted if log[i][1].name == MARKER_NAME)
    holding = log[marker][1].parent
    last = max(i for i in deleted if i < marker and log[i][1].is_relative_to(holding))
    assert ("sync", holding) in log[last:marker], f"not synced in between: {log}"


@pytest.mark.parametrize("code", [errno.EIO, errno.ENOSPC])
def test_a_failed_sync_after_the_deletions_keeps_the_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """What is left stays recognized, and the next sweep removes it."""
    target = make_target(tmp_path)
    # Three syncs before the moves and two before the deletions precede it.
    failing = Fault(OSError(code, "no"), frozenset({6}), steps=("fsync",))

    with monkeypatch.context() as patch:
        failing.install(patch)
        with pytest.raises(CleanupError, match="cannot sync"):
            delete_directory(target)
    kept = [is_holding(holding, unheeded) for holding in held(target)]
    inert_sweep(tmp_path, tmp_path)

    assert kept == [True], "the marker was still there"
    assert not target.exists(), "the sweep finished it"
