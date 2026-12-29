"""Exercise cooperative admission solely on private Git and metadata fixtures."""

import os
import typing as typ
from unittest import mock

import managed_podman_session as pilot
import pytest
import test_managed_podman as cases
from git_repo_support import init_repository, linked_worktree
from test_managed_podman import intent as intent
from test_managed_podman import task as task

from rust_cleanup import errors

if typ.TYPE_CHECKING:
    import contextlib
    from pathlib import Path


@pytest.fixture
def checkout(task: Path) -> Path:
    """Provide a real main repo with separate finite preallocated tasks.

    Returns
    -------
    Path
        The main checkout alongside the private sidecar.
    """
    for name in ("session", "bootstrap"):
        folder = task.parent / f"podman-pilot-{name}"
        folder.mkdir(mode=0o700)
        (folder / "scratch.toml").write_bytes((task / "scratch.toml").read_bytes())
    return init_repository(task.parents[2] / "example")


def test_worktrees_share_admission(checkout: Path, task: Path) -> None:
    """A linked checkout cannot reserve a second root or bypass a spent marker."""
    other = linked_worktree(checkout, checkout.parent / "other")
    assert pilot.recovery(other) == task.parent, "worktree-local root"
    with _session(checkout) as live:
        with pytest.raises(ValueError, match="busy"), _session(other):
            pass
        with live.provision(other) as case:
            with case.open() as held:
                assert held.root == task, "wrong controller"
            with case.open() as held:
                assert not held.pending(), "unexpected work"
        with pytest.raises(ValueError, match="released"), case.open():
            pass
    with pytest.raises(FileExistsError), _session(checkout):
        pass


@pytest.mark.parametrize("fail_at", range(1, 10))
def test_failed_provision_never_grants_authority(checkout: Path, fail_at: int) -> None:
    """Even complete anchor bytes cannot recover after a failed sync."""
    sync = os.fsync
    calls = []

    def fail(descriptor: int) -> None:
        """Fail just one persistence operation.

        Raises
        ------
        OSError
            At the selected boundary.
        """
        calls.append(descriptor)
        if len(calls) == fail_at:
            message = "injected synchronization failure"
            raise OSError(message)
        sync(descriptor)

    with _session(checkout) as live:
        with (
            mock.patch.object(os, "fsync", fail),
            pytest.raises((OSError, errors.CleanupError), match="sync"),
            live.provision(checkout),
        ):
            pass
        assert len(calls) == fail_at, "the fault was skipped or retried"
        with pytest.raises(ValueError, match="spent"), live.provision(checkout):
            pass


def test_older_exhausted_history_blocks_open(checkout: Path, intent: dict) -> None:
    """A newer attempt with spare generations cannot hide an exhausted older one."""
    with _session(checkout) as live, live.provision(checkout) as case:
        with case.open() as held:
            earlier = held.begin(intent)
            held.created(earlier, cases.OBJECT)
            held.retired(earlier, cases.OBJECT, absent=True, quiescent=True)
        for index in range(7):
            with case.open() as held:
                assert earlier in held.pending(), "confirmation survived reopening"
                held.retired(earlier, cases.OBJECT, absent=True, quiescent=True)
                if index == 0:
                    later = held.begin(cases._another(intent))
                    held.created(later, cases.OBJECT)
                held.retired(later, cases.OBJECT, absent=True, quiescent=True)
        with pytest.raises(ValueError, match="exhausted"), case.open():
            pass


@pytest.mark.parametrize("change", ["anchor", "root", "lease"])
def test_changed_provision_refuses(checkout: Path, task: Path, change: str) -> None:
    """Complete-looking replacement state never replaces original authority."""
    with _session(checkout) as live, live.provision(checkout) as case:
        match change:
            case "anchor":
                (case.folder.path / "anchor").write_bytes(b"complete")
            case "root":
                task.rename(task.with_name("old"))
                task.mkdir(mode=0o700)
            case "lease":
                (task / "scratch.toml").write_bytes(b"")
        with pytest.raises((ValueError, KeyError)), case.open():
            pass


def _stores(root: Path) -> pilot.Stores:
    """Allocate private, non-overlapping stand-ins for engine directories.

    Returns
    -------
    pilot.Stores
        Five separate owned directories.
    """
    paths = pilot.Stores(*(root / name for name in pilot.Stores._fields))
    for path in paths:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return paths


@pytest.mark.parametrize("change", ["other", "default", "linked", "nested"])
def test_store_overlap_is_refused(task: Path, change: str) -> None:
    """No private case may borrow another case's state or the default store."""
    first = _stores(task / "first")
    second = _stores(task / "second")
    defaults = _stores(task / "default")
    alias = task / "link"
    alias.symlink_to(first.graph)
    match change:
        case "other":
            second = second._replace(graph=first.run)
        case "default":
            second = second._replace(runtime=defaults.runtime)
        case "linked":
            second.temp.rename(task / "saved")
            alias.rename(second.temp)
        case "nested":
            path = second.graph / "child"
            path.mkdir(mode=0o700)
            second = second._replace(config=path)
    with pytest.raises(ValueError, match=r"overlap|link|second/temp"):
        pilot.inventory({task: first, task.parent: second}, defaults)


def test_changed_private_store_blocks_case(checkout: Path, task: Path) -> None:
    """A registered root cannot be replaced between reservation and use."""
    private = _stores(checkout / "stores")
    defaults = _stores(checkout / "defaults")
    with pilot.session(checkout, cases._now, {task.parent: private}, defaults) as live:
        private.graph.rename(checkout / "old")
        private.graph.mkdir(mode=0o700)
        with pytest.raises(ValueError, match="inventory"), live.provision(checkout):
            pass


def _session(checkout: Path) -> contextlib.AbstractContextManager[pilot.Session]:
    """Use the same trusted inventory for all worktrees.

    Returns
    -------
    contextlib.AbstractContextManager
        The single-use coordinator.
    """
    parent = pilot.recovery(checkout)
    return pilot.session(
        checkout,
        cases._now,
        {parent: _stores(parent / "private")},
        _stores(parent / "defaults"),
    )
