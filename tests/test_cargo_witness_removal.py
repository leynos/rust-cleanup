"""Witness which unit kinds Cargo recovers after losing any one file.

A kind is eligible for partial removal only if, with any one of its files
missing, the next command restores it or succeeds without it.
"""

import collections
import contextlib
import os
import re
import typing as typ

import artefact_trees as trees
import cargo_removal_support as removal
import cargo_witness_support as support
import pytest
from profile_guard_support import held_guard

from rust_cleanup import artefact_kinds as kinds
from rust_cleanup.group_removal import remove_group

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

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
    # Every claimed kind must be here before a loop over them can prove anything.
    built = support.EVERY_ROW["partial_removal"]["kinds_built"][command[0]]
    kinds = {unit.kind for unit in found}
    assert kinds == set(built), f"{command[0]} built {kinds}"
    return found


def _eligible(row: dict, found: list) -> list:
    """Leave out the preserved kinds, and refuse a kind nobody classified.

    Returns
    -------
    list
        The units partial cleanup may remove.
    """
    recorded = support.EVERY_ROW["partial_removal"]
    kept = [unit for unit in found if unit.kind not in recorded["preserved_kinds"]]
    unknown = [u.name for u in kept if u.kind not in recorded["eligible_kinds"]]
    assert not unknown, support.advice(row["cargo"])
    assert kept, "no eligible unit: every loop over them would pass empty"
    return kept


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
        for unit in _eligible(row, found):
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
        saved = removal.save(crate)
        covered = set()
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
            covered.add(unit.kind)

    built = set(recorded["kinds_built"]["build"]) - set(recorded["preserved_kinds"])
    # A legacy example's binary lies in ``examples/``, which is preserved.
    built -= {"example"} if row["layout"] == "legacy" else set()
    assert covered == built, "a kind had no output to lose"


@COMMANDS
@support.ROWS
def test_the_protocol_removes_every_eligible_unit_completely(
    row: dict, command: tuple[str, ...]
) -> None:
    """Every file and directory of the unit goes, and Cargo recovers."""
    linked = False
    with support.probe_crate(support.require(row["cargo"])) as crate:
        found = _workspace(row, crate, command)
        profile = crate.profile()
        for unit in _eligible(row, found):
            names, held_links = removal.remove_whole(profile, unit)
            linked |= held_links

            assert names, unit.kind
            assert not [n for n in names if (profile / n).exists()], unit.kind
            assert removal.builds(crate, command), unit.kind

    # The legacy build script unit holds a hard-linked pair: keep it covered.
    if row["layout"] == "legacy" and command == removal.BUILD:
        assert linked, "no unit held a link group"


# The class of every unit of the workspace, by package, whatever the layout.
_TARGETS = (
    "bin build-script example lib run-build-script test-bench test-bin "
    "test-integration-test test-lib"
)
_BUILT = {
    "probe": _TARGETS,
    "macros": "lib",
    "shared": "lib test-lib",
    "fixed": "lib test-lib",
}
NAMED = {
    "build": _BUILT,
    "check": _BUILT,
    "doc": {
        "probe": "build-script doc-lib run-build-script",
        "macros": "doc-lib lib",
        "shared": "doc-lib",
        "fixed": "doc-lib",
    },
}


def _assert_recorded_kinds(found: list[removal.Unit], command: str) -> None:
    """Check the complete per-package kind list before filtering any units."""
    classed = collections.defaultdict(list)
    for unit in found:
        files = list(unit.fingerprint.iterdir())
        # A second name of one would keep its group for ever.
        assert {path.stat().st_nlink for path in files} == {1}, unit.name
        package = unit.name.rsplit("-", 1)[0]
        classed[package].append(kinds.kind_of([path.name for path in files]))
    named = {name: " ".join(sorted(of)) for name, of in classed.items()}
    assert named == NAMED[command], named


@COMMANDS
@support.ROWS
def test_real_units_are_classed_as_recorded(
    row: dict, command: tuple[str, ...]
) -> None:
    """The production inventory takes the eligible units with output, only."""
    recorded = support.EVERY_ROW["partial_removal"]
    assert set(recorded["eligible_kinds"]) == kinds.ELIGIBLE_KINDS, "kinds differ"
    with support.probe_crate(support.require(row["cargo"])) as crate:
        found = _workspace(row, crate, command)
        _assert_recorded_kinds(found, command[0])
        expected = {
            unit.name.rsplit("-", 1)[1]
            for unit in _eligible(row, found)
            if any(unit.fingerprint not in path.parents for path in unit.members)
        }

        assembled = trees.ten_days_on(crate.path / "target")

        kept = assembled.preserved_groups
        assert {group.hash for group in assembled.groups} == expected, kept


class _StoppedError(Exception):
    """Raised to stop the remover before its next removal."""


def _remove_until(
    profile: Path, unit: removal.Unit, files: int, directories: int
) -> None:
    """Remove a unit with the production remover, stopping it part way.

    It may unlink ``files`` members and remove ``directories`` directories.
    """
    left = {"unlink": files, "rmdir": directories}

    def stopping(name: str) -> cabc.Callable[..., None]:
        """Wrap one way of removing.

        Returns
        -------
        collections.abc.Callable[..., None]
            It raises once its count is used up.
        """
        real = getattr(os, name)

        def act(*args: str, **named: int) -> None:
            """Remove, unless that would be one too many.

            Raises
            ------
            _StoppedError
                Once the count is used up.
            """
            if not left[name]:
                raise _StoppedError
            real(*args, **named)
            left[name] -= 1

        return act

    with held_guard(profile.parent) as held, pytest.MonkeyPatch.context() as patch:
        found = removal.checked(held, profile, unit)
        for name in left:
            patch.setattr(os, name, stopping(name))
        with contextlib.suppress(_StoppedError):
            remove_group(found, [])


def _gone(profile: Path, names: list[str]) -> int:
    """Count the names no longer there.

    Returns
    -------
    int
        The count.
    """
    return sum(not (profile / name).exists() for name in names)


def _assert_recovered(
    crate: support.Crate, command: tuple[str, ...], unit: removal.Unit, after: str
) -> None:
    """Require a passing build, and nothing missing beyond what is recorded."""
    assert removal.builds(crate, command), f"{unit.kind} after {after}"
    lost = {removal.pattern(m, unit) for m in unit.members if not m.is_file()}
    recorded = support.EVERY_ROW["partial_removal"]["absent_after_a_passing_build"]
    assert lost <= set(recorded), f"{unit.kind} after {after}: {lost - set(recorded)}"


@COMMANDS
@support.ROWS
def test_every_prefix_the_protocol_leaves_is_recovered(
    row: dict, command: tuple[str, ...]
) -> None:
    """Stopped after any removal, in its own order, an ordinary build recovers."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        found = _workspace(row, crate, command)
        profile = crate.profile()
        saved = removal.save(crate)
        for unit in _eligible(row, found):
            names = [str(path.relative_to(profile)) for path in unit.members]
            for count in range(1, len(names) + 1):
                removal.restore(crate, saved)
                _remove_until(profile, unit, count, 0)

                assert _gone(profile, names) == count, "not that prefix"
                _assert_recovered(crate, command, unit, f"{count} files")

            # A removal can also stop between two of the emptied directories.
            gone, emptied = 0, 1
            while gone < emptied:
                gone += 1
                removal.restore(crate, saved)
                directories = removal.own_directories(profile, unit)
                assert directories, f"{unit.kind} has no directory to remove"
                emptied = len(directories)
                _remove_until(profile, unit, len(names), gone)

                left = [path for path in directories if path.is_dir()]
                assert left == directories[gone:], "not the witnessed order"
                _assert_recovered(crate, command, unit, f"{gone} directories")


def _build_status(crate: support.Crate) -> tuple[tuple[int, bool], str]:
    """Build to the end, without waiting for a lock.

    Returns
    -------
    tuple[tuple[int, bool], str]
        Cargo's exit status and whether it could not get the generated file, and
        its output. Compilers up to 1.98 say "couldn't read", later ones
        "couldn't find file".
    """
    status, output = crate.finish(*removal.BUILD)
    wording = r"couldn't (?:read|find file) `[^`\n]*/out/gen\.rs`"
    return (status, bool(re.search(wording, output))), output


@support.ROWS
def test_a_build_script_run_unit_does_not_recover(row: dict) -> None:
    """With a generated file lost, every later build fails for want of it.

    A Cargo that fixes this fails here, and the matrix records the drift.
    """
    with support.probe_crate(support.require(row["cargo"])) as crate:
        found = _workspace(row, crate, removal.BUILD)
        run = next(unit for unit in found if unit.kind == "run-build-script")
        generated = next(crate.profile().glob("build/**/out/gen.rs"))
        assert run.name.startswith("probe-"), run.name
        library = crate.path / "src/lib.rs"
        source = library.read_text("utf-8")

        # The control: another failure must not count as this one.
        library.write_text(source + "fn (", "utf-8")
        (status, for_want), output = _build_status(crate)
        assert status, f"the control did not fail: {output}"
        assert not for_want, f"a syntax error satisfied the witness: {output}"
        library.write_text(source, "utf-8")

        generated.unlink()

        seen, output = _build_status(crate)
        assert seen == (101, True), f"not for want of the file: {output}"
        library.touch()
        seen, output = _build_status(crate)
        assert seen == (101, True), f"not so after an edit: {output}"
        assert not generated.exists(), "the script was rerun"
