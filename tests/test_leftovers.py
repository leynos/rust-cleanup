"""A later sweep finishes a stopped removal and reads past what it holds."""

import errno
import os
import typing as typ
from pathlib import Path

import pytest
from removal_support import (
    Fault,
    Killed,
    held,
    leftover_request,
    make_target,
    stop_after_two_moves,
    stop_at,
)
from sweep_support import inert_sweep

from rust_cleanup.activity import inspect_activity
from rust_cleanup.cargo_layout import classify
from rust_cleanup.holding import HOLDING_PREFIX, MARKER_NAME
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.leftovers import (
    finish_leftovers,
    may_take_emptied_target,
)
from rust_cleanup.removal import delete_directory

if typ.TYPE_CHECKING:
    import collections.abc as cabc

RECENT = 9999.0


def _stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str, call: int
) -> Path:
    """Leave a target as a removal killed at ``call`` of ``step`` would.

    Returns
    -------
    Path
        The target.
    """
    target = make_target(tmp_path)
    stop_at(target, monkeypatch, Fault(Killed(), frozenset({call}), steps=(step,)))
    return target


def test_a_leftover_goes_although_the_target_is_in_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Held content goes under no pressure or age rule."""
    target = _stopped(tmp_path, monkeypatch, "rename", 3)
    (holding,) = held(target)

    outcome = inert_sweep(tmp_path, tmp_path, activity_getter=lambda _path: RECENT)

    assert not held(target), "recent use must not delay held content"
    assert outcome.leftovers.removed == (holding,), (
        "the sweep reports the directory it finished"
    )
    assert (target / "release").is_dir(), "the rest is in use and stays"


def test_a_dry_run_only_reports_a_leftover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dry run reports the leftover and keeps it."""
    target = _stopped(tmp_path, monkeypatch, "rename", 3)

    outcome = inert_sweep(
        tmp_path, tmp_path, dry_run=True, activity_getter=lambda _path: RECENT
    )

    assert held(target) == list(outcome.leftovers.removed), (
        "A dry run reports the leftover and keeps it"
    )


def test_a_leased_target_keeps_its_leftover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A build's lease makes the leftover wait."""
    target = _stopped(tmp_path, monkeypatch, "rename", 3)
    _status, lease = LeaseRegistry().acquire_shared(target)
    assert lease is not None, "the arrangement needs a held lease"
    try:
        outcome = inert_sweep(
            tmp_path,
            tmp_path,
            activity_getter=lambda _path: RECENT,
            lease_guard=LeaseRegistry(),
        )
    finally:
        lease.release()

    assert held(target), "held content waits for the build"
    assert not outcome.leftovers.removed, "nothing is reported as finished"


def test_a_target_left_with_only_its_identity_is_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing but the identity files is the end of the removal."""
    target = _stopped(tmp_path, monkeypatch, "fsync", 4)
    (target / "CACHEDIR.TAG").unlink()

    inert_sweep(tmp_path, tmp_path)

    assert not target.exists(), (
        "Nothing but the identity files is the end of the removal"
    )


def test_a_users_directory_is_left_alone(tmp_path: Path) -> None:
    """The reserved name alone does not mark a directory as ours."""
    mine = tmp_path / "project" / f"{HOLDING_PREFIX}mine"
    mine.mkdir(parents=True)
    (mine / "notes").write_text("keep", encoding="utf-8")

    outcome = inert_sweep(tmp_path, tmp_path)

    assert (mine / "notes").is_file(), "the user's file survives"
    assert not outcome.leftovers.removed, "it is not reported as a stopped removal"


def test_held_content_is_neither_evidence_nor_activity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing that reads build output looks into a holding directory."""
    target = _stopped(tmp_path, monkeypatch, "fsync", 4)
    (target / "CACHEDIR.TAG").unlink()

    unmarked = classify(target)
    (target / "CACHEDIR.TAG").write_text("", encoding="utf-8")
    identity = (target / ".rustc_info.json").stat().st_mtime
    (holding,) = held(target)
    files = [path for path in holding.rglob("*") if path.is_file()]
    for path in files:
        os.utime(path, (identity + 1000, identity + 1000))
    newest = inspect_activity(target).newest_mtime

    assert unmarked is not None, "held profiles vouch for nothing"
    assert len(files) > 1, "the marker and held output are both newer"
    assert newest == identity, "nothing held counts as recent use"


@pytest.mark.parametrize("marker", [None, b"", b"rust-cleanup hold"])
def test_an_empty_or_half_marked_directory_is_left_to_the_next_removal(
    tmp_path: Path, marker: bytes | None
) -> None:
    """Only a complete marker makes it ours; a name alone deletes nothing."""
    target = make_target(tmp_path)
    unfinished = target / f"{HOLDING_PREFIX}0123456789abcdef"
    unfinished.mkdir()
    if marker is not None:
        (unfinished / MARKER_NAME).write_bytes(marker)

    outcome = inert_sweep(tmp_path, tmp_path, activity_getter=lambda _path: RECENT)

    assert unfinished.is_dir(), "the leftover pass leaves it"
    assert not outcome.leftovers.removed, "it is not reported as a stopped removal"
    assert delete_directory(target) is True, "it moves like any other entry"
    assert not target.exists(), "and goes with the target"


def test_an_unfinished_directory_ages_like_other_output(tmp_path: Path) -> None:
    """Its marker is counted as activity once, and grows no newer."""
    target = make_target(tmp_path)
    unfinished = target / f"{HOLDING_PREFIX}0123456789abcdef"
    unfinished.mkdir()
    (unfinished / MARKER_NAME).touch()
    stamp = (unfinished / MARKER_NAME).stat().st_mtime
    for path in target.rglob("*"):
        os.utime(path, (1, 1))
    os.utime(unfinished / MARKER_NAME, (stamp, stamp))

    assert inspect_activity(target).newest_mtime == stamp, "seen as it was written"


def test_an_unreadable_marker_is_a_failure_of_its_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A holding directory that cannot be read is not called replaced."""
    target = _stopped(tmp_path, monkeypatch, "rename", 3)
    (holding,) = held(target)
    real = typ.cast("cabc.Callable[..., typ.IO[bytes]]", Path.open)

    def refuse(path: Path, *args: str) -> typ.IO[bytes]:
        """Refuse to read a marker.

        Returns
        -------
        typing.IO[bytes]
            Any other file.

        Raises
        ------
        PermissionError
            For a marker.
        """
        if path.name == MARKER_NAME:
            raise PermissionError(errno.EACCES, "unreadable")
        return real(path, *args)

    monkeypatch.setattr(Path, "open", refuse)

    finished = finish_leftovers(leftover_request(tmp_path, holding))

    (failure,) = finished.failures
    assert "unreadable" in failure.message, "the reason is reported"
    assert holding.is_dir(), "nothing is deleted"


def test_a_scan_root_is_never_taken_with_its_leftover() -> None:
    """Only a target below a root may be removed once it is emptied."""
    root = Path("/work")

    assert may_take_emptied_target(root / "target", (root,)), "below the root"
    assert not may_take_emptied_target(root, (root,)), "the root itself stays"


def test_a_mount_anywhere_in_the_target_keeps_its_leftover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The leftover pass is as careful about mounts as a whole removal."""
    target = _stopped(tmp_path, monkeypatch, "rename", 3)

    outcome = inert_sweep(
        tmp_path,
        tmp_path,
        activity_getter=lambda _path: RECENT,
        mount_check=lambda path: "mount-point" if path == target else None,
    )

    assert held(target), "a mount beside the holding directory keeps it"
    assert not outcome.leftovers.removed, "nothing is reported as finished"


def test_a_sweep_says_that_it_freed_space_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The report goes where the sweep's other warnings go."""
    target = make_target(tmp_path)
    real = os.mkdir
    refused: list[str] = []

    def full_once(path: str, mode: int = 0o777) -> None:
        """Refuse the first holding directory for lack of room.

        Raises
        ------
        OSError
            That once.
        """
        if HOLDING_PREFIX in str(path) and not refused:
            refused.append(str(path))
            raise OSError(errno.ENOSPC, "full")
        real(path, mode)

    monkeypatch.setattr(os, "mkdir", full_once)
    warnings: list[str] = []

    inert_sweep(tmp_path, tmp_path, warn=warnings.append)

    assert not target.exists(), "the retry had room"
    assert [str(target) in warning for warning in warnings] == [True], warnings


def _stopped_unreadable(root: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stop a removal, then forbid reading its marker.

    The marker stays unreadable; removing the directory needs no read of it.

    Returns
    -------
    Path
        The target.
    """
    target = make_target(root)
    (stop_after_two_moves(target, monkeypatch) / MARKER_NAME).chmod(0)
    return target


def test_a_sweep_reports_an_unreadable_marker_and_deletes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Discovery cannot tell what is held, so the scan is incomplete."""
    unreadable = _stopped_unreadable(tmp_path, monkeypatch)
    before = set(unreadable.rglob("*"))

    outcome = inert_sweep(tmp_path, tmp_path)

    assert outcome.discovery_failed, "the sweep says it could not read the tree"
    assert set(unreadable.rglob("*")) == before, "nothing is deleted"


def test_an_unreadable_marker_leaves_activity_uncertain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Held content is never taken for recent or stale output."""
    unreadable = _stopped_unreadable(tmp_path, monkeypatch)

    assert inspect_activity(unreadable).uncertain, "activity is unknown"


def test_what_an_unreadable_marker_hides_is_not_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Evidence that cannot be established is an error, not an answer."""
    unreadable = _stopped_unreadable(tmp_path, monkeypatch)
    (unreadable / "CACHEDIR.TAG").unlink()

    with pytest.raises(PermissionError):
        classify(unreadable)


@pytest.mark.parametrize(
    "has_port", [False, True], ids=["deleter-alone", "with-leftover-deleter"]
)
def test_an_injected_deleter_gets_no_real_deletion_behind_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, has_port: bool
) -> None:
    """Stopped removals go to the leftover port, or are left alone without one."""
    target = make_target(tmp_path)
    holding = stop_after_two_moves(target, monkeypatch)
    before = sorted(target.rglob("*"))
    calls: list[tuple[Path, bool]] = []

    def record(directory: Path, *, take_target: bool) -> bool:
        """Note what would be deleted.

        Returns
        -------
        bool
            That no target went.
        """
        calls.append((directory, take_target))
        return False

    outcome = inert_sweep(
        tmp_path,
        tmp_path,
        delete_directory=lambda _path: True,
        delete_leftover=record if has_port else None,
    )

    assert calls == ([(holding, True)] if has_port else []), "only the port is used"
    assert outcome.leftovers.removed == ((holding,) if has_port else ()), "reported"
    assert sorted(target.rglob("*")) == before, "nothing on disk changes"
