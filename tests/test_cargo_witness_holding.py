"""Witness what a profile guard rests on beyond which commands wait.

The modes Cargo holds its locks in and for how long, what the build detector
says while programs run, the host profile under ``--target``, and profiles
whose builds moved to a separate build directory. Set
``RUST_CLEANUP_CARGO_WITNESS`` to run them; see the developers' guide.
"""

import contextlib
import dataclasses
import shutil
import typing as typ

import cargo_witness_holding as holding
import cargo_witness_support as support
import pytest
from cargo_witness_profile import lock_names

from rust_cleanup.active_build import ProcActiveBuildDetector

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(300)]

NAMES = (".cargo-build-lock", ".cargo-lock", ".cargo-artifact-lock")
# The stages each command reaches, and those at which it is still compiling.
STAGES = {
    "check": ("build-script", "rustc"),
    "build": ("build-script", "rustc"),
    "doc": ("build-script", "rustdoc"),
    "test": ("build-script", "rustc", "unit-test", "rustdoc", "doctest"),
    "run": ("build-script", "rustc", "run"),
}
# Commands that write units, for the profiles of a moved build directory.
WRITERS = ("check", "build", "test --no-run")


def _compiling(command: str, stage: str) -> bool:
    """Say whether a command still compiles at a stage.

    Returns
    -------
    bool
        ``rustdoc`` compiles doc tests after ``test`` has released every lock.
    """
    return stage in {"build-script", "rustc"} or (command, stage) == ("doc", "rustdoc")


def _expected_modes(command: str) -> tuple[dict[str, str], dict[str, str]]:
    """Give the lock modes while a command compiles, and once it does not.

    Returns
    -------
    tuple[dict[str, str], dict[str, str]]
        By lock name; ``check`` makes no ``.cargo-artifact-lock``.
    """
    held = dict(support.EVERY_ROW["modes_while_compiling"])
    if command == "check":
        held[".cargo-artifact-lock"] = "absent"
    return held, dict.fromkeys(NAMES, support.EVERY_ROW["locks_while_programs_run"])


@support.ROWS
@pytest.mark.parametrize("command", STAGES)
def test_locks_and_detector_while_cargo_works(
    row: dict, command: str, tmp_path: Path
) -> None:
    """Locks are held as recorded while compiling, and not while programs run."""
    toolchain = support.require(row["cargo"])
    with support.probe_crate(toolchain) as plain:
        crate = holding.gated(plain, tmp_path)
        profile = crate.profile()

        def look() -> tuple[dict[str, str], str]:
            """Read the lock states and ask the production detector.

            Returns
            -------
            tuple[dict[str, str], str]
                Each lock's state and the detector's verdict.
            """
            states = {name: holding.lock_state(profile / name) for name in NAMES}
            verdict = ProcActiveBuildDetector.snapshot().detect(crate.path / "target")
            return states, verdict.name

        seen, status, output = holding.at_each_gate(crate, [command], tmp_path, look)

    assert status == 0, output
    assert set(seen) == set(STAGES[command]), f"stages reached: {sorted(seen)}"
    held, free = _expected_modes(command)
    verdicts = support.EVERY_ROW["detector_while_programs_run"]
    for stage, (states, verdict) in seen.items():
        expected = held if _compiling(command, stage) else free
        assert states == expected, f"{stage}: {support.advice(row['cargo'])}"
        if stage in verdicts:
            assert verdict == verdicts[stage], f"detector at {stage}"


# The compilers that read the library's source under each command.
READERS = {
    "check": {"rustc"},
    "build": {"rustc"},
    "doc": {"rustdoc"},
    "test": {"rustc", "rustdoc"},
    "run": {"rustc"},
}


@support.ROWS
@pytest.mark.parametrize("command", READERS)
def test_locks_while_a_real_compiler_reads(row: dict, command: str) -> None:
    """The same modes hold while ``rustc`` and ``rustdoc`` themselves run."""
    toolchain = support.require(row["cargo"])
    with support.probe_crate(toolchain) as crate:
        fifo = holding.held_by_a_fifo(crate)
        profile = crate.profile()

        def look() -> dict[str, str]:
            """Read the lock states.

            Returns
            -------
            dict[str, str]
                Each lock's state.
            """
            return {name: holding.lock_state(profile / name) for name in NAMES}

        seen, status, output = holding.while_compilers_read(
            crate, [command], fifo, look
        )

    assert status == 0, output
    assert set(seen) == READERS[command], f"readers: {sorted(seen)}"
    held, free = _expected_modes(command)
    for tool, looks in seen.items():
        expected = held if _compiling(command, tool) else free
        advice = support.advice(row["cargo"])
        assert all(states == expected for states in looks), f"{tool}: {looks} {advice}"


def _host_crate(plain: support.Crate) -> None:
    """Add a build script and a procedural macro, which build for the host."""
    manifest = plain.path / "Cargo.toml"
    manifest.write_text(
        manifest.read_text("utf-8") + '[dependencies]\nmac = { path = "mac" }\n',
        "utf-8",
    )
    (plain.path / "mac/src").mkdir(parents=True)
    (plain.path / "mac/Cargo.toml").write_text(
        '[package]\nname = "mac"\nversion = "0.0.0"\nedition = "2021"\n'
        "[lib]\nproc-macro = true\n",
        "utf-8",
    )
    (plain.path / "mac/src/lib.rs").write_text(
        "extern crate proc_macro;\nuse proc_macro::TokenStream;\n"
        "#[proc_macro_attribute]\n"
        "pub fn keep(_: TokenStream, item: TokenStream) -> TokenStream { item }\n",
        "utf-8",
    )
    (plain.path / "build.rs").write_text("fn main() {}\n", "utf-8")
    (plain.path / "src/lib.rs").write_text("#[mac::keep]\npub fn probe() {}\n", "utf-8")


@support.ROWS
@pytest.mark.parametrize("command", WRITERS)
@pytest.mark.parametrize("held", ["host-locks", "nothing"])
def test_host_profile_locks_stop_a_target_build(
    row: dict, command: str, held: str
) -> None:
    """``--target`` waits for the host profile; unheld, it writes there."""
    toolchain = support.require(row["cargo"])
    with support.probe_crate(toolchain) as crate:
        _host_crate(crate)
        arguments = [*command.split(), "--target", toolchain.host]
        crate.cargo(*arguments)
        for name in ("build.rs", "mac/src/lib.rs"):
            with (crate.path / name).open("a", encoding="utf-8") as source:
                source.write("// changed\n")
        profile = crate.profile()
        locks = holding.present_locks(profile) if held == "host-locks" else []

        seen = support.witness(crate, arguments, profile, locks)

    assert seen.returncode == 0, seen.output
    assert seen.changed, "the command had nothing to write for the host"
    assert seen.waited is (held == "host-locks"), seen.output
    if held == "host-locks":
        recorded = support.EVERY_ROW["target_build_waits_for_host_locks"]
        assert command in recorded, "waiting is not recorded for this command"
        assert not seen.differed_at_wait, support.advice(row["cargo"])


@contextlib.contextmanager
def _built(version: str) -> cabc.Generator[tuple[support.Crate, support.Crate]]:
    """Lend a crate built the ordinary way, and the same with a build directory.

    Yields
    ------
    tuple[support.Crate, support.Crate]
        The ordinary crate and the moved one.
    """
    with support.probe_crate(support.require(version)) as crate:
        for command in WRITERS:
            crate.cargo(*command.split())
        yield crate, dataclasses.replace(crate, build_dir="build")


def _run_writers(crate: support.Crate) -> None:
    """Run every writer command once, each with something to write."""
    for command in WRITERS:
        crate.edit()
        crate.cargo(*command.split())


@support.ROWS
@pytest.mark.parametrize("builds", ["moved", "ordinary"])
def test_units_written_after_a_build_directory_move(row: dict, builds: str) -> None:
    """A moved build writes no unit in the old profile; the control does."""
    with _built(row["cargo"]) as (ordinary, moved):
        profile = ordinary.profile()
        before = holding.units(profile)
        assert before, "no unit to leave behind"

        _run_writers(moved if builds == "moved" else ordinary)

        written = holding.units(profile) != before
    recorded = support.EVERY_ROW["moved_build_directory"]
    expected = builds == "ordinary" or recorded["writes_old_units"]
    assert written is expected, support.advice(row["cargo"])


def _remove_entries(container: Path, pattern: str) -> None:
    """Remove only the matched units from one disposable witness container."""
    for entry in container.glob(pattern):
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()


@support.ROWS
def test_builds_succeed_with_the_old_units_removed(row: dict) -> None:
    """Both forms build after every unit left in the old profile is gone."""
    with _built(row["cargo"]) as (ordinary, moved):
        _run_writers(moved)
        profile = ordinary.profile()
        for container in (".fingerprint", "deps", "build"):
            # Units go; a per-unit package directory and the containers stay.
            pattern = "*/*" if list(profile.glob("build/*/*/fingerprint")) else "*"
            _remove_entries(profile / container, pattern)
        left = [path for path in profile.glob("deps/*") if path.is_file()]
        assert not left, f"units were not all removed: {left}"

        _run_writers(moved)
        _run_writers(ordinary)
        ordinary.cargo("test")


@support.ROWS
@pytest.mark.parametrize("command", WRITERS)
def test_held_locks_stop_a_writer_whose_build_directory_is_a_former_target(
    row: dict, command: str
) -> None:
    """The old required names are there, and the new writer still waits."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        crate.cargo("build")
        profile = crate.profile()
        former = dataclasses.replace(crate, target_dir="elsewhere")
        alone = []
        for name in sorted(lock_names(profile)):
            former.edit()
            one = support.witness(former, command.split(), profile, [profile / name])
            if one.waited:
                alone.append(name)
        former.edit()

        seen = support.witness(
            former, command.split(), profile, holding.present_locks(profile)
        )

    assert seen.waited, seen.output
    assert not seen.differed_at_wait, support.advice(row["cargo"])
    assert (seen.returncode, seen.changed) == (0, True), seen.output
    recorded = support.EVERY_ROW["moved_build_directory"]["former_target_blocked_by"]
    assert alone == recorded, support.advice(row["cargo"])


@support.ROWS
def test_alternating_builds_each_meet_the_held_set(row: dict) -> None:
    """In turn, each form waits, or writes no unit in the profile."""
    waited = {}
    with _built(row["cargo"]) as (ordinary, moved):
        profile = ordinary.profile()
        for turn, (form, crate) in enumerate(
            [("ordinary", ordinary), ("moved", moved)] * 2
        ):
            for command in WRITERS:
                crate.edit()
                before = holding.units(profile)

                seen = support.witness(
                    crate, command.split(), profile, holding.present_locks(profile)
                )

                assert seen.returncode == 0, seen.output
                wrote = holding.units(profile) != before
                assert seen.waited or not wrote, f"turn {turn}: {form} {command}"
                assert not seen.differed_at_wait, support.advice(row["cargo"])
                waited.setdefault(form, set()).add(seen.waited)

    recorded = support.EVERY_ROW["moved_build_directory"]["waits_for_held_set"]
    expected = {form: {value} for form, value in recorded.items()}
    assert waited == expected, support.advice(row["cargo"])
