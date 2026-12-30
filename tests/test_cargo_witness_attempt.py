"""Witness ordinary Cargo recovery at each guarded removal boundary."""

import errno
import stat
import sys
import typing as typ
from pathlib import PurePosixPath

import attempt_support as attempts
import cargo_removal_support as removal
import cargo_witness_support as support
import pytest
import relisting_support as planning
import test_cargo_witness_removal as corpus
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
    ("legacy", "build"): [("probe", "example"), ("shared", "lib")],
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
    empty = [u for u in eligible if all(u.fingerprint in p.parents for p in u.members)]
    skipped = sorted((u.name.rsplit("-", 1)[0], u.kind) for u in empty)
    expected = _NO_OUTPUT.get((row["layout"], command), [])
    assert skipped == expected, f"{row['cargo']} {command} no output: {skipped}"
    assert all(_key(unit)[1].value == row["layout"] for unit in found), "mixed layout"
    return [unit for unit in eligible if unit not in empty]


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
) -> tuple[artefact_contracts.GroupDisposition, Stops, list[attempts.Call]]:
    """Attempt one group and observe the injected operation independently.

    Returns
    -------
    tuple
        The one disposition, stop scope and intercepted operation names.
    """
    records: list[artefact_contracts.GroupDisposition] = []
    disturbed = attempts.Disturbed(
        detect=_inspected, remove_for_real=True, kept=records.append
    )
    with pytest.MonkeyPatch.context() as patch:
        calls = attempts.failing(
            patch, step, OSError(errno.EACCES, "refused"), after=False
        )
        _, stop = attempts.attempt(group, [], disturbed)
    (record,) = records
    assert record.group == group, "wrong recorded unit"
    return record, stop, calls


class Trial(typ.NamedTuple):
    """One unit's independent expectation across all restored attempts."""

    unit: removal.Unit
    names: tuple[PurePosixPath, ...]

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
        expected = []
        operations = {stat.S_IFDIR: "rmdir", stat.S_IFREG: "unlink"}
        for path in self.names:
            operation = operations[before[str(path)][0]]
            parent = (target / path).parent.stat()
            expected.append((operation, parent.st_dev, parent.st_ino, path.name))
        record, stop, calls = _stopped_at(group, step)
        if step == len(self.names):
            assert calls == expected, "incorrect whole sequence"
            assert (record.state, record.reason, stop) == (
                GroupState.COMPLETED,
                None,
                Stops.NOTHING,
            ), "incomplete successful attempt"
        else:
            assert calls == expected[: step + 1], "missed refusal"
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


def _image(root: Path) -> dict:
    """Normalize fresh inodes by first name while preserving file times.

    Returns
    -------
    dict
        Contents, link classes, modification and regular file access times.
    """
    links = {}
    image = {}
    for name, (kind, inode, data) in sorted(_everything(root).items()):
        info = (root / name).lstat()
        accessed = info.st_atime_ns if stat.S_ISREG(kind) else None
        image[name] = (
            kind,
            links.setdefault(inode, name),
            data,
            info.st_mtime_ns,
            accessed,
        )
    return image


def _restore(crate: support.Crate, saved: Path) -> None:
    """Compare with the saved tree before copying can move its access times."""
    expected = _image(saved)
    removal.restore(crate, saved)
    assert _image(crate.path / "target") == expected, "incorrect restoration"


def _exercise(
    crate: support.Crate, saved: Path, command: tuple[str, ...], unit: removal.Unit
) -> Key:
    """Restore before the whole operation and each zero-based refusal.

    Returns
    -------
    tuple
        Identity reached by the complete and all partial attempts.
    """
    _restore(crate, saved)
    names = _order(crate.profile(), unit)
    trial = Trial(unit, names)
    target = crate.path / "target"
    key = trial.check(target, len(names))
    removal.assert_recovered(crate, command, unit, "a whole removal")
    for step in range(len(names)):
        _restore(crate, saved)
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
