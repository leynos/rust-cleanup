"""Bind one live pilot to a separately administered checkout and inventory.

Only private tests supply the authority source. Neither the inventory nor the
session marker is a source of current authorization.
"""

import contextlib
import hashlib
import json
import os
import typing as typ
from pathlib import Path

import managed_podman_journal as journal
import managed_podman_session as pilot
from installed_contract import require
from installed_lane_output import RECEIPT_LIMIT
from installed_wheel import identity

from rust_cleanup import bounded_reads

if typ.TYPE_CHECKING:
    import collections.abc as cabc


type Authority = cabc.Callable[[], tuple[Path, str]]
type Registry = tuple[dict[Path, pilot.Stores], pilot.Stores]


def _paths(values: object) -> tuple[Path, ...]:
    """Reject duplicate and non-canonical names before building any mapping.

    Returns
    -------
    tuple
        Absolute paths, for example the default graph and runtime roots.
    """
    require(isinstance(values, list), "invalid pilot paths")
    paths = []
    for name in typ.cast("list[object]", values):
        require(isinstance(name, str), "invalid pilot path")
        path = Path(typ.cast("str", name))
        require(path.is_absolute() and str(path) == name, "invalid pilot path")
        paths.append(path)
    require(len(set(paths)) == len(paths), "repeated pilot path")
    return tuple(paths)


def _stores(values: object) -> pilot.Stores:
    """Decode one five-root record in the existing inventory order.

    Returns
    -------
    pilot.Stores
        All five roots, including the private runtime directory.
    """
    paths = _paths(values)
    require(len(paths) == len(pilot.Stores._fields), "incomplete stores")
    return pilot.Stores(*paths)


def _repository(root: Path) -> tuple[Path, list[tuple[int, int]]]:
    """Require an ordinary main checkout and its derived sidecar.

    Returns
    -------
    tuple
        Recovery path and identities of checkout, common directory and recovery.
    """
    parent = pilot.recovery(root)
    expected = root.with_name(root.name + ".scratch") / "recovery"
    require(parent == expected, "not the registered main checkout")
    return parent, [identity(root), identity(root / ".git"), identity(parent)]


class _Inventory:
    """Retain one original file and the independent current authority source."""

    def __init__(self, folder: pilot._Held, fd: int, current: Authority) -> None:
        """Pin a single generation to this coordinator process."""
        self.folder = folder
        self.fd = fd
        self.current = current
        self.owner = os.getpid()
        self.pin = current()

    def observe(self) -> bytes:
        """Read the original file under admission and check its live name.

        Returns
        -------
        bytes
            Exact bounded bytes matching the current independent pin.
        """
        require(self.owner == os.getpid(), "different pilot process")
        self.folder.check()
        os.lseek(self.fd, 0, os.SEEK_SET)
        data = bounded_reads._read_at_most(self.fd, RECEIPT_LIMIT + 1)
        path = self.folder.path / "inventory.json"
        require(
            os.path.samestat(os.fstat(self.fd), journal._regular(path)),
            "replaced inventory",
        )
        require(len(data) <= RECEIPT_LIMIT, "oversized inventory")
        require(
            self.current() == self.pin
            and hashlib.sha256(data).hexdigest() == self.pin[1],
            "stale inventory",
        )
        return data

    def registry(self) -> tuple[Registry, set[Path]]:
        """Recompute canonical membership and every binding from live roots.

        Returns
        -------
        tuple
            Current registry and unavailable recovery roots retained for overlap.
        """
        data = self.observe()
        raw = json.loads(data)
        require(isinstance(raw, dict), "unknown inventory record")
        roots = _paths(raw.get("checkouts"))
        require(0 < len(roots) <= pilot._MAX_CASES, "unknown pilot population")
        pending = _paths(raw.get("pending"))
        require(set(pending) <= set(roots), "unknown pending case")
        mapping = {root: _repository(root) for root in roots}
        require(
            self.pin[0] in mapping
            and mapping[self.pin[0]][0] == self.folder.path.parent,
            "different coordinator",
        )
        inventory = raw.get("inventory")
        require(
            isinstance(inventory, dict) and isinstance(inventory.get("cases"), dict),
            "missing inventory cases",
        )
        cases = {
            parent: _stores(inventory["cases"].get(str(parent)))
            for parent, _ in mapping.values()
        }
        require(len(cases) == len(roots), "shared recovery directory")
        defaults = _stores(inventory.get("defaults"))
        expected = {
            "coordinator": str(self.pin[0]),
            "session": self.folder.key,
            "checkouts": list(map(str, roots)),
            "bindings": [keys for _, keys in mapping.values()],
            "pending": list(map(str, pending)),
            "inventory": pilot.inventory(cases, defaults),
        }
        canonical = (json.dumps(expected, indent=2, sort_keys=True) + "\n").encode()
        require(data == canonical == self.observe(), "different pilot inventory")
        return (cases, defaults), {mapping[root][0] for root in pending}


class _Coordinator(pilot.Session):
    """Recheck the original grant on all existing journal admission paths."""

    def __init__(self, grant: _Inventory, clock: pilot.Clock) -> None:
        """Exclude pending roots before returning any case capability."""
        self.grant = grant
        registry, pending = grant.registry()
        super().__init__(grant.folder, clock, registry, before_use=grant.registry)
        self.used.update(pending)

    def verify_session(self, *, inspecting: bool = False) -> None:
        """Check current administrative facts even during pending inspection."""
        super().verify_session(inspecting=inspecting)
        self.grant.registry()


@contextlib.contextmanager
def coordinate(
    checkout: Path, current: Authority, clock: pilot.Clock
) -> cabc.Generator[pilot.Session]:
    """Admit only the current administrative main checkout under exclusion.

    Yields
    ------
    pilot.Session
        One live session. For example, a linked worktree cannot issue another.
    """
    require(checkout == current()[0], "wrong coordinator")
    with contextlib.ExitStack() as stack:
        folder = pilot._Held(pilot.recovery(checkout) / "podman-pilot-session", stack)
        folder.exclude()
        path = folder.path / "inventory.json"
        journal._regular(path)
        fd = bounded_reads.open_read(path, bounded_reads.unheeded)
        stack.callback(os.close, fd)
        grant = _Inventory(folder, fd, current)
        require(checkout == grant.pin[0], "changed coordinator")
        yield _Coordinator(grant, clock)
