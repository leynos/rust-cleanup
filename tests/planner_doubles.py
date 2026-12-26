"""The real planner and reclaimer over adapters held in memory.

The pressure and ordering properties run the production decision and deletion
passes hundreds of times, so every port that would touch a filesystem answers
from memory here. Each double reports the unremarkable answer: no build, no
lock, a free lease, an unchanged path inside its scan root and nothing
mounted. A property therefore varies usage, activity and configuration only.
Deletions are recorded by ``deletion_support.RecordingDeleter``, and a
generated history replaces the answers through :class:`Host`.
"""

import dataclasses
import typing as typ
from pathlib import Path

from conftest import InactiveBuilds
from lease_support import granted_leases
from proc_support import UnheldLocks

from rust_cleanup import reclaim
from rust_cleanup.activity import inventory_getter
from rust_cleanup.observability import EventEmitter
from rust_cleanup.planning import Planner
from rust_cleanup.pressure import FilesystemIdentity
from rust_cleanup.reclamation import Reclaimer
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.cargo_locks import LockProbe
    from rust_cleanup.config import CleanupConfig
    from rust_cleanup.filesystem import DirectoryDeleter

NOW = 1_000_000.0
FILESYSTEM = FilesystemIdentity(Path("/memory"), 1)
_DIRECTORY = reclaim.FileIdentity(1, 1)


def _in_scope(
    path: Path,
    roots: cabc.Sequence[Path],
) -> reclaim.ScopeStatus:
    """Report every candidate as still the planned directory inside its root.

    Returns
    -------
    reclaim.ScopeStatus
        Always ``IN_SCOPE``.
    """
    return reclaim.ScopeStatus.IN_SCOPE


def candidate(name: str, activity: float | None) -> reclaim.TargetCandidate:
    """Describe one target on the in-memory filesystem.

    Returns
    -------
    reclaim.TargetCandidate
        The target ``<name>/target`` with the given newest activity.
    """
    return reclaim.TargetCandidate(
        FILESYSTEM.mount_point / name / "target", FILESYSTEM, activity, _DIRECTORY
    )


def _same_directory(_path: Path) -> reclaim.FileIdentity:
    """Report every candidate as the directory that was planned.

    Returns
    -------
    reclaim.FileIdentity
        The identity every candidate here carries.
    """
    return _DIRECTORY


def _stopped_clock() -> float:
    """Read a monotonic clock that is held in memory.

    Returns
    -------
    float
        Always the same instant, so every span lasts no time.
    """
    return 0.0


def _nothing_found(_path: Path) -> None:
    """Report no lost evidence, no mount and no activity of the port's own."""


@dataclasses.dataclass(frozen=True, slots=True)
class Host:
    """The answers of every port a sweep asks about the machine.

    The defaults are the unremarkable ones. A generated history replaces them
    with ports that read its own facts.

    Attributes
    ----------
    detector : ActiveBuildDetector
        Answers both the planner and each pre-deletion inspection.
    lock_probe : LockProbe
        Reports held Cargo locks.
    leases : LeaseGuard
        Inspects and takes managed leases.
    activity_getter : ActivityGetter | None
        Re-reads activity; ``None`` answers with each candidate's snapshot.
    path_identity : FileIdentityGetter
        Re-reads a candidate's device and inode.
    evidence : EvidenceChecker
        Reapplies discovery's acceptance rule.
    scope_resolver : ScopeResolver
        Classifies a candidate against the roots.
    mount_check : MountCheck
        Reports a mount that keeps a candidate.
    roots : tuple[pathlib.Path, ...]
        Effective scan roots.
    dry_run : bool
        Whether the reclaimer only records its plan.
    now : float
        Wall-clock time the sweep started.
    """

    detector: reclaim.ActiveBuildDetector = dataclasses.field(
        default_factory=InactiveBuilds
    )
    lock_probe: LockProbe = dataclasses.field(default_factory=UnheldLocks)
    leases: reclaim.LeaseGuard = dataclasses.field(default_factory=granted_leases)
    activity_getter: reclaim.ActivityGetter | None = None
    path_identity: reclaim.FileIdentityGetter = _same_directory
    evidence: reclaim.EvidenceChecker = _nothing_found
    scope_resolver: reclaim.ScopeResolver = _in_scope
    mount_check: reclaim.MountCheck = _nothing_found
    roots: tuple[Path, ...] = (FILESYSTEM.mount_point,)
    dry_run: bool = False
    now: float = NOW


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
    host : Host
        Every other port answer.
    """

    config: CleanupConfig
    store: StateStore
    usage_getter: cabc.Callable[[Path], float]
    host: Host = dataclasses.field(default_factory=Host)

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
            inventory_getter=inventory_getter(
                self.host.activity_getter or _nothing_found
            ),
            detector=self.host.detector,
            lock_probe=self.host.lock_probe,
            lease_probe=self.host.leases,
            now=self.host.now,
            warn=lambda _message: None,
        )

    def reclaimer(
        self,
        candidates: cabc.Sequence[reclaim.TargetCandidate],
        deleter: DirectoryDeleter,
    ) -> Reclaimer:
        """Build the production reclaimer over these ports.

        Parameters
        ----------
        candidates : collections.abc.Sequence[reclaim.TargetCandidate]
            Targets whose unchanged activity the reclaimer reads back.
        deleter : DirectoryDeleter
            Removes, or records, what the reclaimer deletes.

        Returns
        -------
        Reclaimer
            A reclaimer that finds nothing changed since planning.
        """
        activity = {item.path: item.last_activity for item in candidates}
        host = self.host
        return Reclaimer(
            dry_run=host.dry_run,
            store=self.store,
            usage_getter=self.usage_getter,
            activity_getter=host.activity_getter or activity.__getitem__,
            delete_directory=deleter,
            detector_factory=lambda: host.detector,
            lock_probe=host.lock_probe,
            lease_guard=host.leases,
            path_identity=host.path_identity,
            roots=host.roots,
            evidence=host.evidence,
            scope_resolver=host.scope_resolver,
            events=EventEmitter(),
            correlation="property",
            monotonic=_stopped_clock,
            warn=lambda _message: None,
            mount_check=host.mount_check,
        )


def memory_store() -> StateStore:
    """Return a state store that is only ever used in memory.

    Returns
    -------
    StateStore
        An empty store; nothing calls ``load`` or ``save`` on it.
    """
    return StateStore(Path("/nonexistent/state.json"))
