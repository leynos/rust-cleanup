"""Fault controls for the matrix's private custody fixture and its provenance."""

import contextlib
import typing as typ

import pytest
from matrix_fences import fenced
from matrix_receipt import origin

from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_fence_origins() -> None:
    """Distinguish physical evidence, injected failure and an unreached stage."""
    for axis in ("lease", "outer"):
        assert origin(axis, "fenced") == "real", axis
        assert origin(axis, "unknown") == "injected", axis
        assert origin(axis, None) == "unreached", axis


def test_private_scope(tmp_path: Path) -> None:
    """Reject a real target in a different private home before leasing it."""
    home = tmp_path / "private"
    home.mkdir(mode=0o700)
    target = tmp_path / "foreign" / "target"
    target.mkdir(parents=True)
    registry = LeaseRegistry(home / "leases")
    with pytest.raises(AssertionError, match="foreign"), fenced(registry, target):
        pytest.fail(f"fixture accepted unrelated target {target} for {home}")
    assert not registry.directory.exists(), registry.directory


def test_nested_markers(tmp_path: Path) -> None:
    """Pin unit and exact-path locks without disturbing an unrelated marker."""
    unit = tmp_path / "outer" / "target"
    target = unit / "inner" / "target"
    target.mkdir(parents=True)
    registry = LeaseRegistry(tmp_path / "leases")
    other = registry.directory / "unrelated.pending"
    with fenced(registry, target):
        assert registry.inspect(unit) is LeaseStatus.FENCED, unit
        assert len(list(registry.directory.glob("*.pending"))) == 2, registry.directory
        other.write_bytes(b"protected")
    assert list(registry.directory.glob("*.pending")) == [other], registry.directory
    assert other.read_bytes() == b"protected", other


def test_replaced_marker(tmp_path: Path) -> None:
    """Keep a substituted name even when the original link count is unchanged."""
    target = tmp_path / "target"
    target.mkdir()
    registry = LeaseRegistry(tmp_path / "leases")
    with contextlib.ExitStack() as release:
        release.enter_context(fenced(registry, target))
        (marker,) = registry.directory.glob("*.pending")
        moved = marker.rename(marker.with_suffix(".saved"))
        marker.write_bytes(b"new inode")
        with pytest.raises(AssertionError, match="pending"):
            release.close()
    assert marker.read_bytes() == b"new inode", marker
    assert moved.stat().st_nlink == 2, moved
