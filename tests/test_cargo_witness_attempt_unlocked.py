"""An attempt keeps a profile a Cargo still writes to with its locks gone.

``cargo clean`` and a second build leave a first ``cargo build``, held in its
build script, with locks on unlinked files: the guard is then acquired. Only
looking at processes can see it, however it was started. Set
``RUST_CLEANUP_CARGO_WITNESS`` to run these; see the developers' guide.
"""

import subprocess  # ruff: ignore[suspicious-subprocess-import] - starts the resolved cargo.
import time
import typing as typ

import cargo_witness_support as support
import pytest
import relisting_support as planning
from attempt_support import Disturbed, attempt

from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason

if typ.TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(600)]

# The first build script to run waits for the gate; later ones pass it.
_BUILD_RS = """fn main() {{
    if std::fs::File::create_new("{gate}.in").is_ok() {{
        while !std::path::Path::new("{gate}").exists() {{
            std::thread::sleep(std::time::Duration::from_millis(20));
        }}
    }}
}}
"""
# Where the first Cargo starts, and how it is told which project to build.
_WAYS = {
    "in-the-project": ("crate", ()),
    "deleted-directory": ("elsewhere", ("--manifest-path", "{manifest}")),
    "absolute-manifest": ("elsewhere", ("--manifest-path", "{manifest}")),
    "joined-manifest": ("elsewhere", ("--manifest-path={manifest}",)),
    "relative-manifest": ("elsewhere", ("--manifest-path", "{relative}")),
    "target-dir": (
        "elsewhere",
        ("--manifest-path={manifest}", "--target-dir={target}"),
    ),
}


def _start(crate: support.Crate, way: str, elsewhere: Path) -> subprocess.Popen[bytes]:
    """Start a build of the crate in one of the ways.

    Returns
    -------
    subprocess.Popen[bytes]
        The Cargo that will lose its locks.
    """
    place, options = _WAYS[way]
    manifest = crate.path / "Cargo.toml"
    words = {
        "manifest": manifest,
        "relative": manifest.relative_to(elsewhere, walk_up=True),
        "target": crate.path / "target",
    }
    if place == "crate":
        return crate.start(["build"])
    arguments = [str(crate.toolchain.cargo), "build", "--offline"]
    arguments += [option.format_map(words) for option in options]
    return subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - resolved cargo, no shell.
        arguments,
        cwd=elsewhere,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


@support.ROWS
@pytest.mark.parametrize("way", _WAYS)
def test_an_unlocked_cargo_keeps_the_profile(
    row: dict, way: str, tmp_path: Path
) -> None:
    """``INV-unlocked``; once it has gone, the same attempt reaches removal."""
    gate, elsewhere = tmp_path / "gate", tmp_path / "elsewhere"
    elsewhere.mkdir()
    with support.probe_crate(support.require(row["cargo"])) as crate:
        (crate.path / "build.rs").write_text(_BUILD_RS.format(gate=gate), "utf-8")
        first = _start(crate, way, elsewhere)
        try:
            end = time.monotonic() + support.DEADLINE_SECONDS
            while not gate.with_name("gate.in").exists():
                assert first.poll() is None, "the first Cargo ended before its gate"
                assert time.monotonic() < end, "no gate"
                time.sleep(0.02)
            crate.cargo("clean")
            crate.cargo("build")
            if way == "deleted-directory":
                elsewhere.rmdir()
            target = crate.path / "target"
            group = planning.planned(target, planning.invocation())[0]
            reached: list[object] = []
            while_alive = attempt(
                group,
                reached,
                Disturbed(
                    detect=lambda path: ProcActiveBuildDetector.snapshot().detect(path)
                ),
            )
            assert first.poll() is None, "the first Cargo ended too soon"
        finally:
            gate.touch()
            first.wait(timeout=support.DEADLINE_SECONDS)
        after: list[object] = []
        crate.cargo("build")
        group = planning.planned(target, planning.invocation())[0]
        attempt(group, after)

    assert while_alive[0] is Reason.ACTIVE_BUILD, support.advice(row["cargo"])
    assert not reached, "removal was reached under a live Cargo"
    assert len(after) == 1, "the control never reached removal"
