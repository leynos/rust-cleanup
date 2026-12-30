"""Properties of the run-unit share of a target (``baseline_share``).

Each tree is generated from a list of units. The expected share comes from
that list: the test notes every file it writes and whether it lies in a run
unit, and never asks the code under test what the tree holds.
"""

import dataclasses
import tempfile
from pathlib import Path

import baseline_share
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

# A target's own profile, and two targets nested in it.
PROFILES = ("debug", "llvm-cov-target/debug", "lint/target/release")
SIZES = st.integers(0, 64)


@dataclasses.dataclass(frozen=True, slots=True)
class Unit:
    """One unit of the generated target.

    A legacy unit named ``a`` without a hash shares ``build/a`` with the
    per-unit package ``a``, so their files must still count once.
    """

    layout: str
    profile: str
    name: str
    runs: bool
    # Each generated output's size, and whether it has a run marker's name.
    outputs: tuple[tuple[int, bool], ...]
    # A link to a large file elsewhere, also in a marker's place when not run.
    links: bool = False
    # The unit's build directory is itself a link leading out of the target.
    linked_root: bool = False


UNITS = st.builds(
    Unit,
    layout=st.sampled_from(["legacy", "per-unit"]),
    profile=st.sampled_from(PROFILES),
    name=st.sampled_from(["a", "b"]),
    runs=st.booleans(),
    outputs=st.lists(st.tuples(SIZES, st.booleans()), max_size=3).map(tuple),
    links=st.booleans(),
    linked_root=st.booleans(),
)


@dataclasses.dataclass(slots=True)
class Written:
    """What the test put in the target, counted by its own rules."""

    files: dict[Path, int] = dataclasses.field(default_factory=dict)
    held: set[Path] = dataclasses.field(default_factory=set)

    def write(self, path: Path, size: int) -> None:
        """Write a file and note it, unless its directory leads elsewhere."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
        if path.resolve() == path:
            self.files[path] = size

    def write_outputs(self, build: Path, index: int, unit: Unit) -> None:
        """Write generated files, including decoys like ``run-build-script-0-1``."""
        for number, (size, named_as_marker) in enumerate(unit.outputs):
            prefix = "run-build-script-" if named_as_marker else "gen-"
            self.write(build / "out" / f"{prefix}{index}-{number}", size)

    def share(self) -> float:
        """Work out the share from the directories run units were given.

        Returns
        -------
        float
            The bytes under a run unit over all bytes, or zero with none.
        """
        held = sum(
            size
            for path, size in self.files.items()
            if any(path.is_relative_to(root) for root in self.held)
        )
        total = sum(self.files.values())
        return held / total if total else 0.0


def _directories(target: Path, index: int, unit: Unit) -> tuple[Path, Path]:
    """Name a unit's fingerprint and build directories.

    Returns
    -------
    tuple[pathlib.Path, pathlib.Path]
        Where its marker goes, and where its outputs go.
    """
    profile = target / unit.profile
    digest = f"{index:016x}"
    if unit.layout == "per-unit":
        build = profile / "build" / unit.name / digest
        return build / "fingerprint", build
    # Only the unit that shares ``build/a`` goes without a hash.
    name = unit.name if unit.name == "a" else f"{unit.name}-{digest}"
    return profile / ".fingerprint" / name, profile / "build" / name


def _link_build(root: Path, index: int, unit: Unit, build: Path) -> bool:
    """Redirect a private build directory when requested.

    Returns
    -------
    bool
        False for the shared legacy ``build/a``, even if a link was requested.
    """
    shared = unit.layout == "legacy" and unit.name == "a"
    if shared or not unit.linked_root:
        return False
    elsewhere = root / f"elsewhere-{index}"
    elsewhere.mkdir()
    build.parent.mkdir(parents=True, exist_ok=True)
    build.symlink_to(elsewhere)
    return True


def _write_unit(root: Path, index: int, unit: Unit, written: Written) -> None:
    """Write one unit below ``root/target``."""
    fingerprint, build = _directories(root / "target", index, unit)
    linked = _link_build(root, index, unit, build)
    marker = "run-build-script-build-script-build" if unit.runs else "lib-a"
    written.write(fingerprint / marker, 10)
    written.write_outputs(build, index, unit)
    if unit.links:
        (root / "big").write_bytes(b"x" * 1000)
        (build / "out").mkdir(parents=True, exist_ok=True)
        (build / "out" / f"link-{index}").symlink_to(root / "big")
        if not unit.runs:
            (fingerprint / "run-build-script-linked").unlink(missing_ok=True)
            (fingerprint / "run-build-script-linked").symlink_to(root / "big")
    if not unit.runs:
        return
    if not linked:
        written.held.update((fingerprint, build))
    elif unit.layout != "per-unit":
        # A linked build hides the fingerprint only in the per-unit layout.
        written.held.add(fingerprint)


RUN = Unit("legacy", "debug", "b", runs=True, outputs=((30, False),))
PER_UNIT = Unit("per-unit", "debug", "a", runs=True, outputs=((30, False),))
IDLE = Unit("per-unit", "debug", "b", runs=False, outputs=((60, False),))


@settings(max_examples=40, database=None)
@given(units=st.lists(UNITS, max_size=4), stray=st.tuples(SIZES, st.booleans()))
@example(units=[RUN, IDLE], stray=(5, False))
@example(units=[PER_UNIT, IDLE], stray=(5, False))
@example(
    units=[dataclasses.replace(PER_UNIT, profile=PROFILES[1]), IDLE], stray=(5, False)
)
@example(units=[dataclasses.replace(IDLE, outputs=((30, True),)), RUN], stray=(5, True))
# Counting ``build/a`` for the legacy unit and again for the per-unit one inside
# it once gave a share of 1.75.
@example(
    units=[PER_UNIT, dataclasses.replace(RUN, name="a", outputs=())], stray=(0, False)
)
@example(
    units=[dataclasses.replace(RUN, linked_root=True, links=True), IDLE],
    stray=(5, False),
)
def test_the_share_is_that_of_the_run_units(
    units: list[Unit], stray: tuple[int, bool]
) -> None:
    """The share is within bounds, counts each file once, and ignores strays.

    Parameters
    ----------
    units : list[Unit]
        The units of the generated target.
    stray : tuple[int, bool]
        The size of a file added outside every unit, and whether it has a run
        marker's name.
    """
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        (root / "target").mkdir()
        written = Written()
        for index, unit in enumerate(units):
            _write_unit(root, index, unit, written)

        share = baseline_share.build_script_share(root / "target")

        assert 0.0 <= share <= 1.0, "out of bounds"
        assert share == pytest.approx(written.share()), "not the run units' share"

        size, named_as_marker = stray
        name = "run-build-script-stray" if named_as_marker else "stray"
        written.write(root / "target/debug/deps" / name, size)

        after = baseline_share.build_script_share(root / "target")

        assert after == pytest.approx(written.share()), "a stray moved more than total"
