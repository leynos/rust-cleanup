"""Check single-coordinator admission with real, independent Git repositories."""

import hashlib
import os
import threading
import typing as typ
from concurrent.futures import ThreadPoolExecutor

import managed_podman_session as pilot
import pytest
from git_repo_support import init_repository, linked_worktree
from installed_lane_output import RECEIPT_LIMIT, record
from installed_wheel import identity
from managed_podman_inventory import _Coordinator, coordinate
from test_managed_podman import _now
from test_managed_podman import task as task
from test_managed_podman_session import _stores
from test_managed_podman_session import checkout as checkout

if typ.TYPE_CHECKING:
    from pathlib import Path


def _digest(path: Path) -> str:
    """Represent the independently delivered pin in this fixture.

    Returns
    -------
    str
        The original digest before any displacement or change.
    """
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def roster(checkout: Path, task: Path) -> tuple[Path, Path, dict]:
    """Register a separate pending checkout and the original main checkout.

    Returns
    -------
    tuple
        Inventory location, pending checkout and closed administrative input.
    """
    other = init_repository(checkout.parent / "second")
    pending = pilot.recovery(other)
    pending.mkdir(parents=True)
    cases = {
        task.parent: _stores(task.parent / "private"),
        pending: _stores(pending / "private"),
    }
    value = {
        "coordinator": str(checkout),
        "session": identity(task.parent / "podman-pilot-session"),
        "bindings": [
            [identity(root), identity(root / ".git"), identity(folder)]
            for root, folder in ((checkout, task.parent), (other, pending))
        ],
        "checkouts": [str(checkout), str(other)],
        "pending": [str(other)],
        "inventory": pilot.inventory(cases, _stores(task.parent / "defaults")),
    }
    return task.parent / "podman-pilot-session/inventory.json", other, value


def test_single_admission(checkout: Path, roster: tuple[Path, Path, dict]) -> None:
    """Require one flock, independent main checkouts and a spent grant."""
    path, other, value = roster
    record(path, value)
    pin = _digest(path)
    with coordinate(checkout, lambda: (checkout, pin), _now) as owner:
        with (
            pytest.raises(ValueError, match="busy"),
            coordinate(checkout, lambda: (checkout, pin), _now),
        ):
            pass
        assert pilot.recovery(other) in owner.cases, "lost pending stores"
        with owner.provision(checkout) as active, active.open() as held:
            assert not held.pending(), "unexpected pending activity"
    with (
        pytest.raises(FileExistsError),
        coordinate(checkout, lambda: (checkout, pin), _now),
    ):
        pass


@pytest.mark.parametrize(
    "change",
    [
        "replace",
        "edit",
        "extra-link",
        "default",
        "stale",
        "pending-store",
        "removed",
    ],
)
def test_live_grant(
    checkout: Path, roster: tuple[Path, Path, dict], change: str
) -> None:
    """Recheck under the original exclusion on every journal opening."""
    path, other, value = roster
    record(path, value)
    pin = _digest(path)
    with (
        coordinate(checkout, lambda: (checkout, pin), _now) as owner,
        owner.provision(checkout) as active,
    ):
        match change:
            case "replace":
                path.rename(path.with_suffix(".old"))
                record(path, value)
            case "edit":
                path.write_bytes(path.read_bytes() + b" ")
            case "extra-link":
                os.link(path, path.with_suffix(".alias"))
            case "stale":
                pin = "0" * 64
            case "removed":
                path.unlink()
            case "pending-store":
                store = owner.cases[pilot.recovery(other)].graph
                store.rename(store.with_suffix(".old"))
                store.mkdir(mode=0o700)
            case _:
                default = owner.defaults.temp
                default.rename(default.with_suffix(".old"))
                default.mkdir(mode=0o700)
        with pytest.raises((ValueError, FileNotFoundError)), active.open():
            pass


@pytest.mark.parametrize(
    "change", ["pin", "unknown", "linked", "duplicate", "pending", "missing", "other"]
)
def test_bad_roster(
    checkout: Path, roster: tuple[Path, Path, dict], change: str
) -> None:
    """Invalid administrative evidence must fail before first-use consumption."""
    path, other, value = roster
    match change:
        case "unknown":
            value["extra"] = False
        case "linked":
            value["checkouts"][1] = str(
                linked_worktree(other, checkout.parent / "linked")
            )
            value["pending"] = value["checkouts"][1:]
        case "duplicate":
            value["checkouts"].append(str(other))
        case "pending":
            value["pending"] = ["missing"]
        case "missing":
            value["checkouts"].pop()
        case "other":
            value["coordinator"] = str(other)
    record(path, value)
    pin = "0" * 64 if change == "pin" else _digest(path)
    message = {
        "pin": "stale inventory",
        "unknown": "different pilot inventory",
        "linked": "not the registered main checkout",
        "duplicate": "repeated pilot path",
        "pending": "invalid pilot path",
        "missing": "unknown pending case",
        "other": "different pilot inventory",
    }[change]
    with (
        pytest.raises(ValueError, match=message),
        coordinate(checkout, lambda: (checkout, pin), _now),
    ):
        pass
    assert (path.parent / "first-use").is_file(), change
    assert not (path.parent / "session.json").exists(), change


def test_independent_contenders(
    checkout: Path, roster: tuple[Path, Path, dict]
) -> None:
    """Two sessions compete under one real lock while foreign checkouts refuse."""
    path, other, value = roster
    record(path, value)
    pin = _digest(path)
    linked = linked_worktree(checkout, checkout.parent / "linked")
    contenders = (checkout, checkout, other, linked)
    barrier = threading.Barrier(len(contenders), timeout=30)

    def compete(root: Path) -> str:
        """Hold the admitted session until every contender has an outcome.

        Returns
        -------
        str
            A concrete admission or the reason for refusal.
        """
        barrier.wait()
        try:
            with coordinate(root, lambda: (checkout, pin), _now):
                barrier.wait()
                return "admitted"
        except ValueError as error:
            barrier.wait()
            return str(error)

    with ThreadPoolExecutor(max_workers=len(contenders)) as pool:
        results = list(pool.map(compete, contenders))
    assert sorted(results[:2]) == ["admitted", "pilot directory busy"], results
    assert results[2:] == ["wrong coordinator"] * 2, results


def test_pending_root_is_never_provisioned(
    checkout: Path, roster: tuple[Path, Path, dict]
) -> None:
    """A pending root participates in overlap checks but cannot receive a grant."""
    path, other, value = roster
    record(path, value)
    pin = _digest(path)
    with coordinate(checkout, lambda: (checkout, pin), _now) as owner:
        with pytest.raises(ValueError, match="unregistered"), owner.provision(other):
            pass
        with pytest.raises(ValueError, match="spent"), owner.provision(checkout):
            pass


@pytest.mark.parametrize(
    "change", ["duplicate-key", "malformed", "unsafe", "oversized", "expired", "mount"]
)
def test_invalid_before_consumption(
    checkout: Path,
    roster: tuple[Path, Path, dict],
    change: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Independently pinned bytes can still fail format or ownership checks."""
    path, _, value = roster
    record(path, value)
    match change:
        case "duplicate-key":
            path.write_bytes(b'{"pending": [],' + path.read_bytes()[1:])
        case "malformed":
            path.write_bytes(b"{")
        case "unsafe":
            path.chmod(0o666)
        case "oversized":
            path.write_bytes(b" " * (RECEIPT_LIMIT + 1))
        case "expired":
            lease = path.parent / "scratch.toml"
            lease.write_bytes(lease.read_bytes().replace(b"2026-", b"2000-"))
        case _:
            monkeypatch.setattr(pilot.mount_probe, "_read_mount_points", lambda: None)
    pin = _digest(path)
    message = {
        "duplicate-key": "different pilot inventory",
        "malformed": "Expecting property name",
        "unsafe": "unsafe pilot journal file",
        "oversized": "oversized inventory",
        "expired": "expired pilot journal lease",
        "mount": "unknown store mounts",
    }[change]
    with (
        pytest.raises(ValueError, match=message),
        coordinate(checkout, lambda: (checkout, pin), _now),
    ):
        pass
    assert (path.parent / "first-use").read_bytes() == b"initial\n", change


def test_revoked_before_consumption(
    checkout: Path, roster: tuple[Path, Path, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Revocation during first-use validation must leave the grant unspent."""
    path, _, value = roster
    record(path, value)
    pin = _digest(path)
    read = pilot.small

    def revoke(source: Path, limit: int) -> bytes:
        """Change the current pin on return from the first-use check.

        Returns
        -------
        bytes
            Genuine initial grant contents.
        """
        nonlocal pin
        data = read(source, limit)
        if source.name == "first-use":
            pin = "0" * 64
        return data

    monkeypatch.setattr(pilot, "small", revoke)
    with (
        pytest.raises(ValueError, match="stale inventory"),
        coordinate(checkout, lambda: (checkout, pin), _now),
    ):
        pass
    assert (path.parent / "first-use").is_file(), "consumed after revocation"


@pytest.mark.parametrize("directory", ["checkout", "common", "recovery"])
def test_replaced_pending_repository(
    checkout: Path, roster: tuple[Path, Path, dict], directory: str
) -> None:
    """Replace just one directory inode while retaining every child and store."""
    path, other, value = roster
    record(path, value)
    pin = _digest(path)
    folder = {
        "checkout": other,
        "common": other / ".git",
        "recovery": pilot.recovery(other),
    }[directory]
    with coordinate(checkout, lambda: (checkout, pin), _now) as owner:
        moved = folder.rename(folder.with_name(folder.name + ".old"))
        folder.mkdir(mode=0o700)
        for child in tuple(moved.iterdir()):
            child.rename(folder / child.name)
        with pytest.raises(ValueError, match="different pilot inventory"):
            owner.verify_session()


def test_observations_preserve_session_files(
    checkout: Path, roster: tuple[Path, Path, dict]
) -> None:
    """Registry and session reads must not publish or replace durable state."""
    path, other, value = roster
    record(path, value)
    pin = _digest(path)

    def contents() -> dict:
        """Capture the fixture's immediate files, excluding access times.

        Returns
        -------
        dict
            Each name bound to its original object, modification time and bytes.
        """
        entries = {}
        for entry in path.parent.iterdir():
            info = entry.lstat()
            entries[entry.name] = (
                info.st_dev,
                info.st_ino,
                info.st_mtime_ns,
                entry.read_bytes(),
            )
        return entries

    with coordinate(checkout, lambda: (checkout, pin), _now) as owner:
        assert isinstance(owner, _Coordinator), "missing administrative grant"
        original = contents()
        assert owner.marker.name in original, "unpublished session"
        for inspecting in (False, True):
            _, pending = owner.grant.registry()
            assert pilot.recovery(other) in pending, "missing pending checkout"
            assert contents() == original, "registry changed session files"
            owner.verify_session(inspecting=inspecting)
            assert contents() == original, "verification changed session files"
