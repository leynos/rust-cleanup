"""Witness a real custody link as the only veto on two eligible siblings."""

import contextlib
import dataclasses
import typing as typ

import pytest
from attempt_support import ORDER
from matrix_attempts import adapt
from matrix_fences import fenced
from relisting_support import HASH
from test_combined_sequence_support import plant, released_guards
from test_group_pressure_faults import History
from test_group_survival_properties import _everything
from test_mixed_policy import Lab
from test_mixed_pressure_state import _check, _seed

from rust_cleanup import group_execution
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path, PurePosixPath

    from rust_cleanup import (
        artefact_contracts,
        artefact_preview,
        group_relisting,
        lease_handle,
        profile_guard,
    )
    from rust_cleanup.artefact_vocabulary import PreservationReason

_PENDING = "lease-custody-pending"
type Frozen = tuple[
    artefact_preview.FixedSelection, group_execution.GroupExecution | None
]


@dataclasses.dataclass(slots=True)
class Forest:
    """Use identical hashes so success cannot be borrowed from another unit."""

    lab: Lab
    layout: GroupLayout
    subjects: tuple[Path, Path] = dataclasses.field(init=False)
    unit: Path = dataclasses.field(init=False)
    other: Path = dataclasses.field(init=False)
    targets: tuple[Path, ...] = dataclasses.field(init=False)
    original: dict[Path, dict[str, tuple[int, int, bytes]]] = dataclasses.field(
        init=False
    )

    def __post_init__(self) -> None:
        """Place two old groups beneath a single unmarked outer target."""
        _seed(self.lab, a="normal")
        first = plant(self.lab, self.layout, "target/first", 7)
        second = plant(self.lab, self.layout, "target/second", 6)
        self.subjects = first, second
        self.unit = first.parents[1]
        (self.unit / "keep.txt").write_bytes(b"shared container")
        self.other = plant(self.lab, self.layout, "independent", 5)
        young = plant(self.lab, self.layout, "target/young", 1)
        neighbour = Lab(self.lab.home / "outside", self.lab.capture)
        outside = plant(neighbour, self.layout)
        neighbour.command({"a": (97,)}, "--artefacts", "--dry-run")
        preview = neighbour.result.artefacts
        assert preview is not None, neighbour.errors
        self.verify_positions(preview.planned, (outside,))
        self.targets = (*self.subjects, self.other, young, outside)
        # Include the unmarked outer unit, intermediate directories and every
        # target inode. Keep mutable state and the registry outside both roots.
        roots = (self.unit.parent, outside.parents[1])
        self.original = {root: _everything(root) for root in roots}

    def check_disk(self, removed: tuple[Path, ...]) -> None:
        """Match every entry to the independently specified removal closure."""
        scope = self.unit.parent
        for target in removed:
            for name in ORDER[self.layout]:
                key = (target / name).relative_to(scope).as_posix()
                del self.original[scope][key]
        for root, expected in self.original.items():
            assert _everything(root) == expected, root
        for target in self.targets:
            released_guards(self.lab.home, target)

    def verify_positions(
        self,
        positions: tuple[artefact_contracts.GroupDisposition, ...],
        expected: tuple[Path, ...],
    ) -> None:
        """Require the exact ordered identities including target and profile."""
        actual = [
            (r.group.target, str(r.group.profile), r.group.layout, r.group.hash)
            for r in positions
        ]
        assert actual == [(path, "debug", self.layout, HASH) for path in expected], (
            actual
        )

    def prove_eligible(self) -> None:
        """Observe the same command's free preview before changing any lock."""
        self.lab.command({"a": (97,)}, "--artefacts", "--dry-run")
        result = self.lab.result
        assert not result.planned_deletions, result
        assert result.artefacts is not None, result
        self.verify_positions(result.artefacts.planned, (*self.subjects, self.other))
        self.check_disk(())


@dataclasses.dataclass(slots=True)
class Turn:
    """Observe acquisition only on the command's own private registry."""

    forest: Forest
    phase: str
    patch: pytest.MonkeyPatch = dataclasses.field(default_factory=pytest.MonkeyPatch)
    release: contextlib.ExitStack = dataclasses.field(
        default_factory=contextlib.ExitStack
    )
    events: list[tuple[str, Path]] = dataclasses.field(default_factory=list)
    frozen: list[artefact_preview.FixedSelection] = dataclasses.field(
        default_factory=list
    )

    def capture(self, result: Frozen) -> Frozen:
        """Clear a planning fence or introduce a late one after selection.

        Returns
        -------
        tuple
            The original fixed selection and execution object.
        """
        self.frozen.append(result[0])
        match self.phase:
            case "planning":
                self.release.close()
                self.events.append(("released", self.forest.unit))
            case "late":
                self.arm()
        return result

    def arm(self) -> None:
        """Keep a private link alive with no writer or holder remaining."""
        registry = LeaseRegistry(self.forest.lab.home / "leases")
        self.release.enter_context(fenced(registry, self.forest.unit))

    def observe(self, registry: LeaseRegistry) -> LeaseRegistry:
        """Observe the actual refusal, then clear the fence before dispatch resumes.

        Returns
        -------
        LeaseRegistry
            The same private registry with recorded attempts.
        """
        claim = registry.try_exclusive

        def acquire(path: Path) -> tuple[LeaseStatus, lease_handle.Lease | None]:
            """Remove the late veto only after the registry has refused it.

            Returns
            -------
            tuple
                The original non-blocking answer.
            """
            result = claim(path)
            self.events.append(("claim", path))
            if self.phase == "late" and path == self.forest.unit:
                if result[1] is not None:
                    result[1].release()
                assert result == (LeaseStatus.FENCED, None), result
                self.release.close()
                self.events.append(("released", path))
            else:
                self.verify_claim(path, *result)
            return result

        self.patch.setattr(registry, "try_exclusive", acquire)
        return registry

    @staticmethod
    def verify_claim(
        path: Path, status: LeaseStatus, lease: lease_handle.Lease | None
    ) -> None:
        """Require an acquired handle for this unit before returning it to cleanup."""
        assert lease is not None, (path, status)
        with contextlib.ExitStack() as failure:
            failure.callback(lease.release)
            assert status is LeaseStatus.ACQUIRED, (path, status)
            assert lease.unit == path, (lease.unit, path)
            failure.pop_all()

    def bind(self, ports: group_execution.AttemptPorts) -> group_execution.AttemptPorts:
        """Record guard entry and removal completion on the original ports.

        Returns
        -------
        group_execution.AttemptPorts
            The observed ports with only executable lookup held inactive.
        """

        def guard(
            target: Path, profile: PurePosixPath
        ) -> contextlib.AbstractContextManager[profile_guard.GuardOutcome]:
            """Keep all actual profile locks and their lifetimes.

            Returns
            -------
            contextlib.AbstractContextManager
                The invocation's own guard.
            """
            self.events.append(("guard", target))
            return ports.guard(target, profile)

        def remove(
            checked: group_relisting.CheckedGroup, completed: list[PurePosixPath]
        ) -> PreservationReason | None:
            """Detect a premature reread, including one charged to a refusal.

            Returns
            -------
            PreservationReason | None
                The original remover result.
            """
            lab = self.forest.lab
            finished = sum(kind == "removed" for kind, _ in self.events)
            assert len(lab.history.reads) == finished + 1, lab.history.reads
            reason = ports.remove(checked, completed)
            self.events.append(("removed", checked.group.target))
            return reason

        return dataclasses.replace(
            ports, guard=guard, remove=remove, running=lambda _: False
        )

    def run(self) -> None:
        """End the refusal run at equality and recover only on replay."""
        lab = self.forest.lab
        replay = self.phase == "replay"
        with self.release, contextlib.ExitStack() as scope:
            scope.callback(self.patch.undo)
            if self.phase == "planning":
                self.arm()
            self.patch.setattr(
                History, "trace_leases", adapt(History.trace_leases, self.observe)
            )
            self.patch.setattr(
                group_execution,
                "freeze_groups",
                adapt(group_execution.freeze_groups, self.capture),
            )
            self.patch.setattr(
                group_execution,
                "AttemptPorts",
                adapt(group_execution.AttemptPorts, self.bind),
            )
            readings = (97, 90, 89) if replay else (97, 90)
            lab.command({"a": readings}, "--artefacts", status=0 if replay else 3)
        assert lab.result.unresolved_pressure == (not replay), lab.errors
        assert not lab.result.planned_deletions, lab.result
        _check(lab, a="critical")
        self.verify()

    def verify(self) -> None:
        """Bind all terminal records to one freeze and the actual removals."""
        forest = self.forest
        lab = forest.lab
        (fixed,) = self.frozen
        refused = forest.subjects if self.phase == "late" else ()
        done = forest.subjects if self.phase == "replay" else (forest.other,)
        expected = (*refused, *done)
        forest.verify_positions(fixed.preview.planned, expected)
        records = lab.result.group_records
        assert [r.group for r in records] == [p.group for p in fixed.preview.planned], (
            records
        )
        report = lab.result.artefact_report
        assert report is not None, lab.errors
        pending = {_PENDING: 2} if self.phase == "planning" else {}
        assert report.planning_preserved == pending, report
        assert report.counts.preserved == len(refused), report
        for row in records[: len(refused)]:
            assert (row.state, row.reason, row.completed_members) == (
                "preserved",
                _PENDING,
                (),
            ), row
        for row in records[len(refused) :]:
            assert (row.state, row.reason) == ("completed", None), row
            assert tuple(map(str, row.completed_members)) == ORDER[forest.layout], row
        self.verify_events(done)
        forest.check_disk(done)

    def verify_events(self, done: tuple[Path, ...]) -> None:
        """Distinguish a unit claim from an individual target's guard."""
        expected = []
        unit = self.forest.unit
        if self.phase != "planning":
            expected.append(("claim", unit))
        if self.phase != "replay":
            expected.extend([("released", unit), ("claim", self.forest.other)])
        for target in done:
            expected.extend([("guard", target), ("removed", target)])
        assert self.events == expected, self.events


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize("layout", list(GroupLayout), ids=lambda layout: layout.value)
@pytest.mark.parametrize("phase", ["planning", "late"])
def test_sole_veto(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: GroupLayout, phase: str
) -> None:
    """A cleared custody veto cannot expand a frozen plan, even under pressure."""
    forest = Forest(Lab(tmp_path, capsys), layout)
    forest.prove_eligible()
    Turn(forest, phase).run()
    Turn(forest, "replay").run()
