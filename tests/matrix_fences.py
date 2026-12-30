"""Exercise private persistent custody links independently of a live holder."""

import contextlib
import dataclasses
import fcntl
import os
import typing as typ

from matrix_contract import require

from rust_cleanup import lease_registry, lease_sidecar
from rust_cleanup.custody_environment import KERNEL
from rust_cleanup.custody_fences import _fence, _remove_fences
from rust_cleanup.lease_identity import reclaim_unit
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


_PINNED_LINKS = 2


@dataclasses.dataclass(frozen=True, slots=True)
class _Pin:
    """A single marker bound to the descriptor originally locked by this test."""

    marker: Path
    lock: Path
    held: os.stat_result

    def verify(self, links: int) -> None:
        """Check exact names, identity, link count and absence of a live holder."""
        require(self.marker.parent == self.lock.parent, self.marker)
        require(self.marker.suffix == ".pending", self.marker)
        require(self.marker.stem.partition(".")[0] == self.lock.stem, self.marker)
        current = self.lock.lstat()
        require(os.path.samestat(current, self.held), self.lock)
        require(current.st_nlink == links, current)
        if links == _PINNED_LINKS:
            require(os.path.samestat(current, self.marker.lstat()), self.marker)
        else:
            require(not self.marker.exists(follow_symlinks=False), self.marker)
        with self.lock.open("rb") as probe:
            require(os.path.samestat(current, os.fstat(probe.fileno())), self.lock)
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _pin(registry: lease_registry.LeaseRegistry, target: Path) -> list[_Pin]:
    """Arm links in this fixture's registry and close all shared descriptors.

    Returns
    -------
    list[_Pin]
        The exact markers this fixture owns, in descriptor order.

    Raises
    ------
    AssertionError
        If the private target cannot be leased without waiting.
    """
    directory = registry.directory
    home = directory.parent
    require(directory.name == "leases", directory)
    require(directory.resolve() == directory, directory)
    require(home.stat().st_uid == os.getuid(), home)
    require(target.resolve(strict=True) == target, target)
    require(home in target.parents, target)
    unit = reclaim_unit(target)
    require(home in unit.parents, unit)
    status, held = registry.acquire_shared(target, wait=False)
    if held is None:
        raise AssertionError(status)
    with held:
        require(status is LeaseStatus.ACQUIRED and held.unit == unit, status)
        heads = tuple(dict.fromkeys((unit, target)))
        locks = [
            directory / f"{lease_sidecar.digest(head)}{lease_registry.LOCK_SUFFIX}"
            for head in heads
        ]
        identities = [os.fstat(fd) for fd in held.descriptors]
        for lock, identity in zip(locks, identities, strict=True):
            require(os.path.samestat(lock.lstat(), identity), lock)
            require(identity.st_nlink == 1, identity)
        markers = _fence(directory, held.descriptors, KERNEL, lambda _category: None)
        return list(map(_Pin, markers, locks, identities, strict=True))


def _claim(
    observer: lease_registry.LeaseRegistry, target: Path, expected: LeaseStatus
) -> None:
    """Require the precise non-blocking outcome and release any acquisition."""
    status, handle = observer.try_exclusive(target)
    try:
        require(status is expected, status)
        require((handle is not None) == (expected is LeaseStatus.ACQUIRED), handle)
        if handle is not None:
            require(handle.unit == reclaim_unit(target), handle.unit)
    finally:
        if handle is not None:
            handle.release()


@contextlib.contextmanager
def fenced(
    registry: lease_registry.LeaseRegistry, target: Path
) -> cabc.Generator[None]:
    """Expose an unheld, persistently fenced unit only for the enclosed sweep.

    Yields
    ------
    None
        A separate observer has confirmed inspection and refusal on real links.
    """
    observer = lease_registry.LeaseRegistry(registry.directory)
    pins = _pin(observer, target)
    try:
        for pin in pins:
            pin.verify(_PINNED_LINKS)
        require(observer.inspect(target) is LeaseStatus.FENCED, target)
        _claim(observer, target, LeaseStatus.FENCED)
        yield
    finally:
        for pin in pins:
            pin.verify(_PINNED_LINKS)
        _remove_fences([pin.marker for pin in pins], KERNEL)
        for pin in pins:
            pin.verify(1)
        _claim(observer, target, LeaseStatus.ACQUIRED)
