"""Witness ordinary Cargo recovery at each guarded removal boundary."""

import errno
import sys
import typing as typ
from pathlib import PurePosixPath

import cargo_removal_support as removal
import cargo_witness_support as support
import pytest
import relisting_support as planning
import test_cargo_witness_removal as corpus
from attempt_support import Disturbed, failing
from attempt_support import attempt as _attempt
from test_group_survival_properties import _everything

from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.artefact_vocabulary import GroupLayout, GroupState
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_attempt import Stops

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup import artefact_contracts, reclaim

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(600)]
# Documentation lives outside the profile. Legacy examples use a shared
# container, whereas per-unit output is owned below its hash directory.
_DOCS = [(package, "doc-lib") for package in ("fixed", "macros", "probe", "shared")]
_NO_OUTPUT = {
    ("legacy", "build"): [("probe", "example")],
    ("legacy", "check"): [("probe", "example")],
    ("legacy", "doc"): _DOCS,
    ("per-unit", "doc"): _DOCS,
}
type Key = tuple[PurePosixPath, GroupLayout, str]


def _inspected(target: Path) -> reclaim.BuildStatus:
    """Ask a fresh inspection of the host's processes.

    Returns
    -------
    BuildStatus
        The verdict.
    """
    return ProcActiveBuildDetector.snapshot().detect(target)


def _key(unit: removal.Unit) -> Key:
    """Read the identity from the fixture's directory grammar.

    Returns
    -------
    tuple
        The fixed debug profile, layout and unit hash.
    """
    if unit.fingerprint.name == "fingerprint":
        return (
            PurePosixPath("debug"),
            GroupLayout.PER_UNIT,
            unit.fingerprint.parent.name,
        )
    return PurePosixPath("debug"), GroupLayout.LEGACY, unit.name.rsplit("-", 1)[1]


def _domain(row: dict, found: list[removal.Unit], command: str) -> list[removal.Unit]:
    """Check the complete package population before excluding preserved kinds.

    Returns
    -------
    list
        Only classified units with owned outputs.
    """
    corpus._assert_recorded_kinds(found, command)
    eligible = corpus._eligible(row, found)
    skipped = sorted(
        (unit.name.rsplit("-", 1)[0], unit.kind)
        for unit in eligible
        if all(unit.fingerprint in path.parents for path in unit.members)
    )
    expected = _NO_OUTPUT.get((row["layout"], command), [])
    assert skipped == expected, f"{row['cargo']} {command} no output: {skipped}"
    assert all(_key(unit)[1].value == row["layout"] for unit in found), "mixed layout"
    return [
        unit
        for unit in eligible
        if (unit.name.rsplit("-", 1)[0], unit.kind) not in skipped
    ]


def _order(profile: Path, unit: removal.Unit) -> tuple[PurePosixPath, ...]:
    """Enumerate the independent output, fingerprint and directory sequence.

    Returns
    -------
    tuple
        Target-relative paths with same-inode output names adjacent.
    """
    links: dict[tuple[int, int], list[Path]] = {}
    metadata = []
    for path in sorted(unit.members):
        if unit.fingerprint in path.parents:
            metadata.append(path)
        else:
            info = path.stat()
            links.setdefault((info.st_dev, info.st_ino), []).append(path)
    outputs = [path for group in links.values() for path in group]
    directories = removal.own_directories(profile, unit)
    assert outputs, unit.name
    assert metadata, unit.name
    assert directories, unit.name
    names = (*outputs, *metadata, *directories)
    assert len(set(names)) == len(names), "duplicate fixture member"
    return tuple(PurePosixPath(path.relative_to(profile.parent)) for path in names)


def _stopped_at(
    group: artefact_contracts.ArtefactGroup, step: int
) -> tuple[artefact_contracts.GroupDisposition, Stops, list[str]]:
    """Attempt one group and observe the injected operation independently.

    Returns
    -------
    tuple
        The one disposition, stop scope and intercepted operation names.
    """
    records: list[artefact_contracts.GroupDisposition] = []
    disturbed = Disturbed(detect=_inspected, remove_for_real=True, kept=records.append)
    with pytest.MonkeyPatch.context() as patch:
        calls = failing(patch, step, OSError(errno.EACCES, "refused"), after=False)
        _, stop = _attempt(group, [], disturbed)
    (record,) = records
    assert record.group == group, "wrong recorded unit"
    return record, stop, calls


class Trial(typ.NamedTuple):
    """One unit's independent expectation across all restored attempts."""

    unit: removal.Unit
    names: tuple[PurePosixPath, ...]
    operations: list[str]

    def check(self, target: Path, step: int) -> Key:
        """Compare both the record and the entire target with the fixture.

        Returns
        -------
        tuple
            The actual attempted profile, layout and hash.
        """
        (group,) = (
            found
            for found in planning.planned(target, planning.invocation())
            if (found.profile, found.layout, found.hash) == _key(self.unit)
        )
        before = _everything(target)
        assert all(str(path) in before for path in self.names), "incomplete restore"
        record, stop, calls = _stopped_at(group, step)
        if step == len(self.names):
            assert calls == self.operations, "incorrect whole sequence"
            assert (record.state, record.reason, stop) == (
                GroupState.COMPLETED,
                None,
                Stops.NOTHING,
            ), "incomplete successful attempt"
        else:
            assert calls == self.operations[: step + 1], "missed refusal"
            state = GroupState.FAILED if step else GroupState.PRESERVED
            assert (record.state, record.reason) == (state, Reason.REMOVAL_FAILED), (
                "wrong refusal disposition"
            )
            assert stop is (Stops.PROFILE if step else Stops.NOTHING), "wrong stop"
        assert record.completed_members == self.names[:step], "wrong confirmed prefix"
        for path in self.names[:step]:
            del before[str(path)]
        assert _everything(target) == before, "wrong surviving tree"
        return group.profile, group.layout, group.hash


def _exercise(
    crate: support.Crate, saved: Path, command: tuple[str, ...], unit: removal.Unit
) -> Key:
    """Restore before the whole operation and each zero-based refusal.

    Returns
    -------
    tuple
        Identity reached by the complete and all partial attempts.
    """
    removal.restore(crate, saved)
    names = _order(crate.profile(), unit)
    files = len(unit.members)
    trial = Trial(unit, names, ["unlink"] * files + ["rmdir"] * (len(names) - files))
    target = crate.path / "target"
    key = trial.check(target, len(names))
    removal.assert_recovered(crate, command, unit, "a whole removal")
    for step in range(len(names)):
        removal.restore(crate, saved)
        assert trial.check(target, step) == key, "changed unit"
        removal.assert_recovered(crate, command, unit, f"{step} of {len(names)}")
    return key


@corpus.COMMANDS
@support.ROWS
def test_an_attempt_stopped_at_any_step_is_recovered(
    row: dict, command: tuple[str, ...], capsys: pytest.CaptureFixture[str]
) -> None:
    """Every output-bearing unit recovers from the full set of prefixes."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        found = corpus._workspace(row, crate, command)
        eligible = _domain(row, found, command[0])
        expected = [_key(unit) for unit in eligible]
        assert expected, "empty domain"
        assert len(expected) == len(set(expected)), "ambiguous domain"
        counts = [
            (u.name, len(u.members), len(removal.own_directories(crate.profile(), u)))
            for u in eligible
        ]
        saved = removal.save(crate)
        reached = [_exercise(crate, saved, command, unit) for unit in eligible]
        assert sorted(reached) == sorted(expected), "lost attempt"
        with capsys.disabled():
            sys.stdout.write(
                f"\nRecovered {row['cargo']} {command[0]} (unit, unlink, rmdir)"
                f" {counts}\n"
            )
