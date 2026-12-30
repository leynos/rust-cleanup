"""Control the Cargo witness's assertions on disposable synthetic units."""

import typing as typ
from unittest import mock

import cargo_removal_support as removal
import pytest
import relisting_support as planning
import test_cargo_witness_attempt as witness
from attempt_support import ORDER

from rust_cleanup.reclaim import BuildStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.artefact_vocabulary import GroupLayout


@pytest.mark.parametrize("layout", list(ORDER))
def test_passing_command_still_needs_required_files(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """A zero return cannot replace a missing unit in a custom profile."""
    planning.write_unit(tmp_path, layout, "custom")
    (unit,) = removal.units(tmp_path / "custom")
    crate = mock.Mock()
    removal.assert_recovered(crate, removal.BUILD, unit, "intact")
    for path in unit.members:
        path.unlink()
    unit.fingerprint.rmdir()
    with pytest.raises(AssertionError, match="missing required"):
        removal.assert_recovered(crate, removal.BUILD, unit, "missing")
    planning.write_unit(tmp_path, layout, "custom")
    removal.assert_recovered(crate, removal.BUILD, unit, "restored")
    assert crate.cargo.call_count == 3, "missed rebuild"


@pytest.mark.parametrize("layout", list(ORDER))
def test_every_operation_is_reached(tmp_path: Path, layout: GroupLayout) -> None:
    """Check the witness itself against the independent handwritten sequence."""
    target = tmp_path / "target"
    names = ORDER[layout]
    for step in range(len(names) + 1):
        planning.write_unit(target, layout)
        (unit,) = removal.units(target / "debug")
        order = witness._order(target / "debug", unit)
        assert tuple(map(str, order)) == names, "different removal order"
        files = len(unit.members)
        operations = ["unlink"] * files + ["rmdir"] * (len(names) - files)
        with mock.patch.object(witness, "_inspected", return_value=BuildStatus.FREE):
            key = witness.Trial(unit, order, operations).check(target, step)
        assert key == (planning.DEBUG, layout, planning.HASH), "wrong unit"
