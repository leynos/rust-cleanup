"""Recheck canonical names after discovery and under the original target lease."""

import dataclasses
import os
import typing as typ

import pytest
from mount_support import nothing_mounted
from removal_support import contents, make_target, stop_after_two_moves
from sweep_support import inert_sweep

from rust_cleanup import sweep_discovery
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.diagnostics import CleanupOutcome
    from rust_cleanup.discovery import DiscoveryScan
    from rust_cleanup.filesystem import IdentityGetter, TargetResolution
    from rust_cleanup.lease_registry import Lease


@dataclasses.dataclass(slots=True)
class _Move:
    """Relocate the real parent, retaining the inode and original spelling."""

    roots: tuple[Path, Path]
    target: Path
    observed: Path
    source: Path
    destination: Path
    moved: bool = False

    def sweep(self, registry: LeaseRegistry) -> CleanupOutcome:
        """Run with a recent enclosing target for leftover-only interleavings.

        Returns
        -------
        CleanupOutcome
            The real cleanup result using private state and synthetic usage.
        """
        activity = 1.0 if self.observed == self.target else 9999.0
        return inert_sweep(
            self.roots,
            self.roots[0].parent,
            lease_guard=registry,
            mount_check=nothing_mounted,
            activity_getter=lambda _: activity,
        )

    def restore(self) -> None:
        """Undo only the test's own substitution before a fresh sweep."""
        assert self.source.readlink() == self.destination, self.source
        self.source.unlink()
        self.destination.rename(self.source)

    def redirect(self) -> None:
        """Prove that an identity comparison alone cannot detect this change."""
        assert not self.moved, "expected a single interleaving"
        before = self.observed.stat()
        self.source.rename(self.destination)
        self.source.symlink_to(self.destination, target_is_directory=True)
        assert os.path.samestat(before, self.observed.stat()), "the inode must match"
        assert self.observed.resolve(strict=True) != self.observed, "unchanged name"
        self.moved = True


def _during_lease(
    patch: pytest.MonkeyPatch, registry: LeaseRegistry, move: _Move
) -> None:
    """Wait until the real original lease excludes a second opener."""
    acquire = registry.try_exclusive

    def after_acquisition(path: Path) -> tuple[LeaseStatus, Lease | None]:
        """Move only after an independent exclusion observation.

        Returns
        -------
        tuple
            The original acquired descriptor and status.
        """
        status, lease = acquire(path)
        assert path == move.target, "unexpected lease"
        assert status is LeaseStatus.ACQUIRED, status
        assert lease is not None, "acquired without a handle"
        try:
            refusal, other = acquire(path)
            if other is not None:
                other.release()
            assert (refusal, other) == (LeaseStatus.BUSY, None), "lease must exclude"
            move.redirect()
        except BaseException:
            lease.release()
            raise
        return status, lease

    patch.setattr(registry, "try_exclusive", after_acquisition)


def _after_discovery(patch: pytest.MonkeyPatch, move: _Move) -> None:
    """Move after all root walks, before target and holding confinement."""
    original = sweep_discovery.veto_exempt_targets

    def after_walk(scan: DiscoveryScan) -> frozenset[Path]:
        """Confirm that the walk actually saw the candidate.

        Returns
        -------
        frozenset
            Unchanged discovery exemptions.
        """
        result = original(scan)
        assert move.observed in {*scan.targets, *scan.leftovers}, scan
        move.redirect()
        return result

    patch.setattr(sweep_discovery, "veto_exempt_targets", after_walk)


def _during_resolution(patch: pytest.MonkeyPatch, move: _Move) -> None:
    """Change the canonical path between confinement and target identification."""
    original = sweep_discovery.resolve_target

    def identifying(path: Path, identity_getter: IdentityGetter) -> TargetResolution:
        """Verify the original name reaches actual strict resolution.

        Returns
        -------
        TargetResolution
            The real identity from the redirected location.
        """
        assert path == move.target, path
        move.redirect()
        return original(path, identity_getter)

    patch.setattr(sweep_discovery, "resolve_target", identifying)


def _arrange(
    tmp_path: Path, patch: pytest.MonkeyPatch, kind: str, change: str
) -> _Move:
    """Prepare private, same-device fixtures with both effective roots present.

    Returns
    -------
    _Move
        A real eligible target or a stopped removal with a complete marker.
    """
    first, second = tmp_path / "first", tmp_path / "second"
    second.mkdir()
    target = make_target(first)
    observed = stop_after_two_moves(target, patch) if kind == "holding" else target
    source = {"root": first, "leaf": target}.get(change, target.parent)
    destination = (tmp_path if change == "outside" else second) / "relocated"
    return _Move((first, second), target, observed, source, destination)


def _assert_removed(move: _Move, result: CleanupOutcome) -> None:
    """Confirm no-op implementations cannot pass the stable or restored row."""
    holding = move.observed != move.target
    assert not move.observed.exists(), "verified original content was not removed"
    assert result.deleted == int(not holding), result
    assert result.leftovers.removed == ((move.observed,) if holding else ()), result
    assert not result.leftovers.failures, result


@pytest.mark.parametrize(
    "scenario",
    [
        ("target", "unchanged", "none"),
        ("holding", "unchanged", "none"),
        ("target", "discovery", "parent"),
        ("target", "resolution", "parent"),
        ("target", "lease", "parent"),
        ("holding", "discovery", "parent"),
        ("holding", "lease", "parent"),
        ("target", "discovery", "leaf"),
        ("target", "resolution", "leaf"),
        ("holding", "lease", "leaf"),
        ("target", "resolution", "outside"),
        ("target", "lease", "root"),
        ("holding", "lease", "root"),
        ("target", "lease", "outside"),
        ("holding", "lease", "outside"),
    ],
)
def test_only_the_planned_name_may_be_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scenario: tuple[str, str, str]
) -> None:
    """A move can preserve the device, inode, marker and union of eligible roots."""
    kind, moment, change = scenario
    move = _arrange(tmp_path, monkeypatch, kind, change)
    before = contents(move.observed)
    assert before, "empty control"
    registry = LeaseRegistry(tmp_path / "registry")
    with monkeypatch.context() as patch:
        match moment:
            case "lease":
                _during_lease(patch, registry, move)
            case "discovery":
                _after_discovery(patch, move)
            case "resolution":
                _during_resolution(patch, move)
        result = move.sweep(registry)
    if moment == "unchanged":
        _assert_removed(move, result)
        return
    assert move.moved, "substitution did not execute"
    actual = move.destination / move.observed.relative_to(move.source)
    assert actual.is_dir(), f"removed redirected {kind}"
    assert contents(actual) == before, "partial deletion through a redirected name"
    assert result.deleted == 0, result
    assert not result.leftovers.removed, result
    assert not result.leftovers.failures, result
    if moment in {"discovery", "resolution"}:
        assert not result.filesystems, "planned a different canonical target"
    move.restore()
    _assert_removed(move, move.sweep(registry))
