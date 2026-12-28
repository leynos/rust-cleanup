"""Options and injected ports for one cleanup sweep.

This module owns the run-options value the composition root builds. It sits
apart from :mod:`rust_cleanup.diagnostics`, which owns the outcome and
per-filesystem records a sweep returns, so wiring dependencies and reporting
what happened stay separate concerns.

Every adapter and port defaults to ``None`` so this value type stays free of
infrastructure imports; the sweep wires the concrete adapters when a caller
does not inject its own, and the command line wires telemetry and the per-run
correlation token at the composition root.
"""

import dataclasses
import typing as typ

from rust_cleanup.config import DEFAULT_CONFIG, CleanupConfig

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.cargo_locks import LockProbe
    from rust_cleanup.discovery import FallbackChecker
    from rust_cleanup.filesystem import (
        DirectoryDeleter,
        IdentityGetter,
        LeftoverDeleter,
        UsageGetter,
    )
    from rust_cleanup.observability import EventPort
    from rust_cleanup.provenance_store import ProvenanceStore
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
    from rust_cleanup.timing import Monotonic


def chosen[T](given: T | None, default: T) -> T:
    """Pick an injected port, or the default when none was given.

    Parameters
    ----------
    given : T | None
        What the caller injected.
    default : T
        The adapter to use when nothing was.

    Returns
    -------
    T
        ``given`` unless it is ``None``, however it reads as a truth value.

    Examples
    --------
    >>> chosen(0, 1), chosen(None, 1)
    (0, 1)
    """
    return default if given is None else given


@dataclasses.dataclass(frozen=True, slots=True)
class CleanupRun:
    """Dependencies and options for one injected cleanup sweep.

    Attributes
    ----------
    config : CleanupConfig
        Retention policy for the sweep, defaulting to ``DEFAULT_CONFIG``.
    dry_run : bool
        Whether deletion is planned and reported instead of performed.
    state_store : StateStore | None
        Persisted-mode store, or ``None`` to use a default store.
    active_build_detector : ActiveBuildDetector | None
        Live-build protection port, or ``None`` to use the default detector.
    detector_factory : collections.abc.Callable[[], ActiveBuildDetector] | None
        Builds the detector consulted immediately before each deletion. ``None``
        builds a fresh default detector, except that an injected
        ``active_build_detector`` is returned as itself so a scripted answer is
        not replaced by a fresh inspection of the host.
    lock_probe : LockProbe | None
        Cargo-lock probe shared by planning and reclamation, or ``None`` to
        probe the default lock files.
    lease_guard : LeaseGuard | None
        Managed tree-lease port shared by planning and reclamation, or ``None``
        to use the local lease registry.
    file_identity : FileIdentityGetter | None
        Live device and inode reader used to detect a replaced candidate, or
        ``None`` to inspect the filesystem directly.
    receipts : ReceiptPort | None
        Local decision-receipt sink, or ``None`` to write bounded receipts
        beside the persisted state.
    evidence : EvidenceChecker | None
        Discovery-evidence port for the pre-deletion re-check, or ``None`` to
        reapply the default acceptance rule.
    fallback : FallbackChecker | None
        Independent-evidence fallback for candidates the base rule declined.
        ``None`` surveys the real tree, so the fallback is on by default.
        Injecting one keeps policy tests deterministic without touching Git or
        the filesystem.
    provenance : ProvenanceStore | None
        Store of verified output records, or ``None`` for a store beside the
        persisted mode state. A store lets a revalidated record substitute for
        one artefact family.
    mount_check : MountCheck | None
        Mount port consulted at discovery and again before deletion, or
        ``None`` to read the kernel's mount table.
    scope_resolver : ScopeResolver | None
        Live-scope port for the pre-deletion re-check, or ``None`` to resolve
        the default filesystem containment.
    usage_getter : UsageGetter | None
        Filesystem usage port, or ``None`` to measure through the default
        adapter.
    identity_getter : IdentityGetter | None
        Filesystem identity port, or ``None`` to identify through the default
        adapter.
    activity_getter : ActivityGetter | None
        Target activity port, or ``None`` to read through the default adapter.
    delete_directory : DirectoryDeleter | None
        Reclamation port, or ``None`` to delete through the default adapter.
        A caller who sets it and leaves ``delete_leftover`` unset has stopped
        removals left alone, so nothing is deleted behind the injected port.
    delete_leftover : LeftoverDeleter | None
        Port that finishes a stopped removal, or ``None`` for the default
        adapter when ``delete_directory`` is also unset. Keyword-only.
    now : float | None
        Epoch second used to derive the inactivity cutoff, or ``None`` to read
        the wall clock once at sweep start.
    monotonic : Monotonic | None
        Clock the telemetry durations are measured with, or ``None`` to measure
        them with :func:`time.monotonic`. Keyword-only, so a positional caller
        cannot land another port in this slot.
    events : EventPort | None
        Telemetry sink, or ``None`` to emit through the default emitter.
    correlation : str | None
        Per-run token attached to telemetry, or ``None`` to mint one for the
        sweep.
    warn : collections.abc.Callable[[str], None] | None
        Sink for bounded warnings, or ``None`` to write them through the
        module logger.
    """

    # Direct callers resolve aliases once. CLI callers preserve selected names.
    config: CleanupConfig = DEFAULT_CONFIG
    dry_run: bool = False
    roots_selected: bool = dataclasses.field(default=False, kw_only=True)
    state_store: StateStore | None = None
    active_build_detector: ActiveBuildDetector | None = None
    detector_factory: cabc.Callable[[], ActiveBuildDetector] | None = None
    lock_probe: LockProbe | None = None
    lease_guard: LeaseGuard | None = dataclasses.field(default=None, kw_only=True)
    file_identity: FileIdentityGetter | None = dataclasses.field(
        default=None, kw_only=True
    )
    receipts: ReceiptPort | None = dataclasses.field(default=None, kw_only=True)
    evidence: EvidenceChecker | None = None
    fallback: FallbackChecker | None = dataclasses.field(default=None, kw_only=True)
    provenance: ProvenanceStore | None = dataclasses.field(default=None, kw_only=True)
    mount_check: MountCheck | None = dataclasses.field(default=None, kw_only=True)
    scope_resolver: ScopeResolver | None = None
    usage_getter: UsageGetter | None = None
    identity_getter: IdentityGetter | None = None
    activity_getter: ActivityGetter | None = None
    delete_directory: DirectoryDeleter | None = None
    delete_leftover: LeftoverDeleter | None = dataclasses.field(
        default=None, kw_only=True
    )
    now: float | None = None
    # Keyword-only, so a positional caller cannot land an event port here.
    monotonic: Monotonic | None = dataclasses.field(default=None, kw_only=True)
    events: EventPort | None = None
    correlation: str | None = None
    warn: cabc.Callable[[str], None] | None = None
