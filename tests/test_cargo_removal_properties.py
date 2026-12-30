"""A property of removing one unit whole (``cargo_removal_support``).

Profiles are generated in both layouts, and the files and directories that the
chosen unit owns are noted as they are written. ``remove_whole`` must name
exactly those, leave none of them, and leave everything else.
"""

import dataclasses
import os
import tempfile
from pathlib import Path

import cargo_removal_support as removal
from hypothesis import example, given, settings
from hypothesis import strategies as st
from profile_guard_support import REQUIRED

# Files of a unit, relative to its own build or hash directory.
OUTPUTS = ("build-script-build", "out/gen.rs", "out/nested/deeper/data", "output")


@dataclasses.dataclass(frozen=True, slots=True)
class Shape:
    """One unit: its layout, its outputs, and whether one has a second name.

    Never a fingerprint file: removal refuses a unit whose fingerprint shares
    an inode.
    """

    layout: str
    outputs: tuple[str, ...]
    fingerprints: int
    linked: bool


SHAPES = st.builds(
    Shape,
    layout=st.sampled_from(["legacy", "per-unit"]),
    outputs=st.lists(st.sampled_from(OUTPUTS), unique=True, max_size=4).map(tuple),
    fingerprints=st.integers(1, 3),
    linked=st.booleans(),
)


def _is_linked(shape: Shape) -> bool:
    """Report whether the unit is written with a link group.

    Returns
    -------
    bool
        Only where asked for and there is a file outside the fingerprint.
    """
    return shape.linked and (shape.layout == "legacy" or bool(shape.outputs))


def _write_files(fingerprint: Path, build: Path, files: list[Path]) -> None:
    """Materialize both directories, even for a unit with no build outputs."""
    for directory in (fingerprint, build):
        directory.mkdir(parents=True, exist_ok=True)
    for path in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(path.name, "utf-8")


def _owned_directories(paths: list[Path], roots: list[Path]) -> set[Path]:
    """Collect ancestors that lie within a unit's private directories.

    Returns
    -------
    set[pathlib.Path]
        For example, a legacy output includes its build directory but excludes
        the shared ``build`` parent.
    """
    return {
        parent
        for path in paths
        for parent in path.parents
        if any(parent.is_relative_to(root) for root in roots)
    }


def _write_unit(
    profile: Path, index: int, shape: Shape
) -> tuple[removal.Unit, set[str]]:
    """Write one unit and note what is its own.

    Returns
    -------
    tuple[cargo_removal_support.Unit, set[str]]
        The unit, and the files and directories that are only its, relative to
        the profile.
    """
    digest = f"{index:016x}"
    name = f"pkg-{digest}"
    if shape.layout == "legacy":
        fingerprint, build = profile / ".fingerprint" / name, profile / "build" / name
        files = [profile / "deps" / f"{name}.d", profile / "deps" / f"lib{name}.rlib"]
        roots = [fingerprint, build]
    else:
        build = profile / "build" / "pkg" / digest
        fingerprint, files, roots = build / "fingerprint", [], [build]
    files += [fingerprint / f"lib-pkg{n}" for n in range(shape.fingerprints)]
    files += [build / output for output in shape.outputs]
    _write_files(fingerprint, build, files)
    if _is_linked(shape):
        second = build / "second-name"
        os.link(next(p for p in files if not p.is_relative_to(fingerprint)), second)
        files.append(second)
    # Include private directories even when there are no outputs below them.
    owned = _owned_directories([*files, fingerprint / "x", build / "x"], roots)
    unit = removal.Unit(name, fingerprint, tuple(sorted(files)))
    return unit, {str(path.relative_to(profile)) for path in [*files, *owned]}


def _entries(profile: Path) -> set[str]:
    """List everything below the profile.

    Returns
    -------
    set[str]
        Paths relative to it.
    """
    return {str(path.relative_to(profile)) for path in profile.rglob("*")}


@settings(max_examples=30, database=None)
@given(shapes=st.lists(SHAPES, min_size=1, max_size=3), pick=st.integers(0, 2))
@example(shapes=[Shape("legacy", OUTPUTS, 2, linked=True)] * 2, pick=0)
@example(shapes=[Shape("per-unit", OUTPUTS, 2, linked=True)] * 2, pick=1)
@example(shapes=[Shape("per-unit", (), 1, linked=False)], pick=0)
def test_removing_a_unit_takes_it_whole_and_nothing_else(
    shapes: list[Shape], pick: int
) -> None:
    """The names returned are the unit's own, and only they are gone.

    Parameters
    ----------
    shapes : list[Shape]
        The units of the profile.
    pick : int
        Which of them to remove, counted round.
    """
    with tempfile.TemporaryDirectory() as directory:
        profile = Path(directory).resolve() / "debug"
        (profile / "deps").mkdir(parents=True)
        for name in REQUIRED:
            (profile / name).touch()
        (profile / "deps" / "unrelated").write_text("kept", "utf-8")
        written = [_write_unit(profile, n, shape) for n, shape in enumerate(shapes)]
        unit, own = written[pick % len(written)]
        before = _entries(profile)

        names, linked = removal.remove_whole(profile, unit)

        assert names == own, "not the unit's files and directories"
        assert linked == _is_linked(shapes[pick % len(shapes)]), "link group"
        assert _entries(profile) == before - own, "something stayed or else went"
