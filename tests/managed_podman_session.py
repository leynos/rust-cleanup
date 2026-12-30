"""Keep pilot bootstrap authority live only in the provisioning process.

These test-only capabilities assume one trusted administrative inventory and
cooperative launchers. They never reconstruct authority after a cold restart.
"""

import contextlib
import fcntl
import hashlib
import itertools
import os
import typing as typ
from pathlib import Path

import managed_podman_journal as journal
from installed_contract import require
from installed_lane_output import record
from installed_lane_results import small
from installed_wheel import SYSTEM, checked, identity

from rust_cleanup import (
    atime_mounts,
    bounded_reads,
    durability,
    lease_lock,
    mount_probe,
    reclaim,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import datetime as dt

_MAX_CASES = 16

type Clock = cabc.Callable[[], dt.datetime]


def recovery(checkout: Path) -> Path:
    """Find the common sidecar even from a linked worktree.

    Returns
    -------
    Path
        The main checkout's recovery parent. This creates nothing.
    """
    result = checked(
        checkout,
        SYSTEM,
        "/usr/bin/git",
        "rev-parse",
        "--path-format=absolute",
        "--git-common-dir",
    )
    common = Path((result.stdout or "").removesuffix("\n"))
    require(common.is_absolute() and common.name == ".git", "unknown common repository")
    identity(common)
    main = common.parent
    return main.with_name(main.name + ".scratch") / "recovery"


class _Held:
    """Keep the original directory open and refuse substitution or release."""

    def __init__(self, path: Path, stack: contextlib.ExitStack) -> None:
        """Pin a preallocated private directory without creating any ancestor."""
        self.path = path
        self.key = identity(path, private=True)
        self.descriptors = [
            os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        ]
        stack.callback(lease_lock.close_all, self.descriptors)
        self.check()

    def check(self) -> None:
        """Require both the live name and the original open description."""
        require(len(self.descriptors) == 1, "released pilot directory")
        info = os.fstat(self.descriptors[0])
        require(
            self.key == (info.st_dev, info.st_ino) == identity(self.path, private=True),
            "replaced pilot directory",
        )

    def exclude(self) -> None:
        """Serialize competing launchers on the same directory inode."""
        result = lease_lock.flock_descriptor(
            self.descriptors[0], fcntl.LOCK_EX, wait=False
        )
        require(result is reclaim.LeaseStatus.ACQUIRED, "pilot directory busy")
        self.check()


def _prepare(
    folder: _Held, root: _Held, clock: Clock, stack: contextlib.ExitStack
) -> tuple[bytes, int, int]:
    """Synchronize both anchor states on one original writing descriptor.

    Returns
    -------
    tuple
        Expected bytes and live pins after final sync and writer close.
    """
    anchor = folder.path / "anchor"
    first = b"preparing\n"
    final = (
        f"{root.key[0]} {root.key[1]} {hashlib.sha256(first).hexdigest()}\n".encode()
    )
    with anchor.open("xb") as stream:
        stream.write(first)
        stream.flush()
        os.fsync(stream.fileno())
        durability.sync_directory(folder.path)
        entries = bounded_reads.scan_entries(root.path, 2)
        require(
            [entry.name for entry in entries] == ["scratch.toml"],
            "existing pilot history",
        )
        journal._lease(root.path, clock(), recovery=False)
        with (root.path / "scratch.toml").open("rb") as manifest:
            os.fsync(manifest.fileno())
        lock = os.open(
            root.path / "controller.lock",
            os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
        )
        stack.callback(os.close, lock)
        os.fsync(lock)
        for directory in (root.path, *root.path.parents[:3]):
            durability.sync_directory(directory)
        stream.write(final)
        stream.flush()
        os.fsync(stream.fileno())
        # Keep the inode allocated even if the name disappears after close.
        pin = os.open(anchor, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
        stack.callback(os.close, pin)
        require(
            os.path.samestat(os.fstat(pin), os.fstat(stream.fileno())), "new anchor"
        )
    durability.sync_directory(folder.path)
    return first + final, pin, lock


class _Case:
    """Bind journal opening to live bootstrap handles, never just complete bytes."""

    def __init__(
        self, owner: Session, parent: Path, stack: contextlib.ExitStack
    ) -> None:
        """Provision the registered case under the original session exclusion."""
        self.owner = owner
        self.folder = _Held(parent / "podman-pilot-bootstrap", stack)
        self.folder.exclude()
        journal._lease(self.folder.path, owner.clock(), recovery=False)
        self.root = _Held(parent / "podman-pilot-controller", stack)
        self.anchor, self.pin, lock = _prepare(
            self.folder, self.root, owner.clock, stack
        )
        self.lock = journal.Binding(lock, {})
        self.verify_anchor()

    def verify_anchor(self, *, inspecting: bool = False) -> tuple[int, int]:
        """Check all authority names and clocks before opening the journal.

        Returns
        -------
        tuple
            The original journal identity for comparison under exclusion.
        """
        self.owner.verify_session(inspecting=inspecting)
        self.folder.check()
        self.root.check()
        journal._lease(self.folder.path, self.owner.clock(), recovery=inspecting)
        anchor = self.folder.path / "anchor"
        require(
            os.path.samestat(os.fstat(self.pin), journal._regular(anchor)),
            "replaced anchor",
        )
        require(small(anchor, 256) == self.anchor, "different bootstrap anchor")
        return self.root.key

    def pending(self) -> tuple[str, ...]:
        """Inspect existing history without returning journal write authority.

        Returns
        -------
        tuple
            All unconfirmed attempts, even after the admission lease expires.
        """
        self.verify_anchor(inspecting=True)
        with journal.controller(
            self.root.path, self.owner.clock, recovery=True, original=self.lock
        ) as held:
            require(
                held.directory == self.verify_anchor(inspecting=True),
                "different controller root",
            )
            return held.pending()

    @contextlib.contextmanager
    def open(self) -> cabc.Generator[journal._Journal]:
        """Acquire fresh exclusion in a live, already provisioned case.

        Yields
        ------
        journal._Journal
            The original root, with no inherited retirement confirmations.
        """
        self.verify_anchor()
        with journal.controller(
            self.root.path, self.owner.clock, original=self.lock
        ) as held:
            require(held.directory == self.verify_anchor(), "different controller root")
            held.require_capacity(held.pending())
            yield held


class Stores(typ.NamedTuple):
    """Five roots fixed by trusted administration before starting a pilot."""

    graph: Path
    run: Path
    temp: Path
    config: Path
    runtime: Path


def _binding(path: Path, points: frozenset[bytes], *, private: bool) -> list[int]:
    """Check path identity and reject an independently mounted store root.

    Returns
    -------
    list
        The device, inode and mount ID for the inventory receipt.
    """
    key = identity(path, private=private)
    require(
        not mount_probe.has_mount_at_or_below(
            points, os.fsencode(path.resolve(strict=True))
        ),
        "nested store mount",
    )
    flags = os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW
    with contextlib.ExitStack() as stack:
        descriptor = os.open(path, flags)
        stack.callback(os.close, descriptor)
        parent = os.open(path.parent, flags)
        stack.callback(os.close, parent)
        mount = atime_mounts.mount_id(descriptor)
        require(mount == atime_mounts.mount_id(parent), "mounted pilot root")
        info = os.fstat(descriptor)
        require((info.st_dev, info.st_ino) == key, "different pilot root")
    return [*key, mount]


def _require_disjoint(locations: list[Path], bindings: dict[Path, list[int]]) -> None:
    """Reject repeated roots and descendants across all case and default stores."""
    keys = {tuple(value[:2]) for value in bindings.values()}
    require(len(keys) == len(locations), "overlapping store identities")
    for path in locations:
        for parent in path.parents:
            info = parent.stat()
            require(
                (info.st_dev, info.st_ino) not in keys, "overlapping store ancestor"
            )


def inventory(cases: dict[Path, Stores], defaults: Stores) -> dict:
    """Bind the complete case registry and exclude aliases before any dispatch.

    Returns
    -------
    dict
        Closed identities for comparison with the original session receipt.

    Raises
    ------
    ValueError
        If the mount inventory is unavailable or the roots overlap.
    """
    require(0 < len(cases) <= _MAX_CASES, "unknown pilot inventory")
    locations = [*defaults, *itertools.chain.from_iterable(cases.values())]
    points = mount_probe._read_mount_points()
    if points is None:
        message = "unknown store mounts"
        raise ValueError(message)
    bindings = {
        path: _binding(path, points, private=path not in defaults) for path in locations
    }
    _require_disjoint(locations, bindings)
    return {
        "cases": {str(root): list(map(str, paths)) for root, paths in cases.items()},
        "bindings": {str(key): value for key, value in bindings.items()},
        "defaults": list(map(str, defaults)),
    }


class Session:
    """Single-use coordinator, retained even when one operation fails."""

    def __init__(
        self,
        directory: _Held,
        clock: Clock,
        registry: tuple[dict[Path, Stores], Stores],
        *,
        before_use: cabc.Callable[[], object] | None = None,
    ) -> None:
        """Consume the administrative grant before writing a session marker.

        Raises
        ------
        FileExistsError
            If the directory already holds a session marker.
        """
        self.directory = directory
        self.clock = clock
        self.cases, self.defaults = registry
        self.used: set[Path] = set()
        self.active: Path | None = None
        self.marker = directory.path / "session.json"
        directory.exclude()
        journal._lease(directory.path, clock(), recovery=False)
        self.inventory = inventory(*registry)
        if os.path.lexists(self.marker):
            raise FileExistsError(self.marker)
        # A missing marker is ambiguous. Only a trusted provisioner supplies
        # the separate single-use file, and it is consumed before publication.
        initial = directory.path / "first-use"
        journal._regular(initial)
        require(small(initial, 32) == b"initial\n", "unknown first use")
        if before_use is not None:
            before_use()
        initial.unlink()
        durability.sync_directory(directory.path)
        record(
            self.marker,
            {"directory": list(directory.key), "inventory": self.inventory},
            should_sync=True,
        )
        for ancestor in directory.path.parents[:3]:
            durability.sync_directory(ancestor)
        self.verify_session()

    def verify_session(self, *, inspecting: bool = False) -> None:
        """Refuse a released lock, changed marker or expired lease."""
        self.directory.check()
        journal._lease(self.directory.path, self.clock(), recovery=inspecting)
        value, _ = journal._read(self.marker)
        require(
            value
            == {"directory": list(self.directory.key), "inventory": self.inventory},
            "different session",
        )
        require(
            inventory(self.cases, self.defaults) == self.inventory,
            "changed pilot inventory",
        )

    @contextlib.contextmanager
    def provision(self, checkout: Path) -> cabc.Generator[_Case]:
        """Reserve one case before touching its bootstrap files.

        Yields
        ------
        _Case
            A live capability that cannot outlast its original descriptors.
        """
        self.verify_session()
        require(self.active is None, "spent pilot session")
        parent = recovery(checkout)
        self.active = parent
        require(
            parent in self.cases and parent not in self.used, "unregistered pilot case"
        )
        self.used.add(parent)
        with contextlib.ExitStack() as stack:
            yield _Case(self, parent, stack)


@contextlib.contextmanager
def session(
    checkout: Path, clock: Clock, cases: dict[Path, Stores], defaults: Stores
) -> cabc.Generator[Session]:
    """Open an explicitly provisioned coordinator. Missing state is fatal.

    Yields
    ------
    Session
        Admission within this live cooperative orchestration only.
    """
    with contextlib.ExitStack() as stack:
        directory = _Held(recovery(checkout) / "podman-pilot-session", stack)
        yield Session(directory, clock, (cases, defaults))
