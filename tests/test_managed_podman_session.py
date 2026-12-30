"""Exercise cooperative admission solely on private Git and metadata fixtures."""

import datetime as dt
import os
import typing as typ
from unittest import mock

import managed_podman_session as pilot
import pytest
import test_managed_podman as cases
from git_repo_support import init_repository, linked_worktree
from test_managed_podman import intent as intent
from test_managed_podman import task as task

from rust_cleanup import errors, mount_probe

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
    (task.parent / "podman-pilot-session" / "first-use").write_bytes(b"initial\n")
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


@pytest.mark.parametrize("fail_at", range(1, 11))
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
        assert set(case.pending()) == {earlier, later}, "lost exhausted history"
        with pytest.raises(ValueError, match="exhausted"), case.open():
            pass


@pytest.mark.parametrize("change", ["anchor", "root", "lease", "identical"])
def test_changed_provision_refuses(checkout: Path, task: Path, change: str) -> None:
    """Complete-looking replacement state never replaces original authority."""
    with _session(checkout) as live, live.provision(checkout) as case:
        match change:
            case "anchor":
                (case.folder.path / "anchor").write_bytes(b"complete")
            case "identical":
                anchor = case.folder.path / "anchor"
                saved = anchor.rename(case.folder.path / "original")
                anchor.write_bytes(saved.read_bytes())
                assert not saved.samefile(anchor), "replacement did not happen"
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


@pytest.mark.parametrize("source", ["default", "private", "unknown"])
def test_nested_mount_refuses_inventory(task: Path, source: str) -> None:
    """Inject a table observation without creating a host mount."""
    private = _stores(task / "candidate")
    defaults = _stores(task / "defaults")
    root = defaults.graph if source == "default" else private.run
    points = None if source == "unknown" else frozenset({os.fsencode(root / "alias")})
    with (
        mock.patch.object(mount_probe, "_read_mount_points", return_value=points),
        pytest.raises(ValueError, match="mount"),
    ):
        pilot.inventory({task: private}, defaults)


def test_expired_case_can_only_list_pending(checkout: Path, intent: dict) -> None:
    """Loss of a creation reply survives expiry and does not grant new work."""
    with _session(checkout) as live, live.provision(checkout) as case:
        with case.open() as held:
            attempt = held.begin(intent)
        live.clock = lambda: cases.NOW + dt.timedelta(days=3)
        with pytest.raises(ValueError, match="expired"), case.open():
            pass
        assert case.pending() == (attempt,), "unconfirmed creation lost"
    with pytest.raises(ValueError, match="released"):
        case.pending()


def test_inspection_cannot_recreate_a_lock(checkout: Path, task: Path) -> None:
    """Even a live bootstrap cannot infer an empty history from a missing lock."""
    with _session(checkout) as live, live.provision(checkout) as case:
        (task / "controller.lock").unlink()
        with pytest.raises(FileNotFoundError):
            case.pending()
        assert not (task / "controller.lock").exists(), "created state"


def test_same_bytes_before_writer_close(checkout: Path) -> None:
    """Replacement at the last sync cannot inherit the original writing result."""
    anchor = pilot.recovery(checkout) / "podman-pilot-bootstrap" / "anchor"
    sync = os.fsync
    replaced = []

    def switch(descriptor: int) -> None:
        """Replace just the completed anchor before its writer closes."""
        sync(descriptor)
        if replaced or not anchor.exists():
            return
        if anchor.read_bytes().count(b"\n") == 2:
            saved = anchor.rename(anchor.with_name("old"))
            anchor.write_bytes(saved.read_bytes())
            replaced.append(saved)

    with (
        _session(checkout) as live,
        mock.patch.object(os, "fsync", switch),
        pytest.raises(ValueError, match="anchor"),
        live.provision(checkout),
    ):
        pass
    assert replaced, "never reached complete anchor"


def test_replaced_controller_lock(checkout: Path, task: Path) -> None:
    """Both new admission and inspection require the provisioned inode."""
    with _session(checkout) as live, live.provision(checkout) as case:
        lock = task / "controller.lock"
        lock.rename(task / "previous")
        lock.touch(mode=0o600)
        with pytest.raises(ValueError, match="lock"):
            case.pending()
        with pytest.raises(ValueError, match="lock"), case.open():
            pass


def test_mount_change_under_exclusion(checkout: Path) -> None:
    """A clear first observation is insufficient for admission."""
    with _session(checkout) as live, live.provision(checkout) as case:
        nested = os.fsencode(live.defaults.graph / "mounted")
        with (
            mock.patch.object(
                mount_probe,
                "_read_mount_points",
                side_effect=[frozenset(), frozenset({nested})],
            ),
            pytest.raises(ValueError, match="mount"),
            case.open(),
        ):
            pass


def test_other_launcher_cannot_enter_during_final_sync(checkout: Path) -> None:
    """Compete with the original writer before complete bytes are durable."""
    other = linked_worktree(checkout, checkout.parent / "contender")
    anchor = pilot.recovery(checkout) / "podman-pilot-bootstrap" / "anchor"
    sync = os.fsync
    competed = []

    def compete(descriptor: int) -> None:
        """Pause the writer only while the second launcher tries exclusion."""
        if anchor.exists() and anchor.read_bytes().count(b"\n") == 2:
            with pytest.raises(ValueError, match="busy"), _session(other):
                pass
            competed.append(descriptor)
        sync(descriptor)

    with (
        _session(checkout) as live,
        mock.patch.object(os, "fsync", compete),
        live.provision(checkout) as case,
    ):
        assert not case.pending(), "new case has history"
    assert len(competed) == 2, "missed final writer or parent sync"


def test_inspection_rejects_malformed_history(checkout: Path, intent: dict) -> None:
    """A lost intent cannot turn a pending case into an empty result."""
    with _session(checkout) as live, live.provision(checkout) as case:
        with case.open() as held:
            attempt = held.begin(intent)
            path = held.root / attempt / "intent.json"
        path.write_bytes(b"{")
        with pytest.raises(ValueError, match="property name"):
            case.pending()


@pytest.mark.parametrize("failure", ["lost", "interrupted", "unprovisioned"])
def test_missing_session_marker_is_never_first_use(
    checkout: Path, failure: str
) -> None:
    """Missing state cannot mint a second session from the old directory."""
    directory = pilot.recovery(checkout) / "podman-pilot-session"
    marker = directory / "session.json"
    match failure:
        case "lost":
            with _session(checkout) as live:
                live.verify_session()
            marker.unlink()
        case "interrupted":
            with (
                mock.patch.object(pilot, "record", side_effect=OSError("lost write")),
                pytest.raises(OSError, match="lost write"),
                _session(checkout),
            ):
                pass
        case "unprovisioned":
            (directory / "first-use").unlink()
    with pytest.raises(FileNotFoundError), _session(checkout):
        pass
    assert not marker.exists(), "recreated a session"


@pytest.mark.parametrize("lost", ["first", "middle", "last", "all", "directory"])
def test_lost_generations_cannot_restore_capacity(
    checkout: Path, intent: dict, lost: str
) -> None:
    """Reopening loses confirmation but keeps the full inventory obligation."""
    with _session(checkout) as live, live.provision(checkout) as case:
        with case.open() as held:
            attempt = held.begin(intent)
            held.created(attempt, cases.OBJECT)
            for _ in range(8):
                held.retired(attempt, cases.OBJECT, absent=True, quiescent=True)
            directory = held.root / attempt
            if lost == "directory":
                directory.rename(checkout / "history")
            else:
                names = {
                    "first": ["retired.json"],
                    "middle": ["retired-4.json"],
                    "last": ["retired-7.json"],
                    "all": [path.name for path in directory.glob("retired*.json")],
                }
                for name in names[lost]:
                    (directory / name).unlink()
                with pytest.raises(ValueError, match="missing"):
                    held.retired(attempt, cases.OBJECT, absent=True, quiescent=True)
        with pytest.raises(ValueError, match="missing"):
            case.pending()
        with pytest.raises(ValueError, match="missing"), case.open():
            pass


def test_failed_retirement_still_consumes_slot(checkout: Path, intent: dict) -> None:
    """Losing the failed writer's bytes cannot make its slot reusable."""
    with _session(checkout) as live, live.provision(checkout) as case:
        with case.open() as held:
            attempt = held.begin(intent)
            held.created(attempt, cases.OBJECT)
            with (
                mock.patch.object(os, "fsync", side_effect=OSError("sync failed")),
                pytest.raises(OSError, match="sync failed"),
            ):
                held.retired(attempt, cases.OBJECT, absent=True, quiescent=True)
            (held.root / attempt / "retired.json").unlink()
        with pytest.raises(ValueError, match="missing"):
            case.pending()
