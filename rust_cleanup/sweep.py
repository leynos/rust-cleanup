"""Pressure-aware orchestration of one cleanup sweep.

The sweep discovers candidates once, decides per backing filesystem, and only
then reclaims. Policy transitions stay pure in :mod:`rust_cleanup.pressure`;
the query half of a decision lives in :mod:`rust_cleanup.planning` and the
ordered deletion pass in :mod:`rust_cleanup.reclamation`, so what remains here
is sequencing and composition.

This is the library entry point's composition point: it wires missing adapters,
deletes what is allowed and prints nothing; callers render `CleanupOutcome`.
"""

import functools
import typing as typ

from rust_cleanup import discovery, fallback_survey, sweep_discovery
from rust_cleanup.active_build import active_build_factory, inspect_active_builds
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
    ResolvedTarget,
    filesystem_identity,
    path_identity,
    usage_percent,
)
from rust_cleanup.lease_registry import LeaseRegistry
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
from rust_cleanup.timing import (
    DEFAULT_MONOTONIC,
    Monotonic,
    Span,
    wall_clock_seconds,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.discovery import FallbackChecker
    from rust_cleanup.observability import EventPort
    from rust_cleanup.pressure import FilesystemIdentity
    from rust_cleanup.reclaim import ActivityGetter, TargetCandidate


def cleanup_scan_roots(
    roots: cabc.Sequence[Path], run: CleanupRun | None = None
) -> CleanupOutcome:
    """Apply one pressure-aware sweep across every selected scan root.

    The roots are scanned together and their candidates aggregated, so one
    invocation takes one lock and performs one planning and reclamation pass.
    A scan root that is missing is handled by selection rather than here; an
    empty sequence is a valid request to scan nothing.

    Parameters
    ----------
    roots : collections.abc.Sequence[pathlib.Path]
        Effective scan roots, already validated and free of nesting.

    run : CleanupRun | None, default=None
        Sweep options and injected adapters. ``None`` uses a default run.

    Returns
    -------
    CleanupOutcome
        Aggregate counts, mode decisions, per-target records, and
        unresolved-pressure status.
    """
    sweep = _CleanupSweep(roots, run or CleanupRun())
    return sweep.execute()


class _CleanupSweep:
    """Orchestrate one discovery, decision, and reclamation pass."""

    def __init__(self, roots: cabc.Sequence[Path], run: CleanupRun) -> None:
        """Bind the effective roots and adopt the ports of one sweep."""
        self.roots = tuple(roots)
        self.run = run
        self._adopt_adapters(run)
        self._adopt_run_ports(run)
        self.trace = SweepTrace(
            self.events, self.correlation, self.monotonic, run.dry_run
        )

    def _adopt_adapters(self, run: CleanupRun) -> None:
        """Adopt the filesystem adapters ``run`` injects, defaulting the rest."""
        self.usage_getter = run.usage_getter or usage_percent
        self.identity_getter = run.identity_getter or filesystem_identity
        self.activity_getter: ActivityGetter = (
            run.activity_getter or discovery.newest_mtime
        )
        self.delete_directory: DirectoryDeleter = (
            run.delete_directory
            or functools.partial(delete_directory, warn=run.warn or log_warning)
        )
        # A caller who replaced delete_directory alone gets no other deletion:
        # stopped removals are then left alone unless that port is set too.
        unset = None if run.delete_directory else delete_leftover
        self.delete_leftover = run.delete_leftover or unset
        # The default checker consults the provenance store, so a verified
        # record can substitute for exactly one missing artefact family. The
        # store is adopted once the state store is known, so defer wiring.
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
        """Adopt the ports that live beside the persisted mode state.

        The provenance store and the receipt sink both sit in the state
        directory, so they follow an injected state store rather than the
        environment default. Keeping that grouping here leaves the wider
        port adoption a plain sequence of defaults.
        """
        state_directory = self.store.path.parent
        self.provenance = run.provenance or ProvenanceStore(
            state_directory / PROVENANCE_DIR_NAME
        )
        if self.fallback_checker is None:
            self.fallback_checker = fallback_survey.checker_for(self.provenance)
        self.enrolment = Enrolment(
            provenance=self.provenance,
            admission=self.fallback_checker,
            identity_of=run.file_identity or path_identity,
            warn=self.warn,
            dry_run=run.dry_run,
        )
        # The registry identity is shared with the launcher, which always
        # derives it from the environment; receipts must not split it.
        self.lease_guard = run.lease_guard or LeaseRegistry()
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
            activity_getter=self.activity_getter,
            detector=self.detector,
            lock_probe=self.lock_probe,
            lease_probe=self.lease_guard,
            now=self.now,
            warn=self.warn,
        )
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
        """Discover all candidates and process each backing filesystem.

        An incomplete scan ends the sweep before anything is deleted or
        persisted: a target list the sweep cannot trust must not drive
        destructive or durable steps.

        Returns
        -------
        CleanupOutcome
            Aggregate counts, diagnostics, and unresolved-pressure status.
        """
        span = Span(self.monotonic)
        self.events.emit(
            "sweep", "start", dry_run=self.run.dry_run, correlation=self.correlation
        )
        # Fallible I/O belongs to the run, not to constructing the sweep: the
        # build snapshot, persisted state, and their adapters are established
        # here so a constructor cannot fail with process or state reads.
        self.detector = inspect_active_builds(self.run, self.trace)
        load_state(self.store, self.trace)
        scan = scan_every_root(
            self.roots,
            self.trace,
            self.fallback_checker,
            mount_check=self.mount_check,
        )
        record_mount_receipts(self.receipts, scan.omissions, sweep_id=self.correlation)
        if not scan.complete:
            close_receipts(self.receipts, owned=self._owns_receipts)
            return abandon_sweep(self.roots, scan, self.trace, span)
        exempt = sweep_discovery.veto_exempt_targets(scan)
        self._build_ports(self.run, exempt)
        targets, unresolved, escaped = self._resolve_targets(scan.targets)
        # Record each verified target before planning. This writes provenance
        # records, so it is an explicit step in the command sequence rather than
        # a side effect hidden inside resolution.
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
            grouped = self.planner.snapshot(targets).grouped
            diagnostics = [
                self._process_filesystem(identity, grouped[identity])
                for identity in sorted(grouped, key=filesystem_sort_key)
            ]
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
            )
        finally:
            close_receipts(self.receipts, owned=self._owns_receipts)
        self.events.emit(
            "sweep",
            "finish",
            outcome="unresolved" if outcome.unresolved_pressure else "completed",
            dry_run=self.run.dry_run,
            duration_ms=span.close(),
            scanned=outcome.scanned,
            deleted=outcome.deleted,
            filesystems=len(diagnostics),
            unidentified=unidentified,
            omitted=outcome.omitted,
            roots=len(self.roots),
            correlation=self.correlation,
        )
        return outcome

    def _resolve_targets(
        self, targets: cabc.Iterable[Path]
    ) -> tuple[
        list[ResolvedTarget],
        list[sweep_discovery.UnresolvedTarget],
        list[discovery.Omission],
    ]:
        """Identify each in-root target, preserving the ones that fail.

        This step reads and writes nothing: the enrolment that records verified
        output runs in :meth:`execute` after resolution. A target that resolves
        outside every effective root is returned as an
        omission instead of an error: the roots, not the walk, define what may
        be deleted, and an operator needs to see that something was excluded.

        Returns
        -------
        tuple[list[ResolvedTarget], list[UnresolvedTarget], list[Omission]]
            The identified targets, the preserved targets with their reasons,
            and any target that escaped the effective roots.
        """
        kept, escaped = sweep_discovery.confine_targets(targets, self.roots)
        resolved, unresolved = sweep_discovery.resolve_targets(
            kept, self.identity_getter
        )
        if unresolved:
            self.warn("Warning: preserving a target; cannot identify its filesystem")
        return resolved, list(unresolved), escaped

    def _process_filesystem(
        self, identity: FilesystemIdentity, candidates: list[TargetCandidate]
    ) -> FilesystemDiagnostics:
        """Select policy, reclaim candidates, then persist the chosen mode.

        Returns
        -------
        FilesystemDiagnostics
            The completed per-filesystem sweep diagnostics.
        """
        span = Span(self.monotonic)
        plan = self.planner.plan(identity, candidates)
        mode = plan.diagnostics.selected_mode.value
        self.events.emit(
            "filesystem_decision",
            "start",
            mode=mode,
            dry_run=self.run.dry_run,
            correlation=self.correlation,
        )
        try:
            self.reclaimer.reclaim(plan)
        finally:
            # Reclaimer decisions are written live; this covers dry-run and stops.
            record_receipts(
                self.receipts,
                plan.diagnostics,
                sweep_id=self.correlation,
                dry_run=self.run.dry_run,
            )
        self.reclaimer.record_outcome(plan)
        self.reclaimer.persist_mode(plan)
        emit_diagnostics(plan.diagnostics, dry_run=self.run.dry_run)
        diagnostics = plan.diagnostics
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
            protected_active_build=diagnostics.protection_reasons.get(
                PROTECT_ACTIVE_BUILD, 0
            ),
            protected_changed=diagnostics.protection_reasons.get(
                PROTECT_REVALIDATION_CHANGED, 0
            ),
            protected_lease_held=diagnostics.protection_reasons.get(
                PROTECT_LEASE_HELD, 0
            ),
            protected_lease_unknown=diagnostics.protection_reasons.get(
                PROTECT_LEASE_UNKNOWN, 0
            ),
            protected_path_replaced=diagnostics.protection_reasons.get(
                PROTECT_PATH_REPLACED, 0
            ),
            duration_ms=span.close(),
            correlation=self.correlation,
        )
        return diagnostics
