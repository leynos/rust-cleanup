"""The real planner and reclaimer over adapters held in memory.

The pressure and ordering properties run the production decision and deletion
passes hundreds of times, so every port that would touch a filesystem answers
from memory here. Each double reports the unremarkable answer: no build, no
lock, a free lease, an unchanged path inside its scan root and nothing
mounted. A property therefore varies usage, activity and configuration only.
Deletions are recorded by ``deletion_support.RecordingDeleter``.
"""

import dataclasses
import typing as typ
from pathlib import Path

from conftest import InactiveBuilds
from lease_support import granted_leases
from proc_support import UnheldLocks

from rust_cleanup.activity import inventory_getter
from rust_cleanup.observability import EventEmitter
from rust_cleanup.planning import Planner
from rust_cleanup.pressure import FilesystemIdentity
from rust_cleanup.reclaim import FileIdentity, ScopeStatus, TargetCandidate
from rust_cleanup.reclamation import Reclaimer
from rust_cleanup.state import StateStore
from rust_cleanup.timing import DEFAULT_MONOTONIC

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from deletion_support import RecordingDeleter

    from rust_cleanup.config import CleanupConfig

NOW = 1_000_000.0
FILESYSTEM = FilesystemIdentity(Path("/memory"), 1)
_DIRECTORY = FileIdentity(1, 1)


def _in_scope(
    path: Path,
    roots: cabc.Sequence[Path],
) -> ScopeStatus:
    """Report every candidate as still the planned directory inside its root.

    Returns
    -------
    ScopeStatus
        Always ``IN_SCOPE``.
    """
    return ScopeStatus.IN_SCOPE


def candidate(name: str, activity: float | None) -> TargetCandidate:
    """Describe one target on the in-memory filesystem.

    Returns
    -------
    TargetCandidate
        The target ``<name>/target`` with the given newest activity.
    """
    return TargetCandidate(
        FILESYSTEM.mount_point / name / "target", FILESYSTEM, activity, _DIRECTORY
    )


@dataclasses.dataclass(frozen=True, slots=True)
class MemorySweep:
    """What one in-memory sweep reads and writes.

    Attributes
    ----------
    config : CleanupConfig
        Retention policies for the sweep.
    store : StateStore
        Saved modes; never loaded from or written to disk.
    usage_getter : collections.abc.Callable[[pathlib.Path], float]
        Scripted used-capacity readings.
    """

    config: CleanupConfig
    store: StateStore
    usage_getter: cabc.Callable[[Path], float]

    def planner(self) -> Planner:
        """Build the production planner over these ports.

        Returns
        -------
        Planner
            A planner whose candidates carry their own activity.
        """
        return Planner(
            config=self.config,
            store=self.store,
            usage_getter=self.usage_getter,
            inventory_getter=inventory_getter(lambda _path: None),
            detector=InactiveBuilds(),
            lock_probe=UnheldLocks(),
            lease_probe=granted_leases(),
            now=NOW,
            warn=lambda _message: None,
        )

    def reclaimer(
        self, candidates: cabc.Sequence[TargetCandidate], deleter: RecordingDeleter
    ) -> Reclaimer:
        """Build the production reclaimer over these ports.

        Parameters
        ----------
        candidates : collections.abc.Sequence[TargetCandidate]
            Targets whose unchanged activity the reclaimer reads back.
        deleter : RecordingDeleter
            Records what the reclaimer deletes.

        Returns
        -------
        Reclaimer
            A reclaimer that finds nothing changed since planning.
        """
        activity = {item.path: item.last_activity for item in candidates}
        return Reclaimer(
            dry_run=False,
            store=self.store,
            usage_getter=self.usage_getter,
            activity_getter=activity.__getitem__,
            delete_directory=deleter,
            detector_factory=InactiveBuilds,
            lock_probe=UnheldLocks(),
            lease_guard=granted_leases(),
            path_identity=lambda _path: _DIRECTORY,
            roots=(FILESYSTEM.mount_point,),
            evidence=lambda _path: None,
            scope_resolver=_in_scope,
            events=EventEmitter(),
            correlation="property",
            monotonic=DEFAULT_MONOTONIC,
            warn=lambda _message: None,
            mount_check=lambda _path: None,
        )


def memory_store() -> StateStore:
    """Return a state store that is only ever used in memory.

    Returns
    -------
    StateStore
        An empty store; nothing calls ``load`` or ``save`` on it.
    """
    return StateStore(Path("/nonexistent/state.json"))
