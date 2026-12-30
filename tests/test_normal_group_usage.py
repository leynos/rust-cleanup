"""Observe real group operations with deterministic normal usage histories."""

import os
import tempfile
from pathlib import Path
from unittest import mock

import pytest
from conftest import synthetic_identity
from hypothesis import given, settings
from hypothesis import strategies as st
from profile_guard_support import REQUIRED, states
from test_artefact_preview import OLD, _sweep, _target, make_group
from test_fixed_selection import _check_files, observed_removals

from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.pressure import Mode
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.state import StateStore

pytestmark = pytest.mark.usefixtures("isolate_xdg")


@pytest.mark.parametrize("case", ["complete", "refuse", "partial", "guard", "disabled"])
def test_normal_reading_tracks_remover_entry(tmp_path: Path, case: str) -> None:
    """An entered but refused first call differs from an unacquired guard."""
    target = _target(tmp_path, "retained")
    unit = make_group(target)
    output = target / f"debug/deps/libp-{unit}.rlib"
    if case == "guard":
        (target / "debug/.cargo-lock").unlink()
    readings = mock.Mock(side_effect=[12.0, 11.0])
    real = os.unlink

    def unlink(name: str, *, dir_fd: int | None = None) -> None:
        """Refuse either the output or the first metadata file.

        Raises
        ------
        PermissionError
            At the selected first or second operation.
        """
        if dir_fd is not None and (case, name) in {
            ("refuse", output.name),
            ("partial", "lib-p"),
        }:
            raise PermissionError
        real(name, dir_fd=dir_fd)

    with mock.patch.object(os, "unlink", unlink):
        result = _sweep(
            tmp_path,
            dry_run=False,
            prune_groups=case != "disabled",
            usage_getter=readings,
            lease_guard=LeaseRegistry(tmp_path / "leases"),
            monotonic=lambda: 0.0,
        )
    entered = case not in {"guard", "disabled"}
    assert readings.call_args_list == [mock.call(tmp_path)] * (1 + entered), (
        result.group_records
    )
    assert output.exists() == (case not in {"complete", "partial"}), case
    assert not result.unresolved_pressure, result
    assert tuple(result) == (1, 0), result
    if entered:
        expected = {"complete": "completed", "refuse": "preserved", "partial": "failed"}
        (record,) = result.group_records
        assert record.state == expected[case], record


def test_unknown_normal_reading_stops_only_one_filesystem(tmp_path: Path) -> None:
    """A lost reading withholds the previous mode write and a later profile."""
    first, other = (_target(tmp_path, name) for name in ("a", "b"))
    make_group(first)
    make_group(first, "b", OLD + 1, "release")
    make_group(other, "c", OLD + 2)
    store = StateStore(tmp_path / "modes.json")
    store.set_mode(synthetic_identity(first.parent), Mode.PRESSURE)
    store.save()
    registry = LeaseRegistry(tmp_path / "leases")
    messages = []
    reads = []

    def usage(mount: Path) -> float:
        """Lose the first device after one removal.

        Returns
        -------
        float
            A normal initial or subsequent measurement.

        Raises
        ------
        OSError
            After the first device changes.
        """
        reads.append(mount)
        if mount == first.parent and reads.count(mount) == 2:
            _check_refresh_leases(registry, first)
            raise OSError
        return 10.0

    def warn(message: str) -> None:
        """Require warning delivery outside both leases."""
        status, held = registry.acquire_shared(first, wait=False)
        if held is not None:
            held.release()
        assert status is LeaseStatus.ACQUIRED, "warning under lease"
        messages.append(message)

    result = _sweep(
        tmp_path,
        dry_run=False,
        prune_groups=True,
        usage_getter=usage,
        lease_guard=registry,
        state_store=store,
        identity_getter=lambda path: synthetic_identity(path.parent),
        warn=warn,
        monotonic=lambda: 0.0,
    )
    assert reads == [first.parent, other.parent] * 2, reads
    assert not result.unresolved_pressure, result
    assert len(messages) == 1, messages
    assert "usage is unavailable" in messages[0], messages
    assert [r.state for r in result.group_records] == [
        "completed",
        "preserved",
        "completed",
    ], result
    assert not list((first / "debug/deps").iterdir()), first
    assert list((first / "release/deps").iterdir()), first
    assert not list((other / "debug/deps").iterdir()), other
    restored = StateStore(store.path)
    restored.load(messages.append)
    assert restored.mode_for(synthetic_identity(first.parent)) is Mode.PRESSURE, (
        restored
    )
    assert restored.mode_for(synthetic_identity(other.parent)) is Mode.NORMAL, restored


@settings(max_examples=9, deadline=None)
@given(mounts=st.integers(2, 4), stop=st.integers(1, 3))
def test_unreadable_usage_limits_only_the_affected_prefix(
    mounts: int, stop: int
) -> None:
    """Lose a post-entry reading within a unit or on its last position."""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        targets = []
        for index in range(mounts):
            first = _target(root, f"m{index}/first")
            second = _target(root, f"m{index}/second")
            for age, digit in enumerate("abc"):
                make_group(first, digit, OLD + age)
            make_group(second, "d", OLD + 3)
            targets.append((first, second))
        _lose_reading(root, targets, stop)


def _lose_reading(root: Path, targets: list[tuple[Path, Path]], stop: int) -> None:
    """Check the read boundary under the actual lease and compare disk prefixes."""
    registry = LeaseRegistry(root / "leases")
    store = StateStore(root / "modes.json")
    affected = targets[0][0]
    lost = affected.parent.parent
    store.set_mode(synthetic_identity(lost), Mode.PRESSURE)
    store.save()
    reads: list[Path] = []
    messages: list[str] = []

    def usage(mount: Path) -> float:
        """Fail after the chosen attempt, excluding the planning read.

        Returns
        -------
        float
            Normal usage for each other observation.

        Raises
        ------
        OSError
            When the affected mount becomes unreadable.
        """
        reads.append(mount)
        if mount == lost and reads.count(mount) == stop + 1:
            _check_refresh_leases(registry, affected)
            raise OSError
        return 10.0

    with observed_removals() as remove:
        _sweep(
            root,
            dry_run=False,
            prune_groups=True,
            usage_getter=usage,
            lease_guard=registry,
            state_store=store,
            identity_getter=lambda path: synthetic_identity(path.parent.parent),
            warn=messages.append,
            monotonic=lambda: 0.0,
        )
    restored = StateStore(store.path)
    restored.load(messages.append)
    assert len(messages) == 1, messages
    assert "usage is unavailable" in messages[0], messages
    attempts = [call.args[0].group for call in remove.call_args_list]
    actual = [(g.target, g.hash) for g in attempts]
    assert actual == _expected_prefix(targets, stop, reads, restored), actual


def _expected_prefix(
    targets: list[tuple[Path, Path]], stop: int, reads: list[Path], restored: StateStore
) -> list[tuple[Path, str]]:
    """Check each filesystem and derive the expected attempts from fixture order.

    Returns
    -------
    list[tuple[Path, str]]
        The affected prefix followed by every other mount in full.
    """
    lost = targets[0][0].parent.parent
    expected = []
    for first, second in targets:
        mount = first.parent.parent
        count = stop if mount == lost else 4
        assert reads.count(mount) == 1 + count, reads
        mode = Mode.PRESSURE if mount == lost else Mode.NORMAL
        assert restored.mode_for(synthetic_identity(mount)) is mode, restored
        positions = [(first, "a"), (first, "b"), (first, "c"), (second, "d")]
        for index, (target, digit) in enumerate(positions):
            _check_files(target, digit, retained=index >= count)
        expected.extend((target, digit * 16) for target, digit in positions[:count])
    return expected


def _check_refresh_leases(registry: LeaseRegistry, target: Path) -> None:
    """Require a free inner guard and continuing outer exclusion at refresh."""
    assert states(target / "debug") == dict.fromkeys(REQUIRED, "free"), target
    status, held = registry.acquire_shared(target, wait=False)
    if held is not None:
        held.release()
    assert status is LeaseStatus.BUSY, "outer lease released before refresh"


@pytest.mark.parametrize(("elapsed", "expired"), [(4.999, False), (5.0, True)])
def test_usage_time_counts_against_hold(
    tmp_path: Path, elapsed: float, *, expired: bool
) -> None:
    """The first reread alone can consume the remaining unit hold."""
    target = _target(tmp_path, "kept")
    make_group(target)
    make_group(target, "b", OLD + 1, "release")
    registry = LeaseRegistry(tmp_path / "leases")
    readings = []

    def usage(mount: Path) -> float:
        """Advance the clock only during the first reread.

        Returns
        -------
        float
            Normal usage throughout the batch.
        """
        if len(readings) == 1:
            _check_refresh_leases(registry, target)
        readings.append(mount)
        return 10.0

    result = _sweep(
        tmp_path,
        dry_run=False,
        prune_groups=True,
        usage_getter=usage,
        lease_guard=registry,
        monotonic=lambda: elapsed if len(readings) >= 2 else 0.0,
    )
    first, second = result.group_records
    assert first.state == "completed", first
    assert second.state == ("preserved" if expired else "completed"), second
    assert second.reason == ("batch-hold-time" if expired else None), second
    assert readings == [tmp_path] * (2 if expired else 3), readings
    _check_files(target, "a", retained=False)
    _check_files(target, "b", retained=expired, name="release")
