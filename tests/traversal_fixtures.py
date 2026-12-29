"""Owned traversal fixtures and their independently declared path envelope.

These helpers prepare ages, snapshot files and allow only declared whole-tree
holding copies. They run outside the observer window and never authorize
cleanup. For example, atimes(trees.targets) does not read file contents.
"""

import contextlib
import dataclasses
import os
import re
import stat
import typing as typ
from pathlib import Path

from conftest import make_target
from fallback_support import partial_target
from git_repo_support import init_repository
from matrix_contract import require
from relisting_support import write_unit
from test_group_survival_properties import _everything
from test_mixed_policy import DAY, NOW

from rust_cleanup import CACHEDIR_TAG
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_vocabulary import GroupLayout


@dataclasses.dataclass(frozen=True, slots=True)
class Trees:
    """The fixture's explicit target roles, independent of observed selection."""

    root: Path
    cold: Path
    retained: Path
    fallback: Path

    @property
    def targets(self) -> tuple[Path, ...]:
        """The three identified targets in declared role order."""
        return self.cold, self.retained, self.fallback


@dataclasses.dataclass(frozen=True, slots=True)
class Baseline:
    """Pre-observation payload, judged times and permitted listing paths."""

    payload: dict[Path, dict]
    times: dict[Path, int]
    declared: set[str]


def capture(trees: Trees, processes: Path) -> Baseline:
    """Record physical oracles outside the active audit callback window.

    Returns
    -------
    Baseline
        Only owned fixture paths, including specified absent Cargo probes.
    """
    declared = {str(trees.root), str(processes)} | {
        str(path) for path in trees.root.rglob("*") if path.is_dir()
    }
    declared.update(
        str(target / "debug" / name)
        for target in trees.targets
        for name in (".fingerprint", "deps", "incremental")
    )
    return Baseline(
        {target: _everything(target) for target in trees.targets},
        atimes(trees.targets),
        declared,
    )


def plant(home: Path, layout: GroupLayout, *, fallback_group: bool = False) -> Trees:
    """Prepare ages and real ignored-Git evidence before any observer starts.

    Returns
    -------
    Trees
        Two whole candidates and a recent parent with one eligible old group.
    """
    root = home / "roots"
    cold = make_target(root, "cold", NOW - 40 * DAY)
    retained = make_target(root, "retained", NOW - 30)
    if fallback_group:
        (retained / CACHEDIR_TAG).unlink()
        partial_target(init_repository(retained.parent))
        fingerprint = retained / "debug/.fingerprint/demo-0123456789abcdef"
        fingerprint.rename(fingerprint.with_name("demo-1111111111111111"))
    write_unit(retained, layout)
    for path in (retained / "debug").rglob("*"):
        os.utime(path, (NOW - 5 * DAY, NOW - 5 * DAY))
    fallback = partial_target(init_repository(root / "fallback"))
    for path in fallback.rglob("*"):
        os.utime(path, (NOW - 40 * DAY, NOW - 40 * DAY))
    return Trees(root, cold, retained, fallback)


def declared_path(path: str | None, trees: Trees, declared: set[str]) -> bool:
    """Allow only declared directories or their real whole-removal holding copy.

    Returns
    -------
    bool
        A random holding name may vary, but its parent and contents cannot.
    """
    if path is not None and str(Path(path)) in declared:
        return True
    if path is None:
        return False
    for target in trees.targets:
        below = (
            Path(path).relative_to(target)
            if Path(path).is_relative_to(target)
            else None
        )
        if below and re.fullmatch(
            r"\.rust-cleanup-removing-[0-9a-f]{16}", below.parts[0]
        ):
            return str(target.joinpath(*below.parts[1:])) in declared
    return False


def atimes(targets: tuple[Path, ...]) -> dict[Path, int]:
    """Snapshot judged file times outside the observation window.

    Returns
    -------
    dict
        File access times; this query never opens file contents.
    """
    return {
        path: found.st_atime_ns
        for target in targets
        for path in target.rglob("*")
        if stat.S_ISREG((found := path.lstat()).st_mode)
    }


@contextlib.contextmanager
def _unreadable(target: Path) -> cabc.Generator[None]:
    """Own and restore the one target's real permission refusal.

    Yields
    ------
    None
        While directory inspection really refuses on this host.

    Raises
    ------
    AssertionError
        If the host does not enforce the owned fixture's permissions.
    """
    original = target.stat().st_mode & 0o7777
    try:
        target.chmod(0)
        try:
            with os.scandir(target):
                message = "owned fixture did not refuse directory inspection"
                raise AssertionError(message)
        except PermissionError:
            pass
        yield
    finally:
        target.chmod(original)


@contextlib.contextmanager
def _held_shared(home: Path, target: Path) -> cabc.Generator[None]:
    """Hold a verified actual shared descriptor over the entire invocation.

    Yields
    ------
    None
        After a real exclusive attempt demonstrates kernel exclusion.
    """
    with contextlib.ExitStack() as scope:
        registry = LeaseRegistry(home / "leases")
        status, lease = registry.acquire_shared(target, wait=False)
        require(
            status is LeaseStatus.ACQUIRED and lease is not None,
            "fixture shared lease was not acquired",
        )
        if lease is not None:
            scope.callback(lease.release)
        refused, unexpected = registry.try_exclusive(target)
        if unexpected is not None:
            unexpected.release()
        require(
            refused is LeaseStatus.BUSY and unexpected is None,
            "held descriptor did not exclude cleanup",
        )
        yield


@contextlib.contextmanager
def directed(home: Path, trees: Trees, mode: str) -> cabc.Generator[None]:
    """Hold only the named actual permission or lease fault over one sweep.

    Yields
    ------
    None
        A source fixture with no unrelated fault or changed cleaner policy.
    """
    with contextlib.ExitStack() as scope:
        if mode == "incomplete":
            scope.enter_context(_unreadable(trees.retained))
        if mode == "refuse":
            scope.enter_context(_held_shared(home, trees.retained))
        yield
