"""Observe real group operations with deterministic normal usage histories."""

import os
import typing as typ
from unittest import mock

import pytest
from conftest import synthetic_identity
from profile_guard_support import REQUIRED, states
from test_artefact_preview import OLD, _sweep, _target, make_group

from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.pressure import Mode
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from pathlib import Path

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
            assert states(first / "debug") == dict.fromkeys(REQUIRED, "free"), first
            status, held = registry.acquire_shared(first, wait=False)
            if held is not None:
                held.release()
            assert status is LeaseStatus.BUSY, "outer lease released before refresh"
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
