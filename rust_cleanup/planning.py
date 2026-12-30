"""Candidate snapshots and per-filesystem policy for one cleanup sweep.

Planning is the query half of a sweep. It turns already-resolved target
directories into typed candidates, groups them by backing filesystem, and
decides - for each filesystem - which retention mode is in force and which of
those candidates that mode may reclaim. Nothing here deletes or persists
anything, so a plan can be produced, inspected, and reported without the
system changing underneath it.

The retention transition belongs to :mod:`rust_cleanup.pressure`, activity
inspection to an injected port, and canonicalization to the adapter that
resolves a target. This module only asks them for an answer and combines it
into a plan, so it holds no operating-system imports of its own and writes no
log records: an environmental failure travels back to its caller as a value,
or through the warning sink the caller supplied.
"""

import dataclasses
import typing as typ

from rust_cleanup.diagnostics import (
    PROTECT_ACTIVE_BUILD,
    PROTECT_CARGO_LOCK,
    PROTECT_LEASE_CUSTODY_PENDING,
    PROTECT_LEASE_HELD,
    PROTECT_LEASE_UNKNOWN,
    PROTECT_RECENT,
    PROTECT_UNKNOWN_ACTIVITY,
    FilesystemDiagnostics,
    record_protected,
)
from rust_cleanup.plans import FilesystemPlan, unmeasurable_plan
from rust_cleanup.pressure import (
    FilesystemIdentity,
    exit_watermark,
    initial_mode,
    mode_cutoff,
    transition_mode,
)
from rust_cleanup.reclaim import (
    BuildStatus,
    LeaseStatus,
    TargetCandidate,
    candidate_order,
    is_eligible,
)
from rust_cleanup.usage import measure_usage

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.activity import InventoryGetter
    from rust_cleanup.cargo_locks import LockProbe
    from rust_cleanup.config import CleanupConfig
    from rust_cleanup.filesystem import ResolvedTarget, UsageGetter
    from rust_cleanup.reclaim import ActiveBuildDetector, LeaseInspector
    from rust_cleanup.state import StateStore


@dataclasses.dataclass(frozen=True, slots=True)
class CandidateSnapshot:
    """One query result over the targets that could be identified.

    Attributes
    ----------
    grouped : dict[FilesystemIdentity, list[TargetCandidate]]
        Candidate snapshots grouped by the filesystem that backs them.
    """

    grouped: dict[FilesystemIdentity, list[TargetCandidate]]


@dataclasses.dataclass(frozen=True, slots=True)
class Planner:
    """Decide candidate eligibility and policy for one sweep.

    The planning pass is the query half of a sweep: it measures usage, reads
    persisted modes, and probes each candidate's Cargo lock. The lock probe
    takes and releases a transient ``flock``; it is an observation, not a lease
    held across the later deletion. Planning writes no persisted state and
    removes nothing; those are the reclaimer's steps.

    Attributes
    ----------
    config : CleanupConfig
        Retention thresholds and watermarks for every mode.
    store : StateStore
        Persisted hysteresis state, supplying the previous mode.
    usage_getter : UsageGetter
        Measures the used capacity of a filesystem.
    inventory_getter : InventoryGetter
        Takes a candidate's inventory, which carries its newest modification
        time.
    detector : ActiveBuildDetector
        Protects targets owned by live build work.
    lock_probe : LockProbe
        Protects targets whose Cargo lock is held or cannot be interrogated.
    lease_probe : LeaseInspector
        Protects targets whose managed build lease is held or cannot be
        inspected. The planning query never writes registry state or takes a
        lock; reclamation acquires the exclusive lease around the deletion.
    now : float
        Wall-clock time the sweep started, in seconds.
    warn : collections.abc.Callable[[str], None]
        Sink for the bounded warnings a query produces.
    """

    config: CleanupConfig
    store: StateStore
    usage_getter: UsageGetter
    inventory_getter: InventoryGetter
    detector: ActiveBuildDetector
    lock_probe: LockProbe
    lease_probe: LeaseInspector
    now: float
    warn: cabc.Callable[[str], None]

    def snapshot(self, targets: list[ResolvedTarget]) -> CandidateSnapshot:
        """Group resolved targets by the filesystem that backs them.

        Parameters
        ----------
        targets : list[ResolvedTarget]
            Canonical target directories with their identified filesystem.

        Returns
        -------
        CandidateSnapshot
            Candidate snapshots grouped by their backing filesystem.
        """
        grouped: dict[FilesystemIdentity, list[TargetCandidate]] = {}
        for target in targets:
            candidate = TargetCandidate(
                target.path,
                target.filesystem,
                self.inventory_getter(target.path).newest_mtime,
                target.identity,
            )
            grouped.setdefault(candidate.filesystem, []).append(candidate)
        return CandidateSnapshot(grouped)

    def plan(
        self, identity: FilesystemIdentity, candidates: list[TargetCandidate]
    ) -> FilesystemPlan:
        """Select mode and derive the ordered candidates eligible for it.

        Parameters
        ----------
        identity : FilesystemIdentity
            Backing filesystem the plan and its mode apply to.

        candidates : list[TargetCandidate]
            Candidate snapshots discovered on that filesystem.

        Returns
        -------
        FilesystemPlan
            The selected policy and safe oldest-first candidate plan.
        """
        plan = self.open_plan(identity, candidates)
        if plan.usage_failed:
            return plan
        with self.lease_probe.inspection_pass():
            judged = [(item, self.judge(item, plan.cutoff_time)) for item in candidates]
        return record_verdicts(plan, judged)

    def open_plan(
        self, identity: FilesystemIdentity, candidates: list[TargetCandidate]
    ) -> FilesystemPlan:
        """Measure usage and select the mode, judging no candidate.

        Parameters
        ----------
        identity : FilesystemIdentity
            Backing filesystem the plan and its mode apply to.
        candidates : list[TargetCandidate]
            Candidate snapshots discovered on that filesystem.

        Returns
        -------
        FilesystemPlan
            A plan with no candidate yet, or one that preserves them all when
            usage cannot be measured.
        """
        previous = self.store.mode_for(identity)
        before = measure_usage(
            self.usage_getter,
            identity.mount_point,
            f"preserving {len(candidates)} candidate(s)",
            warn=self.warn,
        )
        if before is None:
            return unmeasurable_plan(identity, previous, candidates, self.config)
        selected = (
            initial_mode(before, self.config)
            if previous is None
            else transition_mode(previous, before, self.config)
        )
        cutoff = mode_cutoff(selected, self.config)
        diagnostics = FilesystemDiagnostics(
            identity, before, before, previous, selected, cutoff, len(candidates)
        )
        return FilesystemPlan(
            diagnostics,
            [],
            self.now - cutoff,
            exit_watermark(selected, self.config),
        )

    def judge(self, candidate: TargetCandidate, cutoff_time: float) -> str | None:
        """Say why the whole-target rules keep a candidate, recording nothing.

        Parameters
        ----------
        candidate : TargetCandidate
            Candidate with its activity.
        cutoff_time : float
            Time its activity must precede.

        Returns
        -------
        str | None
            The fixed protection reason, or ``None`` for a candidate the plan
            removes whole.
        """
        reason = _protection_reason(
            candidate, self.detector, self.lock_probe, self.lease_probe
        )
        if reason is None and not is_eligible(candidate, cutoff_time):
            # Recorded so that a scan which kept everything for recency does
            # not report no reason at all.
            return PROTECT_RECENT
        return reason


def record_verdicts(
    plan: FilesystemPlan, judged: cabc.Iterable[tuple[TargetCandidate, str | None]]
) -> FilesystemPlan:
    """Record each verdict in order and sort what may be removed, oldest first.

    Parameters
    ----------
    plan : FilesystemPlan
        Plan from :meth:`Planner.open_plan`.
    judged : collections.abc.Iterable[tuple[TargetCandidate, str | None]]
        Each candidate with what :meth:`Planner.judge` said of it.

    Returns
    -------
    FilesystemPlan
        The same plan, with its eligible candidates.
    """
    for candidate, reason in judged:
        if reason is None:
            plan.candidates.append(candidate)
        else:
            record_protected(plan.diagnostics, candidate, reason)
    plan.candidates.sort(key=candidate_order)
    plan.diagnostics.eligible = len(plan.candidates)
    return plan


def _protection_reason(
    candidate: TargetCandidate,
    detector: ActiveBuildDetector,
    lock_probe: LockProbe,
    lease_probe: LeaseInspector,
) -> str | None:
    """Return the fixed reason to preserve a candidate, or ``None``.

    Unknown activity outranks build detection because it is the broader
    uncertainty: a candidate whose contents could not be read cannot be shown
    to be inactive at all. The build probe follows, then the cargo-lock probe,
    and the managed lease probe last. The planning pass names the same causes
    in the same order as the deletion pass that repeats these checks, with one
    deliberate difference: reclamation must hold the lease while it works, so
    it takes that lease first and reports a busy or unanswerable lease before
    consulting the other protections. An uncertain build inspection protects
    under the active-build reason: both mean ownership cannot be ruled out, and
    the sweep records the inspection outcome separately.

    Returns
    -------
    str | None
        A fixed protection reason, or ``None`` when the candidate may proceed.
    """
    if candidate.last_activity is None:
        return PROTECT_UNKNOWN_ACTIVITY
    if detector.detect(candidate.path) is not BuildStatus.FREE:
        return PROTECT_ACTIVE_BUILD
    if lock_probe.holds_lock(candidate.path) is not False:
        return PROTECT_CARGO_LOCK
    lease = lease_probe.inspect(candidate.path)
    return {
        LeaseStatus.BUSY: PROTECT_LEASE_HELD,
        LeaseStatus.FENCED: PROTECT_LEASE_CUSTODY_PENDING,
        LeaseStatus.ACQUIRED: None,
    }.get(lease, PROTECT_LEASE_UNKNOWN)
