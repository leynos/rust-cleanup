"""Witness what removing a profile's units does to what is running from them.

A guard stops Cargo, not the programs Cargo started. These cases record what
happens to such a program when the files below ``deps`` and ``build`` go, and
what the build detector says of a build that waits on held locks. Set
``RUST_CLEANUP_CARGO_WITNESS`` to run them; see the developers' guide.
"""

import typing as typ

import cargo_witness_holding as holding
import cargo_witness_support as support
import pytest
from cargo_witness_profile import held

from rust_cleanup.active_build import ProcActiveBuildDetector

if typ.TYPE_CHECKING:
    import subprocess
    from pathlib import Path

    from rust_cleanup.reclaim import BuildStatus

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(600)]

COMMANDS = {"run": ["run"], "test": ["test", "--test", "t"]}
# The program stops at a gate, then looks at itself and at its library.
_PROGRAM = """
use std::{{env, fs, path::Path, process::Command, thread, time::Duration}};
extern "C" {{ fn dlopen(path: *const u8, mode: i32) -> *const u8; }}
pub fn observe() {{
    let at = "{gates}";
    fs::write(format!("{{at}}/ready-program"), "").unwrap();
    for _ in 0..5000 {{
        if Path::new(&format!("{{at}}/go-program")).exists() {{ break; }}
        thread::sleep(Duration::from_millis(20));
    }}
    let own = env::current_exe().unwrap();
    let again = Command::new(&own).arg("--list").status();
    let library = fs::read_to_string(format!("{{at}}/library")).unwrap() + "\\0";
    let opened = unsafe {{ dlopen(library.as_ptr(), 2) }};
    let seen = [
        ("loaded_library_answers", plug::plug_answer() == 42),
        ("executable_unlinked", own.to_string_lossy().ends_with(" (deleted)")),
        ("starts_itself_again", again.is_ok_and(|status| status.success())),
        ("loads_library_by_path", !opened.is_null()),
    ];
    let lines: String = seen.iter().map(|(k, v)| format!("{{k}}={{v}}\\n")).collect();
    fs::write(format!("{{at}}/seen"), lines).unwrap();
}}
"""
_SOURCES = {
    "plug/Cargo.toml": (
        '[package]\nname = "plug"\nversion = "0.0.0"\nedition = "2021"\n'
        '[lib]\ncrate-type = ["dylib"]\n'
    ),
    "plug/src/lib.rs": '#[no_mangle]\npub extern "C" fn plug_answer() -> u32 { 42 }\n',
    "src/main.rs": (
        "fn main() { if std::env::args().len() == 1 { probe::observe(); } }\n"
    ),
    "tests/t.rs": "#[test]\nfn t() { probe::observe(); }\n",
}
# What a program sees when nothing is removed: the control for every record.
UNTOUCHED = {
    "loaded_library_answers": True,
    "executable_unlinked": False,
    "starts_itself_again": True,
    "loads_library_by_path": True,
    "passes": True,
    "next_build_passes": True,
}


def _with_library(crate: support.Crate, gates: Path) -> None:
    """Make the crate's programs observe themselves through a dynamic library."""
    manifest = crate.path / "Cargo.toml"
    manifest.write_text(
        manifest.read_text("utf-8") + '[dependencies]\nplug = { path = "plug" }\n',
        "utf-8",
    )
    sources = _SOURCES | {"src/lib.rs": _PROGRAM.format(gates=gates)}
    for name, source in sources.items():
        path = crate.path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, "utf-8")


def _remove_units(profile: Path, gates: Path, *, remove: bool) -> int:
    """Name the library to the program and unlink every unit file, or none.

    Returns
    -------
    int
        How many files were unlinked.
    """
    containers = [profile / "deps", profile / "build"]
    built = [path for top in containers for path in top.rglob("*") if path.is_file()]
    libraries = [path for path in built if path.name == "libplug.so"]
    assert libraries, "no library below the unit directories"
    (gates / "library").write_text(str(libraries[0]), "utf-8")
    if not remove:
        return 0
    for path in built:
        path.unlink()
    return len(built)


@support.ROWS
@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("removal", ["removed", "kept"])
def test_a_running_program_when_its_units_are_removed(
    row: dict, command: str, removal: str, tmp_path: Path
) -> None:
    """The program loses what is recorded; with nothing removed it loses nothing."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        _with_library(crate, tmp_path)
        profile = crate.profile()

        def look() -> int:
            """Act while the program waits.

            Returns
            -------
            int
                How many files were unlinked.
            """
            return _remove_units(profile, tmp_path, remove=removal == "removed")

        acted, status, output = holding.at_each_gate(
            crate, COMMANDS[command], tmp_path, look
        )
        assert set(acted) == {"program"}, output
        assert (acted["program"] > 0) is (removal == "removed"), "files removed"
        lines = (tmp_path / "seen").read_text("utf-8").split()
        seen = {key: value == "true" for key, value in (i.split("=") for i in lines)}
        seen["passes"] = status == 0
        seen["next_build_passes"] = crate.finish("test", "--no-run")[0] == 0

    recorded = support.EVERY_ROW["units_removed_under_a_running_program"]
    expected = recorded[command] if removal == "removed" else UNTOUCHED
    assert seen == expected, f"{output}\n{support.advice(row['cargo'])}"


def _while_waiting(
    process: subprocess.Popen[bytes], target: Path
) -> tuple[bool, bytes, BuildStatus]:
    """Ask the detector once a build waits; the caller owns process retirement.

    Returns
    -------
    tuple[bool, bytes, BuildStatus]
        Whether it waited, what it printed, and the verdict.
    """
    waited, output = support.read_until_waiting(process)
    return waited, output, ProcActiveBuildDetector.snapshot().detect(target)


@support.ROWS
def test_the_detector_sees_a_build_that_waits_for_held_locks(row: dict) -> None:
    """A waiting build makes the target active; held locks alone do not."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        crate.cargo("build")
        crate.edit()
        target = crate.path / "target"
        process = None
        try:
            with held(holding.present_locks(crate.profile())):
                alone = ProcActiveBuildDetector.snapshot().detect(target)
                process = crate.start(["build"])
                waited, output, verdict = _while_waiting(process, target)
            output += process.communicate(timeout=support.DEADLINE_SECONDS)[0]
        finally:
            if process is not None:
                support._stop(process)

    assert waited, output
    assert process.returncode == 0, output
    assert alone.name == "FREE", "held locks alone"
    recorded = support.EVERY_ROW["detector_while_a_build_waits"]
    assert verdict.name == recorded, support.advice(row["cargo"])
