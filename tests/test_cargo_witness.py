"""Witness which profile locks exclude which Cargo commands.

Each case runs a real, pinned Cargo against a tiny crate. Set
``RUST_CLEANUP_CARGO_WITNESS`` to run them; see the developers' guide.
"""

import contextlib
import operator
import typing as typ

import cargo_witness_support as support
import pytest
from cargo_witness_profile import lock_names

from rust_cleanup import artefact_vocabulary as vocabulary
from rust_cleanup.artefact_vocabulary import CERTIFIED_LOCKS as LOCKS

if typ.TYPE_CHECKING:
    import collections.abc as cabc

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(300)]
NAMES = sorted(LOCKS.required | LOCKS.conditional)
# Without and with ``--target``.
TRIPLES = (False, True)


def _commands(row: dict[str, typ.Any]) -> list[str]:
    """Return the writer commands witnessed for a row.

    Returns
    -------
    list[str]
        The shared commands and the row's own.
    """
    return support.EVERY_ROW["commands"] + row.get("also", [])


def _cases(*variants: object) -> list[object]:
    """Return one parameter per row, command, and variant.

    Returns
    -------
    list[object]
        Parameters identified by version, command, and variant.
    """
    return [
        pytest.param(row, command, variant, id=f"{row['cargo']}-{command}-{variant}")
        for row in support.rows()
        for command in _commands(row)
        for variant in variants
    ]


@contextlib.contextmanager
def _primed(
    version: str, command: str, *, triple: bool = False
) -> cabc.Generator[tuple[support.Crate, list[str], typ.Any]]:
    """Lend a crate whose profile exists and whose source has since changed.

    Yields
    ------
    tuple[support.Crate, list[str], typ.Any]
        The crate, the command's arguments, and the profile it writes.
    """
    toolchain = support.require(version)
    release = ["--release"] if "--release" in command else []
    target = ["--target", toolchain.host] if triple else []
    with support.probe_crate(toolchain) as crate:
        crate.cargo("build", *release, *target)
        crate.edit()
        profile = crate.profile("release" if release else "debug", triple=triple)
        yield crate, command.split() + target, profile


@support.ROWS
def test_layout_and_lock_names(row: dict) -> None:
    """A check creates the required locks only; a build adds the conditional."""
    version = row["cargo"]
    with support.probe_crate(support.require(version)) as crate:
        profile = crate.profile()
        crate.cargo("check")
        after_check = lock_names(profile)
        crate.cargo("build")
        per_unit = any(profile.glob("build/*/*/fingerprint"))
        layout = "legacy" if (profile / ".fingerprint").is_dir() else None
        layout = layout or ("per-unit" if per_unit else "unknown")

        assert after_check == set(support.EVERY_ROW["locks_after_check"]), (
            support.advice(version)
        )
        assert lock_names(profile) == set(support.EVERY_ROW["locks_after_build"]), (
            support.advice(version)
        )
        assert layout == row["layout"], support.advice(version)


@pytest.mark.parametrize(
    "seen", support.uncertified(), ids=operator.itemgetter("cargo")
)
def test_a_cargo_without_the_build_lock_is_unsupported(seen: dict) -> None:
    """Such a profile can never satisfy the certified set."""
    with support.probe_crate(support.require(seen["cargo"])) as crate:
        crate.cargo("build")
        present = lock_names(crate.profile())

    assert present == set(seen["locks"]), "lock names differ"
    assert (
        vocabulary.lock_file_shortfall(frozenset(present), LOCKS)
        is vocabulary.PreservationReason.GUARD_LOCK_MISSING
    ), "the guard would be tried"


@pytest.mark.parametrize(("row", "command", "triple"), _cases(*TRIPLES))
def test_required_locks_exclude_the_command(
    row: dict, command: str, *, triple: bool
) -> None:
    """With the required set held, Cargo waits, the profile as it was."""
    if triple and command in row.get("also", []):
        pytest.skip("the row's own commands are witnessed without --target")
    version = row["cargo"]
    with _primed(version, command, triple=triple) as (crate, arguments, profile):
        seen = support.witness(
            crate, arguments, profile, [profile / name for name in LOCKS.required]
        )

    assert seen.waited, f"{support.advice(version)} {seen.output}"
    assert not seen.differed_at_wait, support.advice(version)
    assert (seen.returncode, seen.changed) == (0, True), seen.output


@pytest.mark.parametrize(("row", "command", "lock"), _cases(*NAMES))
def test_single_lock(row: dict, command: str, lock: str) -> None:
    """Which lock alone blocks which command is as recorded."""
    version = row["cargo"]
    blocks = support.EVERY_ROW["single_lock_blocks"][lock]
    with _primed(version, command) as (crate, arguments, profile):
        seen = support.witness(crate, arguments, profile, [profile / lock])

    expected = blocks == "every command" or command in blocks
    assert seen.waited is expected, f"{support.advice(version)} {seen.output}"
    # A blocked command must find the profile as it was when it reports waiting.
    assert not (expected and seen.differed_at_wait), support.advice(version)
    assert seen.returncode == 0, seen.output


@pytest.mark.parametrize(("row", "command", "held"), _cases("nothing", "unrelated"))
def test_without_a_profile_lock_the_command_writes(
    row: dict, command: str, held: str
) -> None:
    """The control: the same command changes the profile and never waits."""
    with _primed(row["cargo"], command) as (crate, arguments, profile):
        unrelated = profile / "unrelated"
        unrelated.touch()
        seen = support.witness(
            crate, arguments, profile, [unrelated] if held == "unrelated" else []
        )

    assert (seen.waited, seen.returncode) == (False, 0), seen.output
    assert seen.changed, "the command had nothing to write"
