"""Observable records for one pressure-aware cleanup sweep.

The sweep engine describes what it observed with these bounded value types, and
:mod:`rust_cleanup.plans` builds the plan that carries a record from planning
into reclamation. Keeping the two apart lets the planner build a plan, the
reclaimer execute it, and the command line inspect the record without any of
them importing the module that sequences a sweep.

Presentation stays out of this layer: the sweep returns the protected targets,
planned deletions, and deletion failures it observed, the command line renders
them, and :func:`~rust_cleanup.observability.emit_diagnostics` renders the
per-filesystem record. Usage is read through :mod:`rust_cleanup.usage`, which
reports an unmeasurable filesystem through the warning sink its caller
supplied, so nothing here writes a log record of its own. Every annotation that
names a port is resolved statically, so this module imports no infrastructure
at run time.
"""

import collections
import collections.abc as cabc
import dataclasses
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.artefact_preview import ArtefactPreview
    from rust_cleanup.artefact_reporting import ArtefactReport
    from rust_cleanup.discovery import Omission
    from rust_cleanup.pressure import FilesystemIdentity, Mode
    from rust_cleanup.reclaim import TargetCandidate


@dataclasses.dataclass(frozen=True, slots=True)
class DeletionFailure:
    """One candidate that could not be deleted, with its bounded reason.

    Attributes
    ----------
    path : pathlib.Path
        Target directory that could not be removed.
    message : str
        The :class:`~rust_cleanup.errors.CleanupError` text describing why.
    """

    path: Path
    message: str


@dataclasses.dataclass(frozen=True, slots=True)
class ProtectedTarget:
    """One preserved candidate and the fixed reason it was kept.

    Attributes
    ----------
    path : pathlib.Path
        Candidate directory that was preserved.
    reason : str
        One of ``active-build``, ``cargo-lock``, ``unknown-activity``,
        ``revalidation-changed``, ``recent-activity``, ``evidence-lost``,
        ``usage-unavailable``, ``lease-held``, ``lease-custody-pending``,
        ``lease-unknown``,
        ``path-replaced``, ``mount-point``, or ``mount-unknown``.
    """

    path: Path
    reason: str


@dataclasses.dataclass(frozen=True, slots=True)
class UnprocessedTarget:
    """One planned candidate left in place when the deletion pass stopped.

    Attributes
    ----------
    path : pathlib.Path
        Candidate that was never offered to the deletion checks.
    decision : str
        Fixed reason token recording why the pass stopped: the recovery
        watermark was reached, or usage could no longer be measured.
    """

    path: Path
    decision: str


@dataclasses.dataclass(slots=True)
class FilesystemDiagnostics:
    """Observable outcome of processing candidates on one filesystem.

    The counter fields stay the aggregate view; the record fields preserve
    enough per-target detail for the command line to render what happened
    without the sweep printing anything itself.

    Attributes
    ----------
    identity : FilesystemIdentity
        Mounted filesystem this record describes.
    usage_before : float
        Used-capacity percentage before reclamation, or zero when unmeasurable.
    usage_after : float
        Used-capacity percentage after the most recent successful deletion.
    previous_mode : Mode | None
        Persisted mode at sweep start, or ``None`` when none was stored.
    selected_mode : Mode
        Retention mode chosen for this sweep.
    cutoff_seconds : int
        Inactivity cutoff in seconds for the selected mode.
    scanned : int
        Number of candidate directories discovered on the filesystem.
    protected : int
        Number of candidates preserved rather than deleted.
    eligible : int
        Number of stale, unprotected candidates planned for deletion.
    deleted : int
        Number of candidates deleted, or planned in a dry run.
    failed : int
        Number of deletions that failed with a CleanupError.
    exit_reached : bool
        Whether reclamation met the recovery watermark, resolving pressure.
    recovery_unavailable : bool
        Whether recovery could not be measured at all, so ``exit_reached``
        carries no observed meaning.
    unknown_activity : int
        Preserved candidates whose activity could not be established.
    uncertain_inspections : int
        Pre-deletion build inspections that could not rule a build out. Their
        candidates are preserved under the ``active-build`` reason.
    protected_targets : list[pathlib.Path]
        Paths of every preserved candidate, in preservation order.
    planned_deletions : list[pathlib.Path]
        Candidate paths a dry run would have deleted.
    deleted_paths : list[pathlib.Path]
        Candidate paths this run actually deleted, in deletion order.
    deletion_failures : list[DeletionFailure]
        Deletion failures with their bounded reasons.
    unprocessed : list[UnprocessedTarget]
        Planned candidates the deletion pass never attempted because it
        reached the recovery watermark or lost its usage reading.
    protection_reasons : collections.Counter[str]
        How many candidates were preserved for each fixed reason token.
    protected_details : list[ProtectedTarget]
        Every preserved candidate with the reason it was kept.
    """

    identity: FilesystemIdentity
    usage_before: float
    usage_after: float
    previous_mode: Mode | None
    selected_mode: Mode
    cutoff_seconds: int
    scanned: int
    protected: int = 0
    eligible: int = 0
    deleted: int = 0
    failed: int = 0
    exit_reached: bool = True
    recovery_unavailable: bool = False
    unknown_activity: int = 0
    uncertain_inspections: int = 0
    protected_targets: list[Path] = dataclasses.field(default_factory=list)
    planned_deletions: list[Path] = dataclasses.field(default_factory=list)
    deleted_paths: list[Path] = dataclasses.field(default_factory=list)
    deletion_failures: list[DeletionFailure] = dataclasses.field(default_factory=list)
    unprocessed: list[UnprocessedTarget] = dataclasses.field(default_factory=list)
    protection_reasons: collections.Counter[str] = dataclasses.field(
        default_factory=collections.Counter
    )
    protected_details: list[ProtectedTarget] = dataclasses.field(default_factory=list)


@dataclasses.dataclass(frozen=True, slots=True)
class LeftoverReport:
    """Holding directories a sweep finished, apart from its own removals.

    Attributes
    ----------
    removed : tuple[pathlib.Path, ...]
        Directories deleted, or that a dry run would delete.
    failures : tuple[DeletionFailure, ...]
        Directories that could not be deleted.
    targets : tuple[pathlib.Path, ...]
        Target directories removed with their last holding directory.
    """

    removed: tuple[Path, ...] = ()
    failures: tuple[DeletionFailure, ...] = ()
    targets: tuple[Path, ...] = ()


@dataclasses.dataclass(frozen=True, slots=True)
class CleanupOutcome:
    """Aggregate result returned by one complete cleanup sweep.

    Attributes
    ----------
    scanned : int
        Number of target directories discovered below the root.
    deleted : int
        Number of targets deleted, or planned in a dry run.
    unresolved_pressure : bool
        Whether pressure was left unresolved, including a failed scan.
    filesystems : tuple[FilesystemDiagnostics, ...]
        One record per processed filesystem, in deterministic order.
    discovery_failed : bool
        Whether an incomplete directory scan ended the sweep before it acted.
    roots : tuple[pathlib.Path, ...]
        Effective scan roots selected for this sweep.
    scanned_roots : int
        Completed root walks, excluding holding directories left unentered.
    failed_roots : int
        How many root walks had at least one failed inspection.
    leftovers : LeftoverReport
        What became of the holding directories of stopped removals.
    artefact_report : ArtefactReport | None
        Group and member totals for a completed selection, if enabled.
    group_records : tuple[GroupDisposition, ...]
        Terminal group outcomes for an explicitly enabled run.
    artefacts : ArtefactPreview | None
        What a dry run would plan for old artefact groups, or ``None``.
    omitted : int
        Candidates discovery declined, with reasons in ``omissions``.
    omissions : tuple[Omission, ...]
        Each declined candidate and its fixed reason token.
    """

    scanned: int
    deleted: int
    unresolved_pressure: bool
    filesystems: tuple[FilesystemDiagnostics, ...]
    discovery_failed: bool = False
    roots: tuple[Path, ...] = ()
    omissions: tuple[Omission, ...] = ()
    leftovers: LeftoverReport = dataclasses.field(default_factory=LeftoverReport)
    artefacts: ArtefactPreview | None = None
    group_records: tuple[GroupDisposition, ...] = ()
    artefact_report: ArtefactReport | None = dataclasses.field(
        default=None, kw_only=True
    )

    failed_roots: int = 0
    scanned_roots: int = 0

    @property
    def omitted(self) -> int:
        """How many candidates discovery declined to offer for deletion."""
        return len(self.omissions)

    @property
    def protection_reasons(self) -> collections.Counter[str]:
        """How many candidates were preserved for each fixed reason token."""
        total: collections.Counter[str] = collections.Counter()
        for filesystem in self.filesystems:
            total.update(filesystem.protection_reasons)
        return total

    def __iter__(self) -> cabc.Iterator[int]:
        """Provide compatibility with historical ``scanned, deleted`` unpacking.

        Yields
        ------
        int
            The scanned count followed by the deleted count.
        """
        yield self.scanned
        yield self.deleted

    @property
    def protected_targets(self) -> tuple[Path, ...]:
        """Every preserved target across all filesystems, in order."""
        return tuple(
            path
            for filesystem in self.filesystems
            for path in filesystem.protected_targets
        )

    @property
    def planned_deletions(self) -> tuple[Path, ...]:
        """Every dry-run planned deletion across all filesystems."""
        return tuple(
            path
            for filesystem in self.filesystems
            for path in filesystem.planned_deletions
        )

    @property
    def deletion_failures(self) -> tuple[DeletionFailure, ...]:
        """Every failed deletion across all filesystems, in order."""
        return tuple(
            failure
            for filesystem in self.filesystems
            for failure in filesystem.deletion_failures
        )


# Fixed reasons a candidate is preserved. Protection is the safety-critical
# path, so the reasons stay a closed vocabulary that can be counted and logged
# without ever carrying a path.
PROTECT_ACTIVE_BUILD = "active-build"
PROTECT_CARGO_LOCK = "cargo-lock"
PROTECT_UNKNOWN_ACTIVITY = "unknown-activity"
PROTECT_REVALIDATION_CHANGED = "revalidation-changed"
PROTECT_RECENT = "recent-activity"
PROTECT_EVIDENCE_LOST = "evidence-lost"
PROTECT_USAGE_UNAVAILABLE = "usage-unavailable"
PROTECT_LEASE_HELD = "lease-held"
PROTECT_LEASE_CUSTODY_PENDING = "lease-custody-pending"
PROTECT_LEASE_UNKNOWN = "lease-unknown"
PROTECT_PATH_REPLACED = "path-replaced"
PROTECT_MOUNT_POINT = "mount-point"
PROTECT_MOUNT_UNKNOWN = "mount-unknown"
PROTECT_PATH_UNIDENTIFIED = "path-unidentified"

# Decisions a cleanup pass can produce. They live beside the protection reasons
# so domain modules name their own outcomes without importing the receipt
# adapter; receipts.py re-exports them for its writer and its callers.
DECISION_DELETED = "deleted"
DECISION_WOULD_DELETE = "would-delete"
DECISION_DELETION_FAILED = "deletion-failed"
DECISION_LEFTOVER_DELETED = "leftover-deleted"
DECISION_LEFTOVER_WOULD_DELETE = "leftover-would-delete"
DECISION_LEFTOVER_FAILED = "leftover-deletion-failed"
REMOVAL_DECISIONS = frozenset({
    DECISION_LEFTOVER_DELETED,
    DECISION_LEFTOVER_WOULD_DELETE,
    DECISION_LEFTOVER_FAILED,
})
DECISION_TARGET_UNRESOLVED = "target-unresolved"
DECISION_RECOVERY_WATERMARK = "recovery-watermark"


def record_protected(
    diagnostics: FilesystemDiagnostics,
    candidate: TargetCandidate,
    reason: str = PROTECT_UNKNOWN_ACTIVITY,
) -> None:
    """Record one preserved target with the reason it was kept.

    A candidate whose activity could not be established, either in the
    discovery snapshot or in the immediate revalidation, is counted twice: once
    among the preserved targets, and once among those preserved because what
    they contain could not be established at all.

    Parameters
    ----------
    diagnostics : FilesystemDiagnostics
        Per-filesystem record the preservation is appended to.
    candidate : TargetCandidate
        The candidate that was preserved rather than deleted.
    reason : str, default=PROTECT_UNKNOWN_ACTIVITY
        Fixed reason token for the preservation.
    """
    diagnostics.protected += 1
    diagnostics.protected_targets.append(candidate.path)
    diagnostics.protected_details.append(ProtectedTarget(candidate.path, reason))
    diagnostics.protection_reasons[reason] += 1
    if candidate.last_activity is None or reason == PROTECT_UNKNOWN_ACTIVITY:
        diagnostics.unknown_activity += 1
