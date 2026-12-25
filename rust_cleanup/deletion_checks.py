"""Ordered safety checks performed under a candidate's exclusive lease.

The reclaimer decides whether a planned candidate is still the object it
planned to delete. Keeping those checks here leaves :mod:`reclamation` to
sequence the lease, the checks, and the removal, while the order of the checks
itself - which is part of the observable contract - stays in one place.

Every check is a query over injected ports. A rejected candidate carries one
fixed reason, and the first failing check supplies it.
"""

import dataclasses
import typing as typ

from rust_cleanup.diagnostics import (
    PROTECT_ACTIVE_BUILD,
    PROTECT_CARGO_LOCK,
    PROTECT_EVIDENCE_LOST,
    PROTECT_PATH_REPLACED,
    PROTECT_PATH_UNIDENTIFIED,
)
from rust_cleanup.reclaim import (
    ActiveBuildDetector,
    ActivityGetter,
    BuildStatus,
    EvidenceChecker,
    FileIdentityGetter,
    MountCheck,
    ScopeResolver,
    ScopeStatus,
    TargetCandidate,
    revalidation_failure,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.cargo_locks import LockProbe
    from rust_cleanup.plans import FilesystemPlan


@dataclasses.dataclass(frozen=True, slots=True)
class DeletionChecks:
    """Ports and roots the pre-deletion checks observe under the lease.

    Attributes
    ----------
    detector_factory : collections.abc.Callable[[], ActiveBuildDetector]
        Builds the detector consulted immediately before each deletion, so the
        answer is fresh rather than the sweep's opening snapshot.
    lock_probe : LockProbe
        Reports whether a build currently holds a candidate's Cargo lock.
    path_identity : FileIdentityGetter
        Re-reads the candidate's device and inode under the lease.
    activity_getter : ActivityGetter
        Re-reads a candidate's newest artefact mtime before it is deleted.
    evidence : EvidenceChecker
        Reapplies discovery's acceptance rule to the live directory.
    scope_resolver : ScopeResolver
        Classifies the live path against the effective roots.
    roots : tuple[pathlib.Path, ...]
        Canonical effective scan roots the candidate must still lie inside.
    mount_check : MountCheck
        Reads the mount table again for anything mounted at or below the
        candidate.
    """

    detector_factory: cabc.Callable[[], ActiveBuildDetector]
    lock_probe: LockProbe
    path_identity: FileIdentityGetter
    activity_getter: ActivityGetter
    evidence: EvidenceChecker
    scope_resolver: ScopeResolver
    roots: tuple[Path, ...]
    mount_check: MountCheck

    def protection_reason(
        self, plan: FilesystemPlan, candidate: TargetCandidate
    ) -> str | None:
        """Return the first failed check's fixed reason, or ``None``.

        The checks run in a fixed order, and each one names a distinct fact:
        a replaced path, a live build, a held Cargo lock, changed or recent
        activity, evidence that has gone, a path that has left the planned
        scope, and a mount at or below it. The mount table is read last, so
        as little time as possible passes between that read and the removal.
        Iterating over the checks rather than nesting them keeps that order in
        one place and lets every check be read on its own. The lease is not
        one of these checks; the reclaimer holds it before calling and
        releases it after the removal.

        Returns
        -------
        str | None
            The preserve reason from the first failed check, or ``None`` when
            the candidate may be deleted.
        """
        for check in (
            self._identity_reason,
            self._build_reason,
            self._lock_reason,
            self._activity_reason,
            self._evidence_reason,
            self._scope_reason,
            self._mount_reason,
        ):
            reason = check(plan, candidate)
            if reason is not None:
                return reason
        return None

    def _identity_reason(
        self, _plan: FilesystemPlan, candidate: TargetCandidate
    ) -> str | None:
        """Name a candidate path that no longer holds the planned directory.

        Discovery recorded the directory's device and inode. Re-reading them
        under the lease turns "the path still exists" into "the path still
        names the object that was planned". A candidate supplied without a
        recorded identity cannot be compared, so it is preserved rather than
        trusted on the remaining checks.

        Returns
        -------
        str | None
            ``PROTECT_PATH_UNIDENTIFIED`` when no identity was recorded,
            ``PROTECT_PATH_REPLACED`` when the identity changed or cannot be
            read, otherwise ``None``.
        """
        if candidate.identity is None:
            return PROTECT_PATH_UNIDENTIFIED
        live = self.path_identity(candidate.path)
        if live != candidate.identity:
            return PROTECT_PATH_REPLACED
        return None

    def _build_reason(
        self, plan: FilesystemPlan, candidate: TargetCandidate
    ) -> str | None:
        """Name a build the fresh detector sees, which discovery may have missed.

        An uncertain inspection shares this reason with an active build:
        ownership cannot be ruled out either way. It is counted on the plan's
        diagnostics, which the ``deletion`` event reports, so that telemetry
        can tell it from a build.

        Returns
        -------
        str | None
            ``PROTECT_ACTIVE_BUILD`` unless the detector observed the target
            free, otherwise ``None``.
        """
        status = self.detector_factory().detect(candidate.path)
        if status is BuildStatus.UNCERTAIN:
            plan.diagnostics.uncertain_inspections += 1
        return None if status is BuildStatus.FREE else PROTECT_ACTIVE_BUILD

    def _lock_reason(
        self, _plan: FilesystemPlan, candidate: TargetCandidate
    ) -> str | None:
        """Name a held or unreadable Cargo lock, which only a "free" clears.

        Lock absence is not evidence of inactivity, so only a definite answer
        lets the candidate proceed.

        Returns
        -------
        str | None
            ``PROTECT_CARGO_LOCK`` unless the probe reported the lock free.
        """
        if self.lock_probe.holds_lock(candidate.path) is not False:
            return PROTECT_CARGO_LOCK
        return None

    def _activity_reason(
        self, plan: FilesystemPlan, candidate: TargetCandidate
    ) -> str | None:
        """Reconfirm the activity snapshot the candidate was planned against.

        Returns
        -------
        str | None
            The reason activity revalidation failed, or ``None`` when the
            candidate is still stale.
        """
        return revalidation_failure(candidate, plan.cutoff_time, self.activity_getter)

    def _evidence_reason(
        self, _plan: FilesystemPlan, candidate: TargetCandidate
    ) -> str | None:
        """Name output whose Cargo evidence has gone since discovery.

        The evidence port reports an uninspectable directory as declined, so
        this policy receives only domain values and still protects it.

        Returns
        -------
        str | None
            ``PROTECT_EVIDENCE_LOST`` when discovery would no longer accept the
            directory, otherwise ``None``.
        """
        declined = self.evidence(candidate.path)
        return None if declined is None else PROTECT_EVIDENCE_LOST

    def _scope_reason(
        self, _plan: FilesystemPlan, candidate: TargetCandidate
    ) -> str | None:
        """Name a candidate that has become a link or left every scan root.

        The path was canonical and in scope when it was planned. A directory
        replaced by a symbolic link, or one whose canonical path no longer lies
        inside an effective root, would delete something other than what
        discovery offered, so it is preserved instead. Every status other than
        ``IN_SCOPE`` protects, so a future live fact cannot silently permit a
        deletion.

        Returns
        -------
        str | None
            ``PROTECT_EVIDENCE_LOST`` unless the resolver reports the candidate
            still in scope, otherwise ``None``.
        """
        status = self.scope_resolver(candidate.path, self.roots)
        if status is not ScopeStatus.IN_SCOPE:
            return PROTECT_EVIDENCE_LOST
        return None

    def _mount_reason(
        self, _plan: FilesystemPlan, candidate: TargetCandidate
    ) -> str | None:
        """Name a mount that deleting the candidate would descend into.

        Discovery asked the same question, but a mount can appear after it.

        Returns
        -------
        str | None
            ``PROTECT_MOUNT_POINT`` or ``PROTECT_MOUNT_UNKNOWN``, or ``None``
            when the table shows nothing at or below the candidate.
        """
        return self.mount_check(candidate.path)
