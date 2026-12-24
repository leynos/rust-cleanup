"""A later sweep finishes a stopped removal and reads past what it holds."""

import typing as typ

from removal_support import Fault, Killed, held, make_target, stop_at
from sweep_support import inert_sweep

from rust_cleanup.activity import inspect_activity
from rust_cleanup.cargo_layout import classify
from rust_cleanup.holding import DEBRIS, HOLDING_PREFIX, holding_state
from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    from pathlib import Path

    import pytest

RECENT = 9999.0


def _stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str, call: int
) -> Path:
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
    target = _stopped(tmp_path, monkeypatch, "fsync", 2)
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
    target = _stopped(tmp_path, monkeypatch, "fsync", 2)
    (target / "CACHEDIR.TAG").unlink()

    unmarked = classify(target)
    (target / "CACHEDIR.TAG").write_text("", encoding="utf-8")
    identity = (target / ".rustc_info.json").stat().st_mtime
    newest = inspect_activity(target).newest_mtime

    assert unmarked is not None, "held profiles vouch for nothing"
    assert newest == identity, "the marker must not count as recent use"


def test_debris_must_have_a_generated_name(tmp_path: Path) -> None:
    """An empty directory with only the prefix is somebody else's."""
    mine = tmp_path / f"{HOLDING_PREFIX}mine"
    ours = tmp_path / f"{HOLDING_PREFIX}0123456789abcdef"
    mine.mkdir()
    ours.mkdir()

    assert holding_state(mine) is None, "a name we would never make"
    assert holding_state(ours) == DEBRIS, "an empty directory we could have made"


def test_debris_says_nothing_about_its_parent(tmp_path: Path) -> None:
    """Nothing was moved behind an incomplete marker."""
    target = tmp_path / "project" / "target"
    (target / f"{HOLDING_PREFIX}0123456789abcdef").mkdir(parents=True)
    (target / "CACHEDIR.TAG").touch()

    inert_sweep(tmp_path, tmp_path, activity_getter=lambda _path: RECENT)

    assert (target / "CACHEDIR.TAG").is_file(), "the ordinary rules decide"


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
