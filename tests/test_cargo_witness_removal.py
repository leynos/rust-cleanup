"""Witness which unit kinds Cargo recovers after losing any one file.

A kind is eligible for partial removal only if, with any one of its files
missing, the next command restores it or succeeds without it.
"""

import cargo_removal_support as removal
import cargo_witness_support as support
import pytest

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(600)]
COMMANDS = pytest.mark.parametrize(
    "command", removal.COMMANDS, ids=[words[0] for words in removal.COMMANDS]
)


def _workspace(row: dict, crate: support.Crate, command: tuple[str, ...]) -> list:
    """Build the workspace and list its units.

    Returns
    -------
    list
        Every unit of the debug profile.
    """
    removal.write_workspace(crate.path)
    crate.cargo(*command)
    found = removal.units(crate.profile())
    assert found, support.advice(row["cargo"])
    return found


@COMMANDS
@support.ROWS
def test_eligible_kinds_recover_from_any_one_lost_file(
    row: dict, command: tuple[str, ...]
) -> None:
    """The command succeeds; what it does not restore is as recorded."""
    recorded = support.EVERY_ROW["partial_removal"]
    with support.probe_crate(support.require(row["cargo"])) as crate:
        found = _workspace(row, crate, command)
        saved = removal.save(crate)
        absent = set()
        for unit in found:
            if unit.kind in recorded["preserved_kinds"]:
                continue
            assert unit.kind in recorded["eligible_kinds"], unit.name
            for member in unit.members:
                removal.restore(crate, saved)
                member.unlink()
                assert removal.builds(crate, command), f"{unit.kind} lost {member}"
                if not member.is_file():
                    absent.add(removal.pattern(member, unit))

    recordable = set(recorded["absent_after_a_passing_build"])
    assert absent <= recordable, support.advice(row["cargo"])


@support.ROWS
def test_eligible_units_recover_with_all_outputs_lost(row: dict) -> None:
    """A removal stopped before the fingerprint leaves units Cargo builds again."""
    recorded = support.EVERY_ROW["partial_removal"]
    with support.probe_crate(support.require(row["cargo"])) as crate:
        found = _workspace(row, crate, removal.BUILD)
        assert {unit.kind for unit in found} == {
            *recorded["eligible_kinds"],
            *recorded["preserved_kinds"],
        } - {"doc-lib"}, "a kind was not built"
        saved = removal.save(crate)
        for unit in found:
            fingerprint = unit.fingerprint
            outputs = [p for p in unit.members if fingerprint not in p.parents]
            if unit.kind in recorded["preserved_kinds"] or not outputs:
                continue
            removal.restore(crate, saved)
            for path in outputs:
                path.unlink()
            assert any(fingerprint.iterdir()), f"{unit.name} lost its fingerprint"

            assert removal.builds(crate), unit.name

            lost = {removal.pattern(p, unit) for p in outputs if not p.is_file()}
            assert lost <= set(recorded["absent_after_a_passing_build"]), unit.name


@support.ROWS
def test_a_build_script_run_unit_does_not_recover(row: dict) -> None:
    """With a generated file lost, every later build fails.

    A Cargo that fixes this fails here, and the matrix records the drift.
    """
    with support.probe_crate(support.require(row["cargo"])) as crate:
        found = _workspace(row, crate, removal.BUILD)
        run = next(unit for unit in found if unit.kind == "run-build-script")
        generated = next(crate.profile().glob("build/**/out/gen.rs"))
        assert run.name.startswith("probe-"), run.name

        generated.unlink()

        assert not removal.builds(crate), "the build recovered"
        (crate.path / "src/lib.rs").touch()
        assert not removal.builds(crate), "the build recovered after an edit"
        assert not generated.exists(), "the script was rerun"
