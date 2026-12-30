"""Pressure-aware orchestration of one cleanup sweep.

Discover once. The planner applies pressure policy. Sequence whole operations
before retained groups and leave their mutation to the respective executors.
This entry point supplies adapters for the pure pressure policy, planning
and reclamation. Callers render the returned `CleanupOutcome`.
"""

import functools
import typing as typ

from rust_cleanup import activity, discovery, fallback_survey, sweep_discovery
from rust_cleanup.active_build import active_build_factory, inspect_active_builds
from rust_cleanup.artefact_preview import PreviewPlanner
from rust_cleanup.bounded_reads import UnreadEvidence
from rust_cleanup.cargo_locks import FileLockProbe
from rust_cleanup.diagnostics import (
    PROTECT_ACTIVE_BUILD,
    PROTECT_LEASE_HELD,
    PROTECT_LEASE_UNKNOWN,
    PROTECT_PATH_REPLACED,
    PROTECT_REVALIDATION_CHANGED,
    CleanupOutcome,
    FilesystemDiagnostics,
)
from rust_cleanup.evidence import DeclineReasonChecker
from rust_cleanup.filesystem import (
    DirectoryDeleter,
    filesystem_identity,
    path_identity,
    usage_percent,
)
from rust_cleanup.group_attempt import preserve_primary
from rust_cleanup.group_execution import GroupExecution, GroupPorts, ProcessedTargets
from rust_cleanup.leftovers import sweep_leftovers
from rust_cleanup.mount_probe import mount_reason
from rust_cleanup.observability import (
    EventEmitter,
    emit_diagnostics,
    new_correlation,
)
from rust_cleanup.planning import Planner
from rust_cleanup.plans import filesystem_sort_key
from rust_cleanup.provenance_store import PROVENANCE_DIR_NAME, ProvenanceStore
from rust_cleanup.receipts import RECEIPT_DIR_NAME, LocalReceipts
from rust_cleanup.reclamation import Reclaimer
from rust_cleanup.removal import delete_directory, delete_leftover
from rust_cleanup.run import CleanupRun
from rust_cleanup.state import StateStore
from rust_cleanup.sweep_enrolment import Enrolment
from rust_cleanup.sweep_registry import sweep_registry
from rust_cleanup.sweep_telemetry import (
    SweepTrace,
    abandon_sweep,
    close_receipts,
    load_state,
    log_warning,
    record_mount_receipts,
    record_receipts,
    record_unresolved_receipts,
    save_state,
    scan_every_root,
)
from rust_cleanup.timing import DEFAULT_MONOTONIC, Monotonic, Span, wall_clock_seconds

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.discovery import FallbackChecker
    from rust_cleanup.filesystem import ResolvedTarget
    from rust_cleanup.observability import EventPort
    from rust_cleanup.plans import FilesystemPlan


def cleanup_scan_roots(
    roots: cabc.Sequence[Path], run: CleanupRun | None = None
) -> CleanupOutcome:
    """Apply one pressure-aware sweep across every selected scan root.

    Scan all selected roots together under one invocation lock. Selection
    handles missing roots. For example, an empty sequence scans nothing.

    Parameters
    ----------
    roots : collections.abc.Sequence[pathlib.Path]
        Effective scan roots, already validated and free of nesting.
    run : CleanupRun | None, default=None
        Sweep options and injected adapters. ``None`` uses a default run.

    Returns
    -------
    CleanupOutcome
        Counts, modes, target records and unresolved pressure.
    """
    unread = UnreadEvidence()
    sweep = _CleanupSweep(roots, run or CleanupRun(), unread)
    primary = None
    try:
        return sweep.execute()
    except BaseException as error:
        primary = error
        raise
    finally:
        with preserve_primary(primary, "Unread warning"):
            unread.warn_of_unread(sweep.warn)


class _CleanupSweep:
    """Orchestrate one discovery, decision, and reclamation pass."""

    def __init__(
        self, roots: cabc.Sequence[Path], run: CleanupRun, unread: UnreadEvidence
    ) -> None:
        """Bind the effective roots and adopt the ports of one sweep."""
        self.roots = tuple(roots)
        self.run = run
        self.unread = unread
        self._adopt_adapters(run)
        self._adopt_run_ports(run)
        self.trace = SweepTrace(
            self.events, self.correlation, self.monotonic, run.dry_run
        )

    def _adopt_adapters(self, run: CleanupRun) -> None:
        """Adopt the filesystem adapters ``run`` injects, defaulting the rest."""
        self.usage_getter = run.usage_getter or usage_percent
        self.identity_getter = run.identity_getter or filesystem_identity
        self.activity_getter = run.activity_getter or discovery.newest_mtime
        self._adopt_removal(run)

    def _adopt_removal(self, run: CleanupRun) -> None:
        """Keep injected deletion limits together with their fallback policy."""
        self.delete_directory: DirectoryDeleter = (
            run.delete_directory
            if run.delete_directory is not None
            else functools.partial(delete_directory, warn=run.warn or log_warning)
        )
        # A caller who replaced delete_directory alone gets no other deletion:
        # stopped removals are then left alone unless that port is set too.
        unset = delete_leftover if run.delete_directory is None else None
        given = run.delete_leftover
        self.delete_leftover = unset if given is None else given
        self.fallback_checker: FallbackChecker | None = run.fallback
        self.mount_check = run.mount_check or mount_reason

    def _adopt_run_ports(self, run: CleanupRun) -> None:
        """Adopt the clock, telemetry, and state ports ``run`` injects."""
        self.now = wall_clock_seconds() if run.now is None else run.now
        self.monotonic: Monotonic = run.monotonic or DEFAULT_MONOTONIC
        self.events: EventPort = run.events or EventEmitter()
        self.correlation = run.correlation or new_correlation()
        self.store = run.state_store or StateStore()
        self.warn: cabc.Callable[[str], None] = run.warn or log_warning
        self._adopt_state_siblings(run)

    def _adopt_state_siblings(self, run: CleanupRun) -> None:
        """Keep provenance and receipts beside the injected state store."""
        state_directory = self.store.path.parent
        # Targets whose fingerprint records the fallback read normally.
        self.normal_reads: list[Path] = []
        self.provenance = run.provenance or ProvenanceStore(
            state_directory / PROVENANCE_DIR_NAME
        )
        if self.fallback_checker is None:
            self.fallback_checker = fallback_survey.checker_for(
                self.provenance,
                on_normal_read=self.normal_reads.append,
                on_unread_file=self.unread,
            )
        self.enrolment = Enrolment(
            provenance=self.provenance,
            admission=self.fallback_checker,
            identity_of=run.file_identity or path_identity,
            warn=self.warn,
            dry_run=run.dry_run,
        )
        self.lease_guard = run.lease_guard or sweep_registry(
            self.events, self.correlation, self.warn
        )
        self._owns_receipts = run.receipts is None
        self.receipts = run.receipts or LocalReceipts(
            state_directory / RECEIPT_DIR_NAME, warn=self.warn
        )

    def _build_ports(self, run: CleanupRun, base_accepted: frozenset[Path]) -> None:
        """Build the planner and reclaimer over the ports this sweep adopted.

        Both passes consult the opening snapshot and a Cargo lock probe; only
        reclamation rebuilds its detector before deletion, seeing later builds.
        """
        self.lock_probe = run.lock_probe or FileLockProbe()
        self.planner = Planner(
            config=run.config,
            store=self.store,
            usage_getter=self.usage_getter,
            inventory_getter=activity.inventory_getter(self.activity_getter),
            detector=self.detector,
            lock_probe=self.lock_probe,
            lease_probe=self.lease_guard,
            now=self.now,
            warn=self.warn,
        )
        self.preview = PreviewPlanner(self.planner, run, self.normal_reads)
        self._build_reclaimer(run, base_accepted)

    def _build_reclaimer(self, run: CleanupRun, base_accepted: frozenset[Path]) -> None:
        """Use the planner's lock probe and the same lease registry for mutation."""
        self.reclaimer = Reclaimer(
            dry_run=run.dry_run,
            store=self.store,
            usage_getter=self.usage_getter,
            activity_getter=self.activity_getter,
            delete_directory=self.delete_directory,
            detector_factory=active_build_factory(run),
            lock_probe=self.lock_probe,
            lease_guard=self.lease_guard,
            path_identity=run.file_identity or path_identity,
            roots=tuple(root.resolve(strict=False) for root in self.roots),
            evidence=run.evidence
            or DeclineReasonChecker(
                fallback=self.fallback_checker, base_accepted=base_accepted
            ),
            scope_resolver=run.scope_resolver
            or sweep_discovery.FilesystemScopeResolver(),
            events=self.events,
            correlation=self.correlation,
            monotonic=self.monotonic,
            warn=self.warn,
            mount_check=self.mount_check,
            receipts=self.receipts,
            sweep_id=self.correlation,
        )

    def execute(self) -> CleanupOutcome:
        """Reclaim only after complete discovery and save modes only on mutation.

        Returns
        -------
        CleanupOutcome
            Aggregate counts, diagnostics, and unresolved-pressure status.
        """
        span = Span(self.monotonic)
        self.events.emit(
            "sweep", "start", dry_run=self.run.dry_run, correlation=self.correlation
        )
        # Construction must not touch running processes or persisted state.
        self.detector = inspect_active_builds(self.run, self.trace)
        load_state(self.store, self.trace)
        scan = scan_every_root(
            self.roots, self.trace, self.fallback_checker, mount_check=self.mount_check
        )
        record_mount_receipts(self.receipts, scan.omissions, sweep_id=self.correlation)
        if not scan.complete:
            close_receipts(self.receipts, owned=self._owns_receipts)
            return abandon_sweep(self.roots, scan, self.trace, span)
        exempt = sweep_discovery.veto_exempt_targets(scan)
        self._build_ports(self.run, exempt)
        targets, unresolved, escaped = sweep_discovery.identify_targets(
            scan.targets, self.roots, self.identity_getter
        )
        if unresolved:
            self.warn("Warning: preserving a target; cannot identify its filesystem")
        # Publish provenance explicitly before planning verified targets.
        self.enrolment.enrol_targets(targets, exempt)
        unidentified = len(unresolved)
        try:
            # Before planning, so usage is read with that space already freed.
            self.leftovers = sweep_leftovers(
                self.reclaimer, scan.leftovers, self.delete_leftover
            )
            record_unresolved_receipts(
                self.receipts, unresolved, sweep_id=self.correlation
            )
            processed = self._process_targets(targets, unresolved)
            diagnostics = processed.diagnostics
            if not self.run.dry_run:
                save_state(self.store, self.trace)
            outcome = CleanupOutcome(
                scanned=len(scan.targets),
                deleted=sum(item.deleted for item in diagnostics),
                unresolved_pressure=any(not item.exit_reached for item in diagnostics),
                filesystems=tuple(diagnostics),
                roots=self.roots,
                omissions=(*scan.omissions, *escaped),
                leftovers=self.leftovers,
                artefacts=processed.preview,
                group_records=processed.records,
            )
        finally:
            close_receipts(self.receipts, owned=self._owns_receipts)
        self.trace.finish(outcome, span, unidentified)
        return outcome

    @property
    def _combined(self) -> bool:
        """Include enabled groups for previews or explicit mutation."""
        return self.run.config.artefacts.enabled and (
            self.run.dry_run or self.run.prune_groups
        )

    def _process_targets(
        self, targets: list[ResolvedTarget], unresolved: cabc.Sized
    ) -> ProcessedTargets:
        """Keep whole planning sequential and freeze combined decisions once.

        Returns
        -------
        ProcessedTargets
            Ordered filesystem results and only the applicable group evidence.
        """
        process = self._process_filesystem
        if not self._combined:
            grouped = self.planner.snapshot(targets).grouped
            return ProcessedTargets([
                process(self.planner.plan(key, grouped[key]))
                for key in sorted(grouped, key=filesystem_sort_key)
            ])
        fixed = self.preview.freeze(self.preview.snapshot(targets), unresolved)
        if self.run.dry_run:
            preview = [process(plan) for plan in fixed.filesystems]
            return ProcessedTargets(preview, fixed.preview)
        ports = GroupPorts(
            self.usage_getter,
            self.lease_guard,
            self.reclaimer.deletion_checks,
            self.monotonic,
            self.warn,
        )
        groups = GroupExecution(fixed, ports)
        diagnostics = [process(plan, groups) for plan in fixed.filesystems]
        return ProcessedTargets(diagnostics, records=tuple(groups.records))

    def _reclaim_with_receipts(
        self, plan: FilesystemPlan, groups: GroupExecution | None
    ) -> None:
        """Record the stopped prefix even when reclamation is interrupted."""
        primary = None
        try:
            self.reclaimer.reclaim(plan)
            if groups is not None:
                groups.reclaim(plan)
        except BaseException as error:
            primary = error
            raise
        finally:
            with preserve_primary(primary, "Receipt recording"):
                record_receipts(
                    self.receipts,
                    plan.diagnostics,
                    sweep_id=self.correlation,
                    dry_run=self.run.dry_run,
                )

    def _process_filesystem(
        self, plan: FilesystemPlan, groups: GroupExecution | None = None
    ) -> FilesystemDiagnostics:
        """Apply the selected policy, reclaim candidates, then persist the chosen mode.

        Returns
        -------
        FilesystemDiagnostics
            The completed per-filesystem sweep diagnostics.
        """
        span = Span(self.monotonic)
        mode = plan.diagnostics.selected_mode.value
        self.events.emit(
            "filesystem_decision",
            "start",
            mode=mode,
            dry_run=self.run.dry_run,
            correlation=self.correlation,
        )
        self._reclaim_with_receipts(plan, groups)
        self.reclaimer.record_outcome(plan)
        self.reclaimer.persist_mode(plan)
        emit_diagnostics(plan.diagnostics, dry_run=self.run.dry_run)
        diagnostics = plan.diagnostics
        reasons = diagnostics.protection_reasons
        self.events.emit(
            "filesystem_decision",
            "finish",
            outcome="failed" if plan.usage_failed else "completed",
            mode=mode,
            scanned=diagnostics.scanned,
            protected=diagnostics.protected,
            eligible=diagnostics.eligible,
            deleted=diagnostics.deleted,
            failed=diagnostics.failed,
            unknown_activity=diagnostics.unknown_activity,
            protected_active_build=reasons.get(PROTECT_ACTIVE_BUILD, 0),
            protected_changed=reasons.get(PROTECT_REVALIDATION_CHANGED, 0),
            protected_lease_held=reasons.get(PROTECT_LEASE_HELD, 0),
            protected_lease_unknown=reasons.get(PROTECT_LEASE_UNKNOWN, 0),
            protected_path_replaced=reasons.get(PROTECT_PATH_REPLACED, 0),
            duration_ms=span.close(),
            correlation=self.correlation,
        )
        return diagnostics
