"""An attempt keeps a profile a Cargo still writes to with its locks gone.

``cargo clean`` and a second build leave a first ``cargo build``, held in its
build script, with locks on unlinked files: the guard is then acquired. Only
looking at processes can see it, however it was started; for a triple its build
script runs from ``debug``, outside the profile written. Set
``RUST_CLEANUP_CARGO_WITNESS`` to run these; see the developers' guide.
"""

import dataclasses
import time
import typing as typ

import cargo_witness_process as fixture
import cargo_witness_support as support
import pytest
import relisting_support as planning
from attempt_support import Disturbed, attempt
from held_process import held_at_gate, nested

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.config import DEFAULT_CONFIG, RetentionPolicy
from rust_cleanup.group_attempt import Stops
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.run import CleanupRun
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    import subprocess
    from pathlib import Path

    from rust_cleanup.artefact_contracts import ArtefactGroup, GroupDisposition

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(900)]

# Only a hang meets it: a loaded host takes minutes to reach a build script.
_HANG_SECONDS = 600.0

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


class _Build(typ.NamedTuple):
    """How a case builds, and the profile whose group it attempts."""

    way: str
    triple: tuple[str, ...]
    profile: str


def _start(
    crate: support.Crate, build: _Build, elsewhere: Path
) -> subprocess.Popen[bytes]:
    """Start a build of the crate in one of the ways, for a triple if given.

    Returns
    -------
    subprocess.Popen[bytes]
        The Cargo that will lose its locks.
    """
    place, options = _WAYS[build.way]
    manifest = crate.path / "Cargo.toml"
    words = {
        "manifest": manifest,
        "relative": manifest.relative_to(elsewhere, walk_up=True),
        "target": crate.path / "target",
    }
    if place == "crate":
        return crate.start(["build", *build.triple])
    arguments = ["build", "--offline", *build.triple]
    arguments += [option.format_map(words) for option in options]
    fixture.prepare()
    return crate._launch(arguments, elsewhere)


def _group(target: Path, profile: str) -> ArtefactGroup:
    """Plan the target and keep the group of one profile.

    Returns
    -------
    ArtefactGroup
        The first group there.
    """
    found = planning.planned(target, planning.invocation())
    return next(group for group in found if group.profile.as_posix() == profile)


def _build(case: str, host: str) -> _Build:
    """Read a case's name.

    Returns
    -------
    _Build
        For the host's triple if the name ends in ``-cross``.
    """
    way = case.removesuffix("-cross")
    if way == case:
        return _Build(way, (), "debug")
    return _Build(way, ("--target", host), f"{host}/debug")


# The detector does not see a joined manifest path: only the program does.
_CASES = (*_WAYS, "joined-manifest-cross")


@support.ROWS
@pytest.mark.parametrize("case", _CASES)
def test_an_unlocked_cargo_keeps_the_profile(
    row: dict, case: str, tmp_path: Path
) -> None:
    """``INV-unlocked``; once it has gone, the same attempt reaches removal."""
    gate, elsewhere = tmp_path / "gate", tmp_path / "elsewhere"
    elsewhere.mkdir()
    with support.probe_crate(support.require(row["cargo"])) as crate:
        (crate.path / "build.rs").write_text(_BUILD_RS.format(gate=gate), "utf-8")
        build = _build(case, crate.toolchain.host)
        first = _start(crate, build, elsewhere)
        with held_at_gate(first, gate, _HANG_SECONDS):
            nested(crate, "clean")
            nested(crate, "build", *build.triple)
            if build.way == "deleted-directory":
                elsewhere.rmdir()
            target = crate.path / "target"
            reached: list[object] = []
            while_alive = attempt(
                _group(target, build.profile),
                reached,
                Disturbed(
                    detect=lambda path: ProcActiveBuildDetector.snapshot().detect(path)
                ),
            )
            assert not fixture.exited(first), "the first Cargo ended too soon"
        after: list[object] = []
        crate.cargo("build", *build.triple)
        attempt(_group(target, build.profile), after)

    assert while_alive == (Reason.ACTIVE_BUILD, Stops.TARGET), support.advice(
        row["cargo"]
    )
    assert not reached, "removal was reached under a live Cargo"
    assert len(after) == 1, "the control never reached removal"


def _sweep_groups(
    crate: support.Crate, root: Path, opening: ProcActiveBuildDetector
) -> tuple[GroupDisposition, ...]:
    """Replay the actual pre-writer snapshot only for opening classification.

    Returns
    -------
    tuple
        The real sweep's group results under fresh per-attempt inspection.
    """
    snapshots = [opening]

    def inspect() -> ProcActiveBuildDetector:
        """Take a new snapshot on every check after planning.

        Returns
        -------
        ProcActiveBuildDetector
            The opening or a freshly observed detector.
        """
        return snapshots.pop() if snapshots else ProcActiveBuildDetector.snapshot()

    day = 86400
    run = CleanupRun(
        config=dataclasses.replace(DEFAULT_CONFIG, normal=RetentionPolicy(10 * day)),
        now=time.time() + 3 * day,
        dry_run=False,
        prune_groups=True,
        detector_factory=inspect,
        usage_getter=lambda _: 1.0,
        lease_guard=LeaseRegistry(root / "leases"),
        state_store=StateStore(root / "modes.json"),
    )
    result = cleanup_scan_roots((crate.path,), run)
    assert tuple(result) == (1, 0), result
    assert result.group_records, result
    return result.group_records


@support.ROWS
def test_sweep_rechecks_a_writer_after_clean(row: dict, tmp_path: Path) -> None:
    """A fresh detector vetoes a plan despite Cargo losing all lock names."""
    gate = tmp_path / "gate"
    with support.probe_crate(support.require(row["cargo"])) as crate:
        (crate.path / "build.rs").write_text(_BUILD_RS.format(gate=gate), "utf-8")
        opening = ProcActiveBuildDetector.snapshot()
        first = crate.start(["build"])
        with held_at_gate(first, gate, _HANG_SECONDS):
            nested(crate, "clean")
            nested(crate, "build")
            target = crate.path / "target"
            before = set(target.rglob("*"))
            kept = _sweep_groups(crate, tmp_path, opening)
            assert all(r.reason == Reason.ACTIVE_BUILD for r in kept), kept
            assert set(target.rglob("*")) == before, target
            assert not fixture.exited(first), "writer exited before the sweep"
        crate.cargo("build")
        after = _sweep_groups(crate, tmp_path, ProcActiveBuildDetector.snapshot())
        assert any(r.state == "completed" for r in after), after
        crate.cargo("build")
