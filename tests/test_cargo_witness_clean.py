"""Witness late lock files, removers that take no lock, and build directories.

The production guard and remover meet a ``clean`` that takes no lock, as ADR
001 amendment A3 describes.
"""

import contextlib
import os
import shutil
import typing as typ

import cargo_removal_support as removal
import cargo_witness_support as support
import group_removal_support as by_hand
import pytest
from cargo_witness_profile import lock_names, snapshot
from profile_guard_support import held_guard

from rust_cleanup import artefact_vocabulary as vocabulary
from rust_cleanup.artefact_vocabulary import CERTIFIED_LOCKS as LOCKS
from rust_cleanup.group_removal import remove_group

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from rust_cleanup.group_relisting import CheckedGroup

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(300)]
ALL = LOCKS.required | LOCKS.conditional
# Late creation is a race, so the newest row repeats it.
REPEATS = 20


@pytest.mark.parametrize("remover", support.EVERY_ROW["removers_that_wait"])
@support.ROWS
def test_clean_waits_for_no_tested_lock(row: dict, remover: str) -> None:
    """Whether a remover waits for one profile's locks is as recorded."""
    version = row["cargo"]
    with support.probe_crate(support.require(version)) as crate:
        crate.cargo("build", "--release")
        crate.cargo("doc")
        profile = crate.profile("release" if "--release" in remover else "debug")
        # ``--doc`` removes the documentation; the rest remove profile files.
        removed_from = crate.path / "target/doc" if "--doc" in remover else profile
        before = snapshot(removed_from)
        assert before, "nothing for the remover to remove"

        seen = support.witness(
            crate, remover.split(), profile, [profile / name for name in ALL]
        )
        left = snapshot(removed_from) if removed_from.exists() else {}

    assert set(before) - set(left), f"{remover} removed nothing: {seen.output}"
    expected = support.EVERY_ROW["removers_that_wait"][remover]
    assert seen.waited is expected, f"{support.advice(version)} {seen.output}"
    assert seen.returncode == 0, seen.output


@pytest.mark.parametrize(
    "command", support.EVERY_ROW["late_conditional_lock"]["commands"]
)
@support.ROWS
def test_lock_created_late_cannot_let_a_writer_in(row: dict, command: str) -> None:
    """From a check-only profile, the required locks still keep writers out."""
    version = row["cargo"]
    toolchain = support.require(version)
    late = support.EVERY_ROW["late_conditional_lock"]
    conditional = next(iter(LOCKS.conditional))
    for _ in range(REPEATS if row == support.rows()[-1] else 1):
        with support.probe_crate(toolchain) as crate:
            crate.cargo("check")
            profile = crate.profile()
            assert not (profile / conditional).exists(), "check created it"

            seen = support.witness(
                crate, [command], profile, [profile / name for name in LOCKS.required]
            )
            appeared = (profile / conditional).exists()

        assert seen.waited, seen.output
        assert not seen.differed_at_wait, seen.output
        assert seen.returncode == 0, seen.output
        assert appeared, f"{command} never created {conditional}"
        assert seen.changed, f"{command} did not change the profile"
        found = (conditional in seen.others, seen.others.get(conditional, False))
        recorded = (late["appears_while_waiting"], late["held_while_waiting"])
        assert found == recorded, support.advice(version)


@support.ROWS
def test_a_separate_build_directory_is_unsupported(row: dict) -> None:
    """Neither directory's profile presents the required set."""
    version = row["cargo"]
    recorded = support.EVERY_ROW["separate_build_dir"]
    places = (("target", "target_profile"), ("build", "build_profile"))

    with support.probe_crate(support.require(version), "build") as crate:
        crate.cargo("build")
        for directory, key in places:
            present = frozenset(lock_names(crate.path / directory / "debug"))
            assert present == set(recorded[key]), support.advice(version)
            assert vocabulary.lock_file_shortfall(present, LOCKS), directory


def _uplifted_from_here(profile: Path) -> bool:
    """Report whether the uplifted binary is one of this profile's unit files.

    Returns
    -------
    bool
        ``True`` when a unit here holds the same inode.
    """
    units = [*profile.glob("deps/probe-*"), *profile.glob("build/probe/*/out/probe")]
    return any(path.samefile(profile / "probe") for path in units)


@support.ROWS
def test_a_kept_build_lock_passes_the_name_check(row: dict) -> None:
    """Moving to a separate build directory leaves the old lock files.

    The names then say the set is complete. Where Cargo put the uplifted binary
    together differs, which is a signal other than names.
    """
    toolchain = support.require(row["cargo"])
    with support.probe_crate(toolchain) as crate:
        crate.cargo("build")
        profile = crate.profile()
        assert _uplifted_from_here(profile), "the control failed"
        moved = support.Crate(crate.path, toolchain, "build")
        moved.edit()

        moved.cargo("build")

        names = frozenset(lock_names(profile))
        assert vocabulary.lock_file_shortfall(names, LOCKS) is None, names
        assert not _uplifted_from_here(profile), "the signal did not change"


def _library(profile: Path) -> removal.Unit:
    """Find the crate's library unit: an edit rewrites its output.

    Returns
    -------
    cargo_removal_support.Unit
        The unit, whose files are those there now.
    """
    return next(u for u in removal.units(profile) if u.kind == "lib")


def _names(profile: Path, unit: removal.Unit) -> list[str]:
    """Name a unit's files.

    Returns
    -------
    list[str]
        Paths relative to the profile.
    """
    return [str(path.relative_to(profile)) for path in unit.members]


@contextlib.contextmanager
def _held_probe_unit(
    row: dict,
) -> cabc.Generator[tuple[support.Crate, Path, CheckedGroup]]:
    """Build a crate and hold the guard over its listed library unit.

    Yields
    ------
    tuple[support.Crate, Path, CheckedGroup]
        The crate, its profile, and the unit as listed.
    """
    with support.probe_crate(support.require(row["cargo"])) as crate:
        crate.cargo("build")
        profile = crate.profile()
        with held_guard(profile.parent) as held:
            yield crate, profile, removal.checked(held, profile, _library(profile))


def _assert_nothing_removed(checked: CheckedGroup, profile: Path, built: dict) -> None:
    """Check that stale locks are seen and the new build keeps every file."""
    assert not checked.held.current(), "stale locks passed the check"
    completed: list[PurePosixPath] = []
    reason = remove_group(checked, completed)
    assert (reason, completed) == (
        vocabulary.PreservationReason.REVALIDATION_CHANGED,
        [],
    ), "it removed"
    assert snapshot(profile) == built, "the new build lost files"


@support.ROWS
def test_undisturbed_removal_by_handle(row: dict) -> None:
    """The control: with nothing interfering, the checks pass and it removes."""
    with _held_probe_unit(row) as (_, profile, checked):
        names = _names(profile, _library(profile))
        completed: list[PurePosixPath] = []

        reason = remove_group(checked, completed)

        assert names, "the unit has no files"
        assert reason is None, reason
        assert not any((profile / n).exists() for n in names), "the unit stayed"


@support.ROWS
def test_full_clean_leaves_the_new_build_alone(row: dict) -> None:
    """A recreated profile is another directory, and the check fails."""
    with _held_probe_unit(row) as (crate, profile, checked):
        crate.cargo("clean")
        crate.cargo("build")
        built = snapshot(profile)

        _assert_nothing_removed(checked, profile, built)


@support.ROWS
def test_interrupted_clean_is_caught_by_the_lock_check(row: dict) -> None:
    """The directory survives, so the handle still reaches the new build."""
    with _held_probe_unit(row) as (crate, profile, checked):
        directory = checked.held.directory
        before = by_hand.contents(directory, _names(profile, _library(profile)))
        for name in ALL:
            (profile / name).unlink()
        shutil.rmtree(profile / "incremental", ignore_errors=True)
        crate.edit()
        crate.cargo("build")
        built = snapshot(profile)

        _assert_nothing_removed(checked, profile, built)
        after = by_hand.contents(directory, _names(profile, _library(profile)))
        rewritten = by_hand.written(before, after)
        assert rewritten, "the new build wrote nothing the handle reaches"
        # Without any check the handle deletes the new build's files.
        for name in rewritten:
            os.unlink(name, dir_fd=directory)
        assert not any((profile / n).exists() for n in rewritten), "no hazard"
