"""Scoped evidence probes for a single matrix command.

Adapters are scoped to the real invocation. Setup inspection cannot populate a
trace level. No stage can silently overwrite a different earlier observation.
"""

import dataclasses
import typing as typ

import pytest
import test_mixed_policy
from matrix_attempts import instrument_attempt
from matrix_contract import AXES, Row, require
from matrix_fences import fenced
from matrix_subject import CUSTOM, DAYS, TTL, Subject, _age, level
from matrix_timeline import Timeline
from test_mixed_policy import NOW

from rust_cleanup import artefact_inventory as inventory
from rust_cleanup import artefact_preview, planning

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import contextlib
    from pathlib import Path

    from rust_cleanup.artefact_collect import ArtefactCollector
    from rust_cleanup.artefact_contracts import (
        TargetInventory,
    )
    from rust_cleanup.artefact_inventory import Invocation
    from rust_cleanup.artefact_manifest import Listing, Manifest
    from rust_cleanup.artefact_vocabulary import LockSet, PreservationReason
    from rust_cleanup.lease_handle import Lease
    from rust_cleanup.reclaim import TargetCandidate

from rust_cleanup.artefact_vocabulary import AtimeClass, MountClass
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import BuildStatus, LeaseStatus

if typ.TYPE_CHECKING:
    from rust_cleanup import CleanupOutcome, CleanupRun

_LEASE = {
    LeaseStatus.ACQUIRED: "free",
    LeaseStatus.BUSY: "held",
    LeaseStatus.FENCED: "fenced",
    LeaseStatus.UNKNOWN: "unknown",
}
_PROTOCOL = {
    None: "present",
    "guard-lock-missing": "absent",
    "guard-lock-unlisted": "unlisted",
}


def _timestamp(value: int | float | None, context: object) -> int | float:
    """Require a timestamp only when a time-bearing stage is reached.

    Returns
    -------
    int | float
        The exact value supplied by the cleaner.
    """
    if value is None:
        pytest.fail(f"missing timestamp for {context}")
    return value


@dataclasses.dataclass
class Probe:
    """One command and its entered stages, including explicitly injected faults."""

    subject: Subject
    release: contextlib.ExitStack
    setup: Row = dataclasses.field(init=False)
    seen: Row = dataclasses.field(default_factory=lambda: dict.fromkeys(AXES))
    mutations: list[str] = dataclasses.field(default_factory=list)
    attempted: list[Path] = dataclasses.field(default_factory=list)
    guards: list[str] = dataclasses.field(default_factory=list)
    details: dict = dataclasses.field(default_factory=dict)
    frozen: list = dataclasses.field(default_factory=list)
    mount_checks: list[str] = dataclasses.field(default_factory=list)

    def observe(self, key: str, value: str) -> None:
        """Refuse inconsistent observations of a stage on the same subject."""
        require(self.seen[key] in {None, value}, (key, self.seen[key], value))
        self.seen[key] = value

    def __post_init__(self) -> None:
        """Check fixture state independently before calling any cleanup port."""
        subject = self.subject
        self.timeline = Timeline(subject)
        self.setup = subject.physical()
        self.owner = BuildStatus[level(subject.setup, "owner").upper()]
        self.access = MountClass(AtimeClass(subject.setup["access"]))
        self.partial = subject.setup["evidence"] == "unavailable"
        self.unknown = subject.setup["lease"] == "unknown"
        registry = LeaseRegistry(subject.lab.home / "leases")
        self.arm(registry, subject.setup["lease"])
        age = max(pair[0] for pair in subject.times.values()) / 10**9
        self.setup.update(
            owner=self.owner.name.lower(),
            access=self.access.atime_class.value,
            lease=_LEASE[self.inspection(registry.inspect)],
            evidence="unavailable" if self.partial else _age(age, subject.limit),
        )

    def inspection(self, real: cabc.Callable[[Path], LeaseStatus]) -> LeaseStatus:
        """Use a read-only inspection unless injecting registry uncertainty.

        Returns
        -------
        LeaseStatus
            The configured answer or the actual registry result.
        """
        return LeaseStatus.UNKNOWN if self.unknown else real(self.subject.target)

    def arm(self, registry: LeaseRegistry, condition: str | None) -> None:
        """Plant real contention at the specified stage, through command exit."""
        if condition == "fenced":
            self.release.enter_context(fenced(registry, self.subject.target))
        if condition not in {"held", "busy"}:
            return
        status, held = registry.acquire_shared(self.subject.target, wait=False)
        require(status is LeaseStatus.ACQUIRED and held is not None, status)
        if held is None:
            pytest.fail("missing shared lease")
        self.release.callback(held.release)

    def detect(self, path: Path) -> BuildStatus:
        """Report the scripted owner on the retained unit only.

        Returns
        -------
        BuildStatus
            The scripted build status for this target.
        """
        if path != self.subject.target:
            return BuildStatus.FREE
        self.observe("owner", self.owner.name.lower())
        return self.owner

    def locate(self, directory: Path) -> tuple[MountClass, Path]:
        """Record planning's actual lookup of the fingerprint mount.

        Returns
        -------
        tuple[MountClass, Path]
            The selected access policy and private mount point.
        """
        require(directory.is_relative_to(self.subject.profile), directory)
        self.observe("access", self.access.atime_class.value)
        return self.access, self.subject.lab.home

    def classify(self, directory: Path) -> MountClass:
        """Independently require a second mount question before acquisition.

        Returns
        -------
        MountClass
            The access class queried at mutation time.
        """
        require(directory == self.subject.profile, directory)
        self.mount_checks.append(self.access.atime_class.value)
        return self.access

    def instrument_registry(
        self, patch: pytest.MonkeyPatch, registry: LeaseRegistry
    ) -> None:
        """Trace the private registry, allowing fault injection after planning."""
        inspect = registry.inspect
        claim = registry.try_exclusive
        subject = self.subject

        def planning_lease(path: Path) -> LeaseStatus:
            """Keep other targets free to express independent evidence.

            Returns
            -------
            LeaseStatus
                The read-only status for this candidate.
            """
            if path != subject.target:
                return inspect(path)
            result = self.inspection(inspect)
            self.observe("lease", _LEASE[result])
            return result

        def exclusive(path: Path) -> tuple[LeaseStatus, Lease | None]:
            """Delay contention until after the fixed plan exists.

            Returns
            -------
            tuple[LeaseStatus, Lease | None]
                The late claim result and any held lease.
            """
            self.attempted.append(path)
            if path != subject.target:
                return claim(path)
            self.arm(registry, subject.trace["outer"])
            result = (
                (LeaseStatus.UNKNOWN, None)
                if subject.trace["outer"] == "unknown"
                else claim(path)
            )
            if result[0] is LeaseStatus.FENCED:
                require(result[1] is None, path)
            self.observe("outer", result[0].name.lower())
            return result

        patch.setattr(registry, "inspect", planning_lease)
        patch.setattr(registry, "try_exclusive", exclusive)

    def instrument_inventory(self, patch: pytest.MonkeyPatch) -> None:
        """Record calls independently of the planning census and final records."""
        subject = self.subject
        original_assemble = artefact_preview.assemble
        manifest = inventory.manifest_of
        protocol = inventory.lock_file_shortfall
        judge = planning.Planner.judge

        def assembled(
            item: TargetInventory,
            listing: ArtefactCollector,
            invocation: Invocation,
            *,
            renewed: bool,
        ) -> TargetInventory:
            """Model a missing entry while keeping whole activity readable.

            Returns
            -------
            TargetInventory
                The production inventory, including incomplete evidence.
            """
            if self.partial and item.target == subject.target:
                listing.partial = True
                self.observe("evidence", "unavailable")
            return original_assemble(item, listing, invocation, renewed=renewed)

        def manifested(group: Listing) -> Manifest:
            """Record the layout and actual last-use instant chosen by A2.

            Returns
            -------
            Manifest
                The original manifest with its production use evidence.
            """
            result = manifest(group)
            self.observe("layout", group.layout.value)
            last = _timestamp(result.use.last_used, group)
            self.observe("evidence", _age(last, subject.limit))
            return result

        def locks(present: frozenset[str], locks: LockSet) -> PreservationReason | None:
            """Credit the protocol level only on a real validation.

            Returns
            -------
            PreservationReason | None
                The production refusal, or None on success.
            """
            reason = protocol(present, locks)
            self.observe("protocol", _PROTOCOL[reason])
            return reason

        def judged(
            owner: planning.Planner, candidate: TargetCandidate, cutoff_time: float
        ) -> str | None:
            """Separate the whole target's strict cutoff from the group limit.

            Returns
            -------
            str | None
                The verdict on this individual candidate.
            """
            if candidate.path == subject.whole:
                require(cutoff_time == NOW - subject.ttl, cutoff_time)
                age = _age(_timestamp(candidate.last_activity, candidate), cutoff_time)
                self.observe("activity", "stale" if age == "older" else age)
            return judge(owner, candidate, cutoff_time)

        patch.setattr(artefact_preview, "assemble", assembled)
        patch.setattr(inventory, "manifest_of", manifested)
        patch.setattr(inventory, "lock_file_shortfall", locks)
        patch.setattr(planning.Planner, "judge", judged)

    def _policy(self, run: CleanupRun) -> None:
        """Observe the merged policy and prove its age source independently."""
        found = {mode: getattr(run.config, mode).stale_after for mode in TTL}
        require(found in (TTL, CUSTOM), found)
        self.observe("whole_ttl", "custom" if found == CUSTOM else "default")
        days = run.config.artefacts.stale_after_days
        self.observe("group_ttl", {v: k for k, v in DAYS.items()}[days])
        require(run.config.artefacts.enabled, "run.config.artefacts.enabled")
        self.observe("run", "dry" if run.dry_run else "real")
        self.details.update(
            whole_ttl=found, days=days, enabled=run.config.artefacts.enabled
        )

    def execute(self) -> int:
        """Run the actual parser, invocation lock and renderer once.

        Returns
        -------
        int
            The exit status checked by the real command helper.
        """
        lab = self.subject.lab
        times = self.subject.clocks()
        status = (
            3
            if not self.subject.dry
            and self.subject.trace["mode"] in {"critical", "pressure"}
            else 0
        )
        original = test_mixed_policy.cleanup_selected_roots
        command = test_mixed_policy.cli.main
        observed = []

        def invoke(argv: cabc.Sequence[str]) -> int:
            """Capture actual status while preserving the normal parser.

            Returns
            -------
            int
                Status delivered by the CLI.
            """
            require(list(argv[2:-1]) == self.subject.flags, argv)
            self.details.update(
                flags=list(argv[2:-1]),
                file=lab.config.read_text(encoding="utf-8")
                if lab.config.exists()
                else None,
            )
            code = command(argv)
            observed.append(code)
            return code

        def instrument(roots: tuple[Path, ...], run: CleanupRun) -> CleanupOutcome:
            """Decorate Lab's isolated invocation, preserving its state store.

            Returns
            -------
            CleanupOutcome
                The completed sweep using the private state and registry.
            """
            self._policy(run)
            with pytest.MonkeyPatch.context() as patch:
                if not isinstance(run.lease_guard, LeaseRegistry):
                    pytest.fail("expected private registry")
                self.instrument_registry(patch, run.lease_guard)
                self.instrument_inventory(patch)
                instrument_attempt(self, patch)
                if run.usage_getter is None:
                    pytest.fail("expected the private measurement port")
                self.timeline.watch_whole(patch)
                adapted = dataclasses.replace(
                    run,
                    active_build_detector=self,
                    mounts=self,
                    usage_getter=self.timeline.meter(run.usage_getter),
                )
                return original(roots, adapted)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(test_mixed_policy.cli, "main", invoke)
            patch.setattr(test_mixed_policy, "cleanup_selected_roots", instrument)
            lab.command({"a": times}, *self.subject.flags, status=status)
        self._verify_recovery(times)
        (actual,) = observed
        return actual

    def _verify_recovery(self, times: tuple[float | None, ...]) -> None:
        """Bind the actual usage and policy transitions to the operation order."""
        lab = self.subject.lab
        readings = [value for _, value in lab.history.reads]
        require(readings == list(times), readings)
        self.setup["initial"] = "unavailable" if readings[0] is None else "known"
        self.observe(
            "usage",
            "initial_loss"
            if readings[0] is None
            else "reread_loss"
            if None in readings
            else "known",
        )
        (info,) = lab.result.filesystems
        self.observe(
            "prior", info.previous_mode.value if info.previous_mode else "absent"
        )
        if readings[0] is not None:
            self.observe("mode", info.selected_mode.value)
            require(info.cutoff_seconds == self.subject.ttl, info)
        self.timeline.verify()
        self.details["timeline"] = self.timeline.events
