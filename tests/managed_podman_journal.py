"""Keep pending pilot creation durable across controller death.

This test-only journal reuses the existing lock, bounded reader and exclusive
receipt writer. It never executes an engine or infers retirement from absence
of a controller, a cidfile or a name. Unknown state blocks another attempt.
"""

import contextlib
import datetime as dt
import fcntl
import hashlib
import itertools
import json
import os
import re
import stat
import tomllib
import typing as typ

import managed_podman_contract as contract
from installed_contract import require
from installed_lane_output import RECEIPT_LIMIT, record
from installed_lane_results import small
from installed_wheel import identity

from rust_cleanup import bounded_reads, durability, lease_lock
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

_ATTEMPTS = 64
_RETIREMENTS = ("retired.json", *(f"retired-{index}.json" for index in range(1, 8)))
_FILES = frozenset({"intent.json", "created.json", "container.id", *_RETIREMENTS})


class Binding(typ.NamedTuple):
    """Keep a live case's history across openings without carrying authority."""

    descriptor: int
    expected: dict[str, set[str]]


def _regular(path: Path) -> os.stat_result:
    """Read metadata for owned, unredirected evidence before reading or locking.

    Returns
    -------
    os.stat_result
        For example, the inode binds a held lock to its current live name.
    """
    info = path.lstat()
    require(
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.geteuid()
        and info.st_nlink == 1
        and not stat.S_IMODE(info.st_mode) & 0o022,
        "unsafe pilot journal file",
    )
    return info


def _read(path: Path) -> tuple[dict, str]:
    """Read a bounded closed JSON record and bind its exact serialized bytes.

    Returns
    -------
    tuple
        For example, replacing an intent changes the creation-record binding.
    """
    _regular(path)
    data = small(path, RECEIPT_LIMIT)
    value = json.loads(data)
    require(isinstance(value, dict), "unknown pilot journal record")
    return value, hashlib.sha256(data).hexdigest()


class _Journal:
    """Own bounded records only while the controller's real lock is held."""

    def __init__(
        self,
        root: Path,
        descriptors: list[int],
        clock: cabc.Callable[[], dt.datetime],
        *,
        recovery: bool,
    ) -> None:
        """Retain the original private task directory; no engine work starts."""
        self.root = root
        self.directory = identity(root, private=True)
        self.descriptors = descriptors
        self.is_recovery = recovery
        self.clock = clock
        self.confirmed: set[str] = set()
        self.expected: dict[str, set[str]] = {}

    def _require_held(self) -> None:
        """Refuse released references and substituted task directories."""
        require(self.descriptors, "pilot controller released")
        held = os.fstat(self.descriptors[0])
        named = _regular(self.root / "controller.lock")
        require(
            (held.st_dev, held.st_ino) == (named.st_dev, named.st_ino),
            "different pilot controller lock identity",
        )
        require(
            identity(self.root, private=True) == self.directory,
            "different pilot journal directory",
        )

    def pending(self) -> tuple[str, ...]:
        """Inventory a bounded attempt set; malformed history never means free.

        Returns
        -------
        tuple
            Unresolved attempt tokens, including creation with an unknown ID.
        """
        self._require_held()
        with os.scandir(self.root) as entries:
            names = [entry.name for entry in itertools.islice(entries, _ATTEMPTS + 3)]
        require(len(names) <= _ATTEMPTS + 2, "pilot journal inventory overflow")
        require(self.confirmed.issubset(names), "missing confirmed attempt")
        require(self.expected.keys() <= set(names), "missing historical attempt")
        pending = []
        for name in sorted(set(names) - {"scratch.toml", "controller.lock"}):
            require(re.fullmatch(r"[0-9a-f]{32}", name), "unknown pilot journal entry")
            directory = self.root / name
            _value, digest = self._read_intent(name)
            if os.path.lexists(directory / "created.json"):
                original, _ = _read(directory / "created.json")
                contract.created(original, name, digest)
                self._retirements(directory, original)
            else:
                require(
                    name not in self.confirmed
                    and not any(
                        os.path.lexists(directory / item) for item in _RETIREMENTS
                    ),
                    "retirement without creation",
                )
            if name not in self.confirmed:
                pending.append(name)
        return tuple(pending)

    def _read_intent(self, attempt: str) -> tuple[dict, str]:
        """Read fresh bounded intent after checking the original task and name.

        Returns
        -------
        tuple
            Valid intent and its exact serialized digest, with no cached grant.
        """
        self._require_held()
        require(re.fullmatch(r"[0-9a-f]{32}", attempt), "unknown pilot attempt")
        directory = self.root / attempt
        identity(directory, private=True)
        entries = bounded_reads.scan_entries(directory, len(_FILES) + 1)
        names = {entry.name for entry in entries}
        require(names <= _FILES, "unknown pilot attempt entry")
        expected = self.expected.setdefault(attempt, set())
        require(expected <= names, "missing historical record")
        expected.update(names)
        value, digest = _read(directory / "intent.json")
        contract.intent(value)
        require(value["attempt"] == attempt, "different pilot attempt identity")
        return value, digest

    def _write(self, directory: Path, name: str, value: dict) -> None:
        """Sync the original writing descriptor; preserve any failed record."""
        self._require_held()
        identity(directory, private=True)
        # A failed sync cannot prove that this generation was never used.
        self.expected.setdefault(directory.name, set()).add(name)
        record(directory / name, value, should_sync=True)

    def _retirements(self, directory: Path, original: dict) -> None:
        """Validate bounded historical records without restoring authority."""
        self._require_held()
        for name in _RETIREMENTS:
            if os.path.lexists(directory / name):
                retired, _ = _read(directory / name)
                contract.retirement(retired, original)

    def require_capacity(self, attempts: cabc.Iterable[str]) -> None:
        """Reserve no credit across calls. Recheck every historical attempt."""
        self._require_held()
        for attempt in attempts:
            directory = self.root / attempt
            require(
                any(
                    key not in self.expected[attempt]
                    and not os.path.lexists(directory / key)
                    for key in _RETIREMENTS
                ),
                "pilot history exhausted: retirement generations exhausted",
            )

    def begin(self, value: dict) -> str:
        """Publish durable intent before an operation can create an object.

        Returns
        -------
        str
            The original token. A prior unresolved attempt always refuses.
        """
        self._require_held()
        require(not self.pending(), "unresolved pilot creation")
        require(not self.is_recovery, "pilot recovery cannot admit work")
        self.require_capacity(self.confirmed)
        _lease(self.root, self.clock(), recovery=False)
        # Leave no new intent beyond the bounded history a restart can inspect.
        with os.scandir(self.root) as entries:
            count = sum(1 for _ in itertools.islice(entries, _ATTEMPTS + 3))
        require(count < _ATTEMPTS + 2, "pilot journal capacity reached")
        contract.intent(value)
        directory = self.root / value["attempt"]
        directory.mkdir(mode=0o700)
        self._write(directory, "intent.json", value)
        durability.sync_directory(self.root)
        return value["attempt"]

    def created(self, attempt: str, object_id: str) -> None:
        """Bind the returned full ID; this alone never retires the attempt."""
        _value, digest = self._read_intent(attempt)
        created = {"attempt": attempt, "id": object_id, "intent": digest}
        contract.created(created, attempt, digest)
        self._write(self.root / attempt, "created.json", created)

    def retired(
        self, attempt: str, object_id: str, *, absent: bool, quiescent: bool
    ) -> None:
        """Confirm fresh matched observations only after a new durable generation.

        For example, reopening never trusts a prior confirmation. The caller
        must freshly establish creator quiescence and original-object absence.
        """
        self.confirmed.discard(attempt)
        # Validate siblings too. Pending attempts can be confirmed in any order.
        self.pending()
        _value, digest = self._read_intent(attempt)
        directory = self.root / attempt
        original, _ = _read(directory / "created.json")
        contract.created(original, attempt, digest)
        contract.object_id(object_id, original["id"])
        self._retirements(directory, original)
        retired = original | {"absent": absent, "quiescent": quiescent}
        contract.retirement(retired, original)
        available = [
            name
            for name in _RETIREMENTS
            if name not in self.expected[attempt]
            and not os.path.lexists(directory / name)
        ]
        require(available, "pilot retirement generations exhausted")
        self._write(directory, available[0], retired)
        self.confirmed.add(attempt)


def _lease(root: Path, now: dt.datetime, *, recovery: bool) -> None:
    """Read lease facts; expiry blocks admission rather than owned recovery.

    For example, a private expired task may still record verified retirement.
    """
    _regular(root / "scratch.toml")
    manifest = tomllib.loads(small(root / "scratch.toml", 16384).decode("utf-8"))
    expires = dt.datetime.fromisoformat(manifest["expires_at"])
    require(
        type(manifest["schema_version"]) is int
        and manifest["schema_version"] == 1
        and manifest["retention"] == "recovery",
        "unknown pilot journal lease",
    )
    require(
        expires.tzinfo is not None and now.tzinfo is not None,
        "unknown pilot journal clock",
    )
    require(
        recovery or expires - now >= dt.timedelta(minutes=30),
        "expired pilot journal lease",
    )


@contextlib.contextmanager
def controller(
    root: Path,
    clock: cabc.Callable[[], dt.datetime],
    *,
    recovery: bool = False,
    original: Binding | None = None,
) -> cabc.Generator[_Journal]:
    """Acquire real exclusion and refuse expired or unresolved admission.

    Yields
    ------
    _Journal
        Recovery can inspect pending state; it cannot begin another attempt.
    """
    require(
        root.name == "podman-pilot-controller"
        and root.parent.name == "recovery"
        and root.parent.parent.name.endswith(".scratch"),
        "wrong pilot journal root",
    )
    identity(root, private=True)
    _lease(root, clock(), recovery=recovery)
    lock = root / "controller.lock"
    if os.path.lexists(lock):
        _regular(lock)
    descriptors = [
        os.open(
            lock,
            (
                os.O_RDONLY
                if recovery or original is not None
                else os.O_CREAT | os.O_RDWR
            )
            | os.O_NOFOLLOW
            | os.O_CLOEXEC
            | os.O_NONBLOCK,
            0o600,
        )
    ]
    try:
        acquired = lease_lock.flock_descriptor(
            descriptors[0], fcntl.LOCK_EX, wait=False
        )
        require(
            acquired is LeaseStatus.ACQUIRED, "pilot controller busy or unavailable"
        )
        if original is not None:
            require(
                os.path.samestat(
                    os.fstat(original.descriptor), os.fstat(descriptors[0])
                ),
                "different original controller lock",
            )
        owned = _Journal(root, descriptors, clock, recovery=recovery)
        if original is not None:
            owned.expected = original.expected
        owned.pending()
        yield owned
    finally:
        # The shared primitive closes and clears together, including descriptor zero.
        lease_lock.close_all(descriptors)
