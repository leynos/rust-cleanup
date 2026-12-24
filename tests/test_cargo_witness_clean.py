"""Witness late lock files, removers that take no lock, and build directories.

The second half demonstrates the rule of ADR 001 amendment A3 with a harness:
it is not the cleaner's guard, which roadmap 3.1.1 builds.
"""

import contextlib
import os
import shutil
import typing as typ

import cargo_witness_support as support
import pytest
from cargo_witness_profile import held, lock_names, snapshot

from rust_cleanup import artefact_vocabulary as vocabulary
from rust_cleanup.artefact_vocabulary import CERTIFIED_LOCKS as LOCKS

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(300)]
ALL = LOCKS.required | LOCKS.conditional
# Late creation is a race, so the newest row repeats it.
REPEATS = 20


@pytest.mark.parametrize("remover", support.EVERY_ROW["removers_that_wait"])
@support.ROWS
def test_clean_takes_no_lock(row: dict, remover: str) -> None:
    """Whether a remover waits for the held locks is as recorded."""
    version = row["cargo"]
    with support.probe_crate(support.require(version)) as crate:
        crate.cargo("build", "--release")
        crate.cargo("doc")
        profile = crate.profile("release" if "--release" in remover else "debug")
        seen = support.witness(
            crate, remover.split(), profile, [profile / name for name in ALL]
        )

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

        assert seen.waited, seen.output
        assert not seen.changed_while_held, seen.output
        assert seen.returncode == 0, seen.output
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


def _remove_contents(directory: int) -> None:
    """Empty a directory, naming every entry relative to its handle."""
    with os.scandir(directory) as entries:
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                shutil.rmtree(entry.name, dir_fd=directory)
            else:
                os.unlink(entry.name, dir_fd=directory)


@contextlib.contextmanager
def _held_unit(
    profile: Path,
) -> cabc.Generator[tuple[cabc.Callable[[], bool], int]]:
    """Open a profile and one unit of it by handle, holding the profile's locks.

    Yields
    ------
    tuple[cabc.Callable[[], bool], int]
        A check that every held lock is still the file at its name, and the
        unit's directory handle.
    """
    # One unit of either layout.
    unit = min([*profile.glob(".fingerprint/probe-*"), *profile.glob("build/probe/*")])
    descriptors = [os.open(profile, os.O_DIRECTORY | os.O_NOFOLLOW)]
    root = descriptors[0]
    try:
        unit_handle = os.open(
            unit.relative_to(profile), os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root
        )
        descriptors.append(unit_handle)
        with held([profile / name for name in sorted(ALL)]):
            locks = {name: (profile / name).stat().st_ino for name in ALL}

            # A held lock is current while its name still leads to its inode.
            yield (
                (
                    lambda: (
                        locks.items()
                        <= {
                            entry.name: entry.inode() for entry in os.scandir(root)
                        }.items()
                    )
                ),
                unit_handle,
            )
    finally:
        for descriptor in descriptors:
            os.close(descriptor)


@support.ROWS
def test_undisturbed_removal_by_handle(row: dict) -> None:
    """The control: with nothing interfering, the check passes and it removes."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        crate.cargo("build")
        with _held_unit(crate.profile()) as (current, unit):
            assert current(), "the held locks are not at their names"
            _remove_contents(unit)
            with os.scandir(unit) as left:
                assert not list(left), "the unit was not removed"


@support.ROWS
def test_full_clean_leaves_the_new_build_alone(row: dict) -> None:
    """A recreated profile is another directory, and the check fails."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        crate.cargo("build")
        profile = crate.profile()
        with _held_unit(profile) as (current, unit):
            crate.cargo("clean")
            crate.cargo("build")
            built = snapshot(profile)

            assert not current(), "stale locks passed the check"
            _remove_contents(unit)
            assert snapshot(profile) == built, "the new build lost files"


@support.ROWS
def test_interrupted_clean_is_caught_by_the_lock_check(row: dict) -> None:
    """The directory survives, so only the lock check protects the new build."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        crate.cargo("build")
        profile = crate.profile()
        with _held_unit(profile) as (current, unit):
            for name in ALL:
                (profile / name).unlink()
            shutil.rmtree(profile / "incremental", ignore_errors=True)
            crate.edit()
            crate.cargo("build")
            built = snapshot(profile)

            assert not current(), "stale locks passed the check"
            assert snapshot(profile) == built, "the check removed something"
            # Without the check the handle still reaches the new build's files.
            _remove_contents(unit)
            assert snapshot(profile) != built, "the hazard did not arise"


@pytest.mark.parametrize("suffixes", [(".rlib",), (".rlib", ".rmeta", ".d")])
@support.ROWS
def test_cargo_restores_outputs_removed_before_their_fingerprint(
    row: dict, suffixes: tuple[str, ...]
) -> None:
    """A removal that stops after outputs leaves units Cargo builds again."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        crate.cargo("build")
        removed = [
            path
            for outputs in ("deps/*probe-*", "build/probe/*/out/*probe-*")
            for path in crate.profile().glob(outputs)
            if path.suffix in suffixes
        ]
        assert {path.suffix for path in removed} == set(suffixes), "no outputs"
        for path in removed:
            path.unlink()

        crate.cargo("build")

        assert all(path.is_file() for path in removed), "outputs not restored"
