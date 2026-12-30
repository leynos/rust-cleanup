"""Ordered reclamation of one planned filesystem sweep.

Planning decides what may be reclaimed; this module carries that decision out.
It deletes in the planned order, re-checks every candidate immediately before
removal, stops as soon as the recovery watermark is met, and persists the
selected mode only for a sweep that completed with measurable usage.
Everything it does is reported through the injected telemetry port, and it
renders nothing itself: what it observed travels back in the plan it was
handed.

Deletion is built around a process-lifetime lease. The reclaimer takes the
candidate's managed exclusive lease without waiting, preserves the tree when
it is busy or unanswerable, and holds the lease until the removal returns. A
managed builder that arrives during the deletion therefore waits or refuses
before it touches the tree, which a probe that releases its lock before the
removal cannot achieve. The existing process and Cargo-lock checks remain, so
an unmanaged writer is still observed as far as a snapshot allows.

The immediate re-check is ordered, and the order is the contract. The recorded
device and inode are compared first, so a path replaced since planning is
named as a replacement rather than as a changed build. A fresh build detector
answers next, because a build that started after discovery is the race the
check narrows. The Cargo lock probe follows, since a held lock is the same
fact observed a different way. Only then is the activity snapshot reconfirmed,
then the evidence discovery accepted, and finally the scope: a candidate that
has become a symbolic link, or whose canonical path has left every effective
root, is not the directory that was planned. Each failed check records its own
fixed reason and nothing is deleted. The evidence and scope questions are
asked through injected ports, so this policy holds no filesystem reader of its
own and can be exercised with scripted answers.

A failed usage re-read leaves the plan unmeasurable, which stops the deletion
loop, keeps the recovery watermark unreached, and suppresses the mode write,
so an unreadable filesystem is never reported as recovered.
"""

import dataclasses
import typing as typ

from rust_cleanup.deletion_checks import DeletionChecks, Protection
from rust_cleanup.diagnostics import (
    DECISION_DELETED,
    DECISION_DELETION_FAILED,
    DECISION_RECOVERY_WATERMARK,
    PROTECT_LEASE_CUSTODY_PENDING,
    PROTECT_LEASE_HELD,
    PROTECT_LEASE_UNKNOWN,
    PROTECT_USAGE_UNAVAILABLE,
    DeletionFailure,
    UnprocessedTarget,
    record_protected,
)
from rust_cleanup.errors import CleanupError
from rust_cleanup.plans import FilesystemPlan, is_recovered
from rust_cleanup.reclaim import LeaseStatus, TargetCandidate
from rust_cleanup.timing import Monotonic, Span
from rust_cleanup.usage import refresh_usage

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.cargo_locks import LockProbe
    from rust_cleanup.filesystem import DirectoryDeleter, UsageGetter
    from rust_cleanup.observability import EventPort
    from rust_cleanup.receipts import ReceiptPort
    from rust_cleanup.reclaim import (
        ActiveBuildDetector,
        ActivityGetter,
        EvidenceChecker,
        FileIdentityGetter,
        LeaseGuard,
        MountCheck,
        ScopeResolver,
    )
    from rust_cleanup.state import StateStore


@dataclasses.dataclass(frozen=True, slots=True)
class Reclaimer:
    """Carry out one filesystem plan through the resolved adapters.

    Attributes
    ----------
    dry_run : bool
        Whether deletion is planned and reported instead of performed.
    store : StateStore
        Persisted hysteresis state that records the selected mode.
    usage_getter : UsageGetter
        Measures the used capacity of a filesystem.
    activity_getter : ActivityGetter
        Re-reads a candidate's newest artefact mtime before it is deleted.
    delete_directory : DirectoryDeleter
        Removes one directory tree.
    detector_factory : collections.abc.Callable[[], ActiveBuildDetector]
        Builds the detector consulted immediately before each deletion, so the
        answer is fresh rather than the sweep's opening snapshot.
    lock_probe : LockProbe
        Reports whether a build currently holds a candidate's Cargo lock.
    lease_guard : LeaseGuard
        Takes the managed tree's exclusive lease without waiting and holds it
        across every remaining check and the deletion itself.
    path_identity : FileIdentityGetter
        Re-reads the candidate's device and inode under the lease, so a path
        replaced after planning is preserved rather than deleted.
    roots : tuple[pathlib.Path, ...]
        Canonical effective scan roots the candidate must still lie inside.
    evidence : EvidenceChecker
        Reapplies discovery's acceptance rule to the live directory.
    scope_resolver : ScopeResolver
        Classifies the live path against the effective roots without exposing
        filesystem operations to the policy.
    events : EventPort
        Telemetry port every boundary is reported through.
    correlation : str
        Token tying this sweep's records together.
    monotonic : Monotonic
        Clock the deletion span's duration is measured with.
    warn : collections.abc.Callable[[str], None]
        Sink for the bounded warnings this sweep produces: a usage re-read that
        failed, and a filesystem left above its recovery watermark.
    mount_check : MountCheck
        Answers whether anything is mounted at or below a candidate.
    """

    dry_run: bool
    store: StateStore
    usage_getter: UsageGetter
    activity_getter: ActivityGetter
    delete_directory: DirectoryDeleter
    detector_factory: cabc.Callable[[], ActiveBuildDetector]
    lock_probe: LockProbe
    lease_guard: LeaseGuard
    path_identity: FileIdentityGetter
    roots: tuple[Path, ...]
    evidence: EvidenceChecker
    scope_resolver: ScopeResolver
    events: EventPort
    correlation: str
    monotonic: Monotonic
    warn: cabc.Callable[[str], None]
    mount_check: MountCheck
    receipts: ReceiptPort | None = None
    sweep_id: str = ""

    def reclaim(self, plan: FilesystemPlan) -> None:
        """Record the dry-run plan, or reclaim until recovery is reached.

        Parameters
        ----------
        plan : FilesystemPlan
            Planned filesystem sweep to record or carry out.
        """
        if self.dry_run:
            self._record_dry_run_plan(plan)
            return
        self._reclaim_until_recovered(plan)

    @staticmethod
    def _record_dry_run_plan(plan: FilesystemPlan) -> None:
        """Record the planned order without touching the filesystem.

        Every planned candidate is reported through the returned outcome, and
        the planned count fills the deletion counter, so an empty dry run still
        reports the policy it would have applied.
        """
        plan.diagnostics.planned_deletions.extend(
            candidate.path for candidate in plan.candidates
        )
        plan.diagnostics.deleted = len(plan.candidates)

    def _reclaim_until_recovered(self, plan: FilesystemPlan) -> None:
        """Delete candidates in order until the recovery watermark is met."""
        span = Span(self.monotonic)
        self.events.emit(
            "deletion",
            "start",
            mode=plan.diagnostics.selected_mode.value,
            correlation=self.correlation,
        )
        for index, candidate in enumerate(plan.candidates):
            if plan.usage_failed:
                self._record_unprocessed(
                    plan,
                    plan.candidates[index:],
                    PROTECT_USAGE_UNAVAILABLE,
                )
                break
            if is_recovered(plan):
                self._record_unprocessed(
                    plan,
                    plan.candidates[index:],
                    DECISION_RECOVERY_WATERMARK,
                )
                break
            self._delete_candidate(plan, candidate)
        self.events.emit(
            "deletion",
            "finish",
            outcome="failed" if plan.usage_failed else "completed",
            deleted=plan.diagnostics.deleted,
            failed=plan.diagnostics.failed,
            uncertain_inspections=plan.diagnostics.uncertain_inspections,
            duration_ms=span.close(),
            correlation=self.correlation,
        )

    def _record(self, plan: FilesystemPlan, path: Path, decision: str) -> None:
        """Write one receipt as the decision completes, when a sink is bound.

        Writing each completed decision immediately keeps earlier receipts
        even if the process is terminated by a signal before the pass returns.
        """
        if self.receipts is None:
            return
        self.receipts.record(
            sweep_id=self.sweep_id,
            mode=plan.diagnostics.selected_mode.value,
            decision=decision,
            path=path,
        )

    @staticmethod
    def _record_unprocessed(
        plan: FilesystemPlan,
        remaining: cabc.Sequence[TargetCandidate],
        decision: str,
    ) -> None:
        """Record every planned candidate the stopped pass never attempted."""
        plan.diagnostics.unprocessed.extend(
            UnprocessedTarget(candidate.path, decision) for candidate in remaining
        )

    def _delete_candidate(
        self, plan: FilesystemPlan, candidate: TargetCandidate
    ) -> None:
        """Lease, revalidate, and delete one candidate, or preserve it.

        The exclusive lease is taken first and released last. Every other
        check therefore observes the tree while a managed builder cannot
        acquire it, and the lease covers the deletion itself rather than only
        the decision to attempt one.
        """
        status, lease = self.lease_guard.try_exclusive(candidate.path)
        if status is LeaseStatus.BUSY:
            record_protected(plan.diagnostics, candidate, PROTECT_LEASE_HELD)
            self._record(plan, candidate.path, PROTECT_LEASE_HELD)
            return
        if status is LeaseStatus.FENCED:
            record_protected(plan.diagnostics, candidate, PROTECT_LEASE_CUSTODY_PENDING)
            self._record(plan, candidate.path, PROTECT_LEASE_CUSTODY_PENDING)
            return
        if status is not LeaseStatus.ACQUIRED or lease is None:
            record_protected(plan.diagnostics, candidate, PROTECT_LEASE_UNKNOWN)
            self._record(plan, candidate.path, PROTECT_LEASE_UNKNOWN)
            return
        try:
            self._delete_leased(plan, candidate)
        finally:
            lease.release()

    def _delete_leased(self, plan: FilesystemPlan, candidate: TargetCandidate) -> None:
        """Run the remaining checks and the deletion under the held lease."""
        found = self._protection(plan, candidate)
        if found is not None:
            plan.diagnostics.uncertain_inspections += found.inspection_incomplete
            record_protected(plan.diagnostics, candidate, found.reason)
            self._record(plan, candidate.path, found.reason)
            return
        try:
            self.delete_directory(candidate.path)
        except CleanupError as error:
            plan.diagnostics.failed += 1
            plan.diagnostics.deletion_failures.append(
                DeletionFailure(candidate.path, str(error))
            )
            self._record(plan, candidate.path, DECISION_DELETION_FAILED)
            # A recursive removal can free space before it raises, so a failed
            # attempt still needs a fresh reading before the next decision.
            refresh_usage(plan, self.usage_getter, warn=self.warn)
            return
        plan.diagnostics.deleted += 1
        plan.diagnostics.deleted_paths.append(candidate.path)
        self._record(plan, candidate.path, DECISION_DELETED)
        refresh_usage(plan, self.usage_getter, warn=self.warn)

    def _protection(
        self, plan: FilesystemPlan, candidate: TargetCandidate
    ) -> Protection | None:
        """Return what the first failed check found, or ``None``.

        The ordered check contract lives in
        :class:`~rust_cleanup.deletion_checks.DeletionChecks`; this method
        binds the reclaimer's ports to it. The exclusive lease is held by the
        caller before these checks run and released after the removal.

        Returns
        -------
        Protection | None
            The finding of the first failed check, or ``None`` when
            the candidate may be deleted.
        """
        return self.deletion_checks().protection(plan, candidate)

    def deletion_checks(self) -> DeletionChecks:
        """Bind the live checks shared by whole targets and groups.

        Returns
        -------
        DeletionChecks
            The same adapters for both strategies, including fresh inspection.
        """
        return DeletionChecks(
            detector_factory=self.detector_factory,
            lock_probe=self.lock_probe,
            path_identity=self.path_identity,
            activity_getter=self.activity_getter,
            evidence=self.evidence,
            scope_resolver=self.scope_resolver,
            roots=self.roots,
            mount_check=self.mount_check,
        )

    def record_outcome(self, plan: FilesystemPlan) -> None:
        """Report the recovery outcome of one completed plan.

        This step reads no persisted state and writes none: it records the
        recovery result the caller renders. Persisting the selected mode is
        :meth:`persist_mode`, a separate step the sweep invokes only after the
        outcome is recorded.

        Parameters
        ----------
        plan : FilesystemPlan
            Completed plan whose recovery outcome is recorded.
        """
        if plan.watermark is not None:
            self._record_recovery(plan)

    def persist_mode(self, plan: FilesystemPlan) -> None:
        """Persist the selected mode for a completed, measurable sweep.

        Parameters
        ----------
        plan : FilesystemPlan
            Completed plan whose selected mode is stored.
        """
        if not self.dry_run and not plan.usage_failed:
            self.store.set_mode(
                plan.diagnostics.identity, plan.diagnostics.selected_mode
            )

    def _record_recovery(self, plan: FilesystemPlan) -> None:
        """Emit the bounded recovery-watermark and unresolved-pressure outcome."""
        diagnostics = plan.diagnostics
        mode = diagnostics.selected_mode.value
        if self.dry_run:
            self.events.emit(
                "recovery_watermark",
                "finish",
                outcome="skipped",
                mode=mode,
                correlation=self.correlation,
            )
            return
        diagnostics.exit_reached = is_recovered(plan)
        outcome = "reached" if diagnostics.exit_reached else "not_reached"
        self.events.emit(
            "recovery_watermark",
            "finish",
            outcome=outcome,
            mode=mode,
            correlation=self.correlation,
        )
        if diagnostics.exit_reached:
            return
        if not plan.usage_failed:
            # An unmeasurable filesystem was reported as unreadable already: no
            # reading exists to say where it sits against the watermark. Naming
            # the protected count distinguishes space the sweep declined to
            # reclaim from a reclaim that simply did not free enough.
            if diagnostics.protected:
                self.warn(
                    "Warning: filesystem remains above its recovery watermark; "
                    f"{diagnostics.protected} candidate(s) were protected"
                )
            else:
                self.warn("Warning: filesystem remains above its recovery watermark")
        self.events.emit(
            "unresolved_pressure",
            "finish",
            outcome="unresolved",
            mode=mode,
            protected=diagnostics.protected,
            correlation=self.correlation,
        )
