"""Fresh nested forests from a fixture-owned component and member oracle."""

import contextlib
import dataclasses
import os
import tempfile
import typing as typ
from pathlib import Path

import hypothesis as hyp
import pytest
from attempt_support import ORDER
from conftest import make_target
from hypothesis import strategies as st
from matrix_attempts import adapt
from relisting_support import HASH, write_unit
from test_group_survival_properties import _everything
from test_mixed_policy import DAY, NOW, Lab

from rust_cleanup import group_execution
from rust_cleanup.artefact_vocabulary import AtimeClass, GroupLayout, MountClass
from rust_cleanup.atime_mounts import MountClassifier
from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    from rust_cleanup.lease_handle import Lease
    from rust_cleanup.reclaim import LeaseStatus

OLD = NOW - 6 * DAY


class Shape(typ.NamedTuple):
    """Use names that share bytes but differ at a component boundary."""

    layout: GroupLayout
    level: int
    suffix: str
    depth: int
    invalidate: bool


def _unit(target: Path, layout: GroupLayout) -> None:
    """Keep old outputs distinct from the activity marker."""
    write_unit(target, layout)
    for path in (target / "debug").rglob("*"):
        os.utime(path, (OLD, OLD))


@dataclasses.dataclass(slots=True)
class Forest:
    """Two shared siblings and an independent target with the same group hash."""

    lab: Lab
    shape: Shape
    root: Path = dataclasses.field(init=False)
    cold: Path = dataclasses.field(init=False)
    other: Path = dataclasses.field(init=False)

    selection: list[tuple] = dataclasses.field(default_factory=list)
    groups: list = dataclasses.field(default_factory=list)

    def __post_init__(self) -> None:
        """Preserve an unmarked target and source hard link across operations."""
        self.root = self.lab.home / "a/0"
        shared = self.root / "target"
        nested = shared.joinpath(*("nested",) * self.shape.depth)
        self.cold = make_target(nested, "cold", OLD)
        warm = make_target(shared, "warm", NOW)
        self.other = make_target(
            self.root / ("target" + self.shape.suffix), "cold", NOW
        )
        (different,) = set(GroupLayout) - {self.shape.layout}
        _unit(self.cold, self.shape.layout)
        _unit(warm, different)
        _unit(self.other, self.shape.layout)
        source = self.root / "source.rs"
        source.hardlink_to(self.cold / "build.o")
        unknown = self.other / "unknown"
        unknown.hardlink_to(source)
        orphan = self.root / "other/target"
        orphan.mkdir(parents=True)
        (orphan / "unclaimed").write_bytes(b"unowned")

    def plan(self) -> None:
        """Establish one cold parent and one disjoint group before intervention."""
        before = _everything(self.root)
        self.lab.command({"a": (self.shape.level,)}, "--artefacts", "--dry-run")
        result = self.lab.result
        assert result.planned_deletions == (self.cold,), result
        assert result.artefacts is not None, result
        (slot,) = result.artefacts.planned
        assert (slot.group.target, slot.group.hash) == (self.other, HASH), slot
        assert slot.group.target.parts[: len(self.cold.parts)] != self.cold.parts, slot
        assert _everything(self.root) == before, "preview changed the forest"

    def run(self, *, veto: bool) -> set[str]:
        """Use the same readings until the final eligible operation.

        Returns
        -------
        set[str]
            Relative paths actually removed by the normal command.
        """
        before = _everything(self.root)
        level = self.shape.level
        threshold = {97: 90, 82: 75}[level]
        readings = [level]
        if not self.shape.invalidate:
            readings.append(threshold)
        if not veto:
            readings.append(threshold - 1)
        with contextlib.ExitStack() as scope:
            self._arm(scope, veto=veto)
            self.lab.command(
                {"a": tuple(readings)}, "--artefacts", status=3 if veto else 0
            )
        assert self.lab.leased == [self.cold, self.other], self.lab.leased
        (record,) = self.lab.result.group_records
        assert [record.group] == self.groups, record
        assert record.group.target == self.other, record
        names = () if veto else ORDER[self.shape.layout]
        assert tuple(map(str, record.completed_members)) == names, record
        assert record.reason == ("atime-disabled" if veto else None), record
        whole = self.cold.relative_to(self.root).parts
        gone = {
            name
            for name in before
            if not self.shape.invalidate and Path(name).parts[: len(whole)] == whole
        }
        gone.update(str((self.other / name).relative_to(self.root)) for name in names)
        after = _everything(self.root)
        assert after == {
            name: data for name, data in before.items() if name not in gone
        }, "unexpected loss outside the planned closure"
        return set(before) - set(after)

    def _capture(self, result: tuple) -> tuple:
        """Capture the command's own selection before any operation.

        Returns
        -------
        tuple
            The unchanged freeze result and execution object.
        """
        frozen, _ = result
        (plan,) = frozen.filesystems
        (parent,) = plan.candidates
        (slot,) = frozen.preview.planned
        group = slot.group
        assert parent.path == self.cold, parent.path
        assert set(frozen.targets) == {self.other}, frozen.targets
        assert (group.target, group.hash, group.layout) == (
            self.other,
            HASH,
            self.shape.layout,
        ), group
        assert group.entries == len(ORDER[self.shape.layout]), group
        self.groups.append(group)
        self.selection.append((
            parent.path.relative_to(self.root),
            parent.last_activity,
            group.target.relative_to(self.root),
            group.profile,
            group.layout,
            group.hash,
            group.last_used,
            group.entries,
            group.logical_bytes,
            group.links,
            group.roots,
            plan.cutoff_time,
            plan.watermark,
        ))
        return result

    def _arm(self, scope: contextlib.ExitStack, *, veto: bool) -> None:
        """Change activity only after selection and disable atime only on retry."""
        patch = scope.enter_context(pytest.MonkeyPatch.context())
        claim = LeaseRegistry.try_exclusive

        patch.setattr(
            group_execution,
            "freeze_groups",
            adapt(group_execution.freeze_groups, self._capture),
        )

        def acquire(
            registry: LeaseRegistry, path: Path
        ) -> tuple[LeaseStatus, Lease | None]:
            """Change the selected parent just before revalidation.

            Returns
            -------
            tuple[LeaseStatus, Lease | None]
                The actual non-blocking claim.
            """
            if path == self.cold and self.shape.invalidate:
                os.utime(self.cold / "build.o", (NOW, NOW))
            return claim(registry, path)

        def bind(actual: group_execution.AttemptPorts) -> group_execution.AttemptPorts:
            """Keep the native classifier for the unmodified run.

            Returns
            -------
            group_execution.AttemptPorts
                The unmodified or veto-strengthened adapter.
            """
            classifier = Disabled if veto else actual.classifier
            return dataclasses.replace(
                actual, classifier=classifier, running=lambda _: False
            )

        patch.setattr(LeaseRegistry, "try_exclusive", acquire)
        patch.setattr(
            group_execution, "AttemptPorts", adapt(group_execution.AttemptPorts, bind)
        )


class Disabled(MountClassifier):
    """Simulate a remount between inventory and a real attempted removal."""

    def classify(self, directory: Path) -> MountClass:
        """Disable only this final classifier.

        Returns
        -------
        MountClass
            Unusable last-use evidence.
        """
        assert directory.name == "debug", directory
        return MountClass(AtimeClass.DISABLED)


@pytest.mark.usefixtures("isolate_xdg")
def test_generated_scopes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Each draw creates both private forests and closes them before shrinking."""

    @hyp.settings(max_examples=8, derandomize=True, deadline=None, database=None)
    @hyp.example(Shape(GroupLayout.LEGACY, 82, "s", 1, invalidate=True))
    @hyp.example(Shape(GroupLayout.PER_UNIT, 97, "-2", 0, invalidate=False))
    @hyp.example(Shape(GroupLayout.PER_UNIT, 97, "_other", 2, invalidate=True))
    @hyp.given(
        st.builds(
            Shape,
            st.sampled_from(list(GroupLayout)),
            st.sampled_from([82, 97]),
            st.sampled_from(["s", "-2", "_other"]),
            st.integers(0, 2),
            st.booleans(),
        )
    )
    def compare(shape: Shape) -> None:
        """Forbid a stronger veto from granting removal in this fixed unit."""
        with tempfile.TemporaryDirectory(dir=tmp_path) as directory:
            first = Forest(Lab(Path(directory) / "positive", capsys), shape)
            second = Forest(Lab(Path(directory) / "veto", capsys), shape)
            first.plan()
            second.plan()
            allowed = first.run(veto=False)
            limited = second.run(veto=True)
            assert len(first.selection) == 1, first.selection
            assert first.selection == second.selection, shape
            assert limited < allowed, shape

    compare()
