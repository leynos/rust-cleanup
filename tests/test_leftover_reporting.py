"""What a sweep counts and previews, and which holding directories it may take."""

import contextlib
import dataclasses
import typing as typ
from unittest import mock

import pytest
from conftest import RecordingSink
from lease_support import RefusingLeases
from removal_support import (
    contents,
    held,
    leftover_request,
    make_target,
    stop_after_two_moves,
)
from sweep_support import inert_sweep

from rust_cleanup import CleanupError, leftovers
from rust_cleanup.holding import MARKER_NAME, walk_outside_holdings
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.observability import EventEmitter
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.removal import delete_leftover

if typ.TYPE_CHECKING:
    from pathlib import Path


def _stopped(root: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Leave a target whose removal stopped after two moves.

    Returns
    -------
    tuple[pathlib.Path, pathlib.Path]
        The target and its holding directory.
    """
    target = make_target(root)
    return target, stop_after_two_moves(target, monkeypatch)


def test_a_holding_directory_given_as_the_walk_root_is_set_aside(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its content is never walked."""
    _target, holding = _stopped(tmp_path, monkeypatch)
    aside: list[Path] = []
    errors: list[OSError] = []

    walked = list(walk_outside_holdings(holding, errors.append, aside.append))

    assert (walked, errors, aside) == ([], [], [holding]), "set aside, not entered"


def test_a_walk_root_that_cannot_be_recognized_is_reported_and_not_entered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It may hold anything."""
    _target, holding = _stopped(tmp_path, monkeypatch)
    (holding / MARKER_NAME).chmod(0)
    errors: list[OSError] = []
    aside: list[Path] = []

    walked = list(walk_outside_holdings(holding, errors.append, aside.append))

    assert (walked, len(errors), aside) == ([], 1, []), "one error, nothing walked"


@pytest.mark.parametrize("dry_run", [False, True], ids=["sweep", "dry-run"])
def test_a_holding_directory_given_as_a_scan_root_is_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, dry_run: bool
) -> None:
    """Its target is above the root the user chose."""
    target, holding = _stopped(tmp_path, monkeypatch)
    before = contents(target)

    outcome = inert_sweep(holding, tmp_path, dry_run=dry_run)

    assert not outcome.leftovers.removed, "nothing is finished or previewed"
    assert contents(target) == before, "nothing is deleted"


@pytest.mark.parametrize(
    ("root_of_target", "targets"), [(False, 1), (True, 0)], ids=["taken", "kept"]
)
def test_deleted_counts_targets_and_holdings_are_counted_apart(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    targets: int,
    *,
    root_of_target: bool,
) -> None:
    """A holding directory is not a target directory."""
    target, _holding = _stopped(tmp_path, monkeypatch)
    # With nothing else left in it, the target goes unless it is a scan root.
    for entry in target.iterdir():
        if entry.is_dir() and entry not in held(target):
            entry.rename(tmp_path / f"moved-{entry.name}")
    sink = RecordingSink()

    inert_sweep(
        target if root_of_target else tmp_path / "project",
        tmp_path,
        events=EventEmitter(sink),
        activity_getter=lambda _path: 9999.0,
    )

    (record,) = [r for r in sink.records if "holdings" in r]
    assert (record["deleted"], record["holdings"]) == (targets, 1), record
    assert target.exists() is root_of_target, "the count matches the disk"


def test_a_dry_run_does_not_offer_a_leased_leftover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The preview matches what the sweep would do."""
    target, _holding = _stopped(tmp_path, monkeypatch)
    _status, lease = LeaseRegistry().acquire_shared(target)
    assert lease is not None, "the arrangement needs a held lease"
    with contextlib.ExitStack() as stack:
        stack.callback(lease.release)
        before = contents(LeaseRegistry().directory)
        outcome = inert_sweep(
            tmp_path, tmp_path, dry_run=True, lease_guard=LeaseRegistry()
        )
        after = contents(LeaseRegistry().directory)

    assert not outcome.leftovers.removed, "a busy target is not offered"
    assert after == before, "a preview creates nothing"


def test_a_dry_run_takes_no_lease(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A free target is offered, and asking about it creates nothing."""
    _target, holding = _stopped(tmp_path, monkeypatch)

    real = LeaseRegistry()

    outcome = inert_sweep(tmp_path, tmp_path, dry_run=True, lease_guard=real)

    assert outcome.leftovers.removed == (holding,), "offered"
    assert not LeaseRegistry().directory.exists(), "nothing is created"


def test_a_dry_run_does_not_offer_what_it_cannot_ask_about(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No answer about the lease is not a clear one."""
    _stopped(tmp_path, monkeypatch)
    silent = RefusingLeases(LeaseStatus.UNKNOWN)

    outcome = inert_sweep(tmp_path, tmp_path, dry_run=True, lease_guard=silent)

    assert not outcome.leftovers.removed, "not offered"


@pytest.mark.parametrize("take_target", [False, True], ids=["holding", "target"])
def test_the_default_leftover_deleter_fails_with_a_cleanup_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, take_target: bool
) -> None:
    """It fails as the directory deleter does, naming what it was given."""
    _target, holding = _stopped(tmp_path, monkeypatch)
    stuck = holding / "doc"
    stuck.chmod(0)

    with contextlib.ExitStack() as stack:
        stack.callback(stuck.chmod, 0o700)
        with pytest.raises(CleanupError) as raised:
            delete_leftover(holding, take_target=take_target)

    assert str(raised.value).startswith(f"failed to delete {holding}: "), raised.value


class _Falsey:
    """A deleter that records its calls and is false, as an empty one might be."""

    def __init__(self) -> None:
        """Start with no calls."""
        self.calls: list[Path] = []

    def __len__(self) -> int:
        """Count the calls so far.

        Returns
        -------
        int
            Zero until called.
        """
        return len(self.calls)

    def __call__(self, path: Path, /, **_options: bool) -> bool:
        """Record the call and delete nothing.

        Returns
        -------
        bool
            That something was removed, as a deleter would.
        """
        self.calls.append(path)
        return False


@pytest.mark.parametrize("port", ["delete_directory", "delete_leftover"])
def test_a_false_deleter_is_still_the_one_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, port: str
) -> None:
    """Only an unset port gets the default; truth does not come into it."""
    target, holding = _stopped(tmp_path, monkeypatch)
    before = contents(target)
    deleter = _Falsey()
    # Stale for the directory deleter; in use, so only the leftover goes otherwise.
    activity = 1.0 if port == "delete_directory" else 9999.0

    # A mapping typed by value, since the port is chosen by name.
    injected: dict[str, typ.Any] = {port: deleter}

    inert_sweep(tmp_path, tmp_path, activity_getter=lambda _path: activity, **injected)

    expected = target if port == "delete_directory" else holding
    assert deleter.calls == [expected], "the injected port is called"
    assert contents(target) == before, "and nothing else deletes"


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (LeaseStatus.BUSY, "lease-held"),
        (LeaseStatus.FENCED, "lease-custody-pending"),
        (LeaseStatus.UNKNOWN, "lease-unknown"),
        (LeaseStatus.ACQUIRED, "lease-unknown"),
    ],
)
def test_leftover_requires_a_holder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: LeaseStatus, reason: str
) -> None:
    """Even a successful status without its lease must preserve the holding."""
    _, holding = _stopped(tmp_path, monkeypatch)
    delete = mock.Mock(side_effect=AssertionError("unleased leftover deletion"))
    request = dataclasses.replace(
        leftover_request(tmp_path, holding),
        lease_guard=RefusingLeases(status),
        delete=delete,
    )
    assert leftovers._finish_one(holding, request) == (reason, False), status
    delete.assert_not_called()
    assert holding.is_dir(), "unleased holding disappeared"


@pytest.mark.parametrize("change", ["redirect", "replace"])
def test_leftover_rechecks_the_path_after_acquisition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    """Reject a changed inode or a redirected parent leading to the same inode."""
    target, holding = _stopped(tmp_path, monkeypatch)
    original = holding.stat()
    cleanup = contextlib.ExitStack()
    request = leftover_request(tmp_path, holding)
    guard = mock.Mock(wraps=request.lease_guard)

    def acquire(path: Path) -> tuple:
        """Change the live name while the real registry lease is held.

        Returns
        -------
        tuple
            The original exclusive claim.
        """
        result = request.lease_guard.try_exclusive(path)
        assert result[1] is not None, "missed acquisition boundary"
        cleanup.callback(result[1].release)
        moved = tmp_path / "moved"
        if change == "redirect":
            target.rename(moved)
            target.symlink_to(moved, target_is_directory=True)
        else:
            holding.rename(moved)
            holding.mkdir()
            (holding / MARKER_NAME).write_bytes((moved / MARKER_NAME).read_bytes())
        return result

    guard.try_exclusive.configure_mock(side_effect=acquire)
    delete = mock.Mock(side_effect=AssertionError("changed leftover deletion"))
    attempt = dataclasses.replace(request, lease_guard=guard, delete=delete)
    with cleanup:
        assert leftovers._finish_one(holding, attempt) == ("path-replaced", False), (
            change
        )
    guard.try_exclusive.assert_called_once_with(target)
    delete.assert_not_called()
    assert (holding.stat().st_ino == original.st_ino) == (change == "redirect"), change
