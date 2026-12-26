"""Witness that Cargo recovers from a production attempt stopped at any step.

Every unit that planning selects is attempted with the production guard, build
inspection, listing and remover, and the attempt's n-th removal is refused, for
every n. An ordinary command must then succeed.
"""

import errno
import typing as typ
from pathlib import PurePosixPath

import cargo_removal_support as removal
import cargo_witness_support as support
import pytest
import relisting_support as planning
from attempt_support import Disturbed, failing
from attempt_support import attempt as _attempt

from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.artefact_contracts import ArtefactGroup, GroupDisposition
    from rust_cleanup.reclaim import BuildStatus

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(600)]
# A step no unit reaches, for an attempt that is let finish.
NEVER = 10**6


def _inspected(target: Path) -> BuildStatus:
    """Ask a fresh inspection of the host's processes.

    Returns
    -------
    BuildStatus
        The verdict.
    """
    return ProcActiveBuildDetector.snapshot().detect(target)


def _planned(crate: support.Crate, unit: removal.Unit) -> ArtefactGroup:
    """Plan the target as it is now and take one unit's group.

    Returns
    -------
    ArtefactGroup
        The group of the unit's hash.
    """
    target = crate.path / "target"
    unit_hash = unit.fingerprint.parent.name
    if unit.fingerprint.name != "fingerprint":
        unit_hash = unit.name.rsplit("-", 1)[1]
    (group,) = (
        found
        for found in planning.planned(target, planning.invocation())
        if found.hash == unit_hash and found.profile == PurePosixPath("debug")
    )
    return group


def _stopped_at(group: ArtefactGroup, step: int) -> GroupDisposition:
    """Attempt a group, refusing its ``step``-th removal.

    Returns
    -------
    GroupDisposition
        The attempt's record.
    """
    records: list[GroupDisposition] = []
    disturbed = Disturbed(detect=_inspected, remove_for_real=True, kept=records.append)
    with pytest.MonkeyPatch.context() as patch:
        failing(patch, step, OSError(errno.EACCES, "refused"), after=False)
        _attempt(group, [], disturbed)
    (record,) = records
    return record


def _recovers(
    crate: support.Crate, command: tuple[str, ...], unit: removal.Unit, after: str
) -> None:
    """Require a passing command, and nothing missing beyond what is recorded."""
    assert removal.builds(crate, command), f"{unit.kind} after {after}"
    lost = {removal.pattern(m, unit) for m in unit.members if not m.is_file()}
    recorded = support.EVERY_ROW["partial_removal"]["absent_after_a_passing_build"]
    assert lost <= set(recorded), f"{unit.kind} after {after}: {lost - set(recorded)}"


@pytest.mark.parametrize(
    "command", removal.COMMANDS, ids=[words[0] for words in removal.COMMANDS]
)
@support.ROWS
def test_an_attempt_stopped_at_any_step_is_recovered(
    row: dict, command: tuple[str, ...]
) -> None:
    """Stopped before each removal in turn, and let finish."""
    recorded = support.EVERY_ROW["partial_removal"]
    with support.probe_crate(support.require(row["cargo"])) as crate:
        removal.write_workspace(crate.path)
        crate.cargo(*command)
        target = crate.path / "target"
        found = removal.units(crate.profile())
        eligible = [
            unit
            for unit in found
            if unit.kind in recorded["eligible_kinds"]
            and any(unit.fingerprint not in path.parents for path in unit.members)
        ]
        assert eligible, "no unit to attempt: every loop would pass empty"
        saved = removal.save(crate)

        for unit in eligible:
            removal.restore(crate, saved)
            whole = _stopped_at(_planned(crate, unit), NEVER)
            names = list(whole.completed_members)
            assert whole.reason is None, f"{unit.kind}: {whole.reason}"
            assert not any(path.is_file() for path in unit.members), unit.kind
            _recovers(crate, command, unit, "a whole removal")

            for step in range(len(names)):
                removal.restore(crate, saved)
                record = _stopped_at(_planned(crate, unit), step)

                assert record.reason is Reason.REMOVAL_FAILED, record.reason
                assert list(record.completed_members) == names[:step], unit.kind
                left = [name for name in names if (target / name).exists()]
                assert left == names[step:], "not that prefix"
                _recovers(crate, command, unit, f"{step} of {len(names)}")
