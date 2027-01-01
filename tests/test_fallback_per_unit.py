"""The fallback reads Cargo's per-unit layout as strictly as the earlier one.

Cargo keeps each unit's files under ``build/<package>/<hash>``, in
``fingerprint``, ``out`` and ``run`` directories. The trees here are built by
hand in the shape a partial cleanup leaves: the root metadata and the profile
level artefacts gone.
"""

import json
import os
import tempfile
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from cargo_fixture_support import (
    FINGERPRINT_DOCUMENT,
    RUSTC_METADATA_MAGIC,
    write_incremental_session,
)
from ext4_support import requires_git
from fallback_support import accepted, build_candidate, omission_reason
from git_repo_support import init_repository, track
from hypothesis import example, given, settings
from hypothesis import strategies as st

from rust_cleanup import cargo_units
from rust_cleanup.cargo_units import profile_evidence
from rust_cleanup.fallback import decline
from rust_cleanup.fallback_survey import survey
from rust_cleanup.read_notices import DISCARD

if typ.TYPE_CHECKING:
    import collections.abc as cabc

UNIT = "0123456789abcdef"
UNRECOGNIZED = "fallback-unrecognized-unit"


def _unit(profile: Path, package: str = "demo", unit: str = UNIT) -> Path:
    """Create an empty unit directory of one package.

    Returns
    -------
    Path
        The unit directory.
    """
    directory = profile / "build" / package / unit
    directory.mkdir(parents=True)
    return directory


def _rmeta(unit: Path) -> None:
    """Write rustc metadata where a unit keeps its output."""
    (unit / "out").mkdir(exist_ok=True)
    (unit / "out" / "libdemo.rmeta").write_bytes(RUSTC_METADATA_MAGIC + bytes(24))


def _dep_info(unit: Path) -> None:
    """Write a dep-info file where a unit keeps its output."""
    (unit / "out").mkdir(exist_ok=True)
    (unit / "out" / "demo.d").write_text("demo.rmeta: src/lib.rs\n", encoding="utf-8")


def _fingerprint(unit: Path) -> None:
    """Write a unit's fingerprint record."""
    (unit / "fingerprint").mkdir(exist_ok=True)
    record = unit / "fingerprint" / "lib-demo.json"
    record.write_text(json.dumps(FINGERPRINT_DOCUMENT), encoding="utf-8")


def _partial(repository: Path, *, under: str = "") -> tuple[Path, Path]:
    """Build a partly cleaned per-unit ``target`` and return it and a unit.

    Returns
    -------
    tuple[Path, Path]
        The candidate and one of its unit directories.
    """
    candidate = repository / "target"
    profile = candidate / under / "debug"
    unit = _unit(profile)
    _rmeta(unit)
    (unit / "run").mkdir()
    write_incremental_session(profile)
    return candidate, unit


@requires_git
@pytest.mark.parametrize("under", ["", "llvm-cov-target"])
def test_a_partly_cleaned_per_unit_tree_is_recognized(
    tmp_path: Path, under: str
) -> None:
    """Directly under ``target``, and through a nested Cargo target."""
    repository = init_repository(tmp_path / "repo")
    candidate, _ = _partial(repository, under=under)

    assert accepted(repository, candidate), omission_reason(repository, candidate)


@requires_git
@pytest.mark.parametrize(
    "write", [_dep_info, _fingerprint], ids=["dep-info", "fingerprint"]
)
def test_a_profile_holding_only_unit_directories_is_surveyed(
    tmp_path: Path, write: cabc.Callable[[Path], None]
) -> None:
    """Two families can both come from units, with no earlier container."""
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    unit = _unit(candidate / "debug")
    write(unit)
    if write is _dep_info:
        _fingerprint(unit)
    else:
        _rmeta(unit)

    assert accepted(repository, candidate), omission_reason(repository, candidate)


@requires_git
def test_two_units_can_supply_one_family_each(tmp_path: Path) -> None:
    """Evidence is gathered across unit directories."""
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    _fingerprint(_unit(candidate / "debug"))
    _rmeta(_unit(candidate / "debug", "helper"))

    assert accepted(repository, candidate), omission_reason(repository, candidate)


@requires_git
def test_a_package_named_like_an_earlier_directory_is_read(tmp_path: Path) -> None:
    """A package name may end in what looks like a hash."""
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    unit = _unit(candidate / "debug", f"demo-{UNIT}")
    _rmeta(unit)
    _fingerprint(unit)

    assert accepted(repository, candidate), omission_reason(repository, candidate)


def test_a_build_directory_over_the_entry_budget_is_not_listed_further(
    tmp_path: Path,
) -> None:
    """Unit directories are listed within the budget the survey has left."""
    profile = tmp_path / "debug"
    for number in range(20):
        _unit(profile, f"package{number}")

    with pytest.raises(OSError, match="budget"):
        profile_evidence(profile, {"build"}, budget=10, notices=DISCARD)


@pytest.mark.parametrize("folder", ["fingerprint", "out"])
def test_a_unit_directory_over_the_entry_budget_is_not_read(
    tmp_path: Path, folder: str
) -> None:
    """A unit's own directories are listed within the budget too."""
    profile = tmp_path / "debug"
    crowded = _unit(profile) / folder
    crowded.mkdir()
    for number in range(20):
        (crowded / f"{number}.d").touch()

    with pytest.raises(OSError, match="budget"):
        profile_evidence(profile, {"build"}, budget=10, notices=DISCARD)


@requires_git
@pytest.mark.parametrize(
    ("relative", "reason"),
    [
        ("notes.txt", UNRECOGNIZED),
        ("out/libdemo.rmeta", "fallback-insufficient-evidence"),
    ],
    ids=["unrelated-file", "output-rustc-did-not-write"],
)
def test_unit_positions_are_read_for_their_content(
    tmp_path: Path, relative: str, reason: str
) -> None:
    """A ``build/<name>/<hash>`` name, or a ``.rmeta`` one, proves nothing."""
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    path = _unit(candidate / "debug") / relative
    path.parent.mkdir(exist_ok=True)
    path.write_text("keep", encoding="utf-8")
    write_incremental_session(candidate / "debug")

    found = omission_reason(repository, candidate)

    assert found == reason, "unvalidated content must not be evidence"


_MISSING_KEYS = {"rustc": 1, "deps": []}


@requires_git
@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (json.dumps(FINGERPRINT_DOCUMENT), None),
        (json.dumps(FINGERPRINT_DOCUMENT)[:-9], "fallback-insufficient-evidence"),
        (json.dumps(_MISSING_KEYS), "fallback-insufficient-evidence"),
        ("", "fallback-insufficient-evidence"),
    ],
    ids=["valid", "truncated", "missing-keys", "empty"],
)
def test_a_unit_fingerprint_counts_by_its_content(
    tmp_path: Path, content: str, reason: str | None
) -> None:
    """Beside one other family, only a real record makes the second."""
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    unit = _unit(candidate / "debug")
    _rmeta(unit)
    (unit / "fingerprint").mkdir()
    record = unit / "fingerprint" / "lib-demo.json"
    record.write_text(content, encoding="utf-8")

    assert omission_reason(repository, candidate) == reason, "judged by presence"


def _link(repository: Path, unit: Path) -> None:
    """Link out of the tree from a unit's output."""
    (unit / "out" / "escape").symlink_to(repository.parent, target_is_directory=True)


def _track(repository: Path, unit: Path) -> None:
    """Commit one file of a unit's output."""
    track(repository, str((unit / "out" / "libdemo.rmeta").relative_to(repository)))


def _seal(_repository: Path, unit: Path) -> None:
    """Make a unit's output unreadable."""
    (unit / "out").chmod(0)


@requires_git
@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_link, "fallback-symlink"),
        (_track, "fallback-tracked-descendant"),
        pytest.param(
            _seal,
            "fallback-unreadable",
            marks=pytest.mark.skipif(os.geteuid() == 0, reason="root reads all"),
        ),
    ],
    ids=["symlink", "tracked", "unreadable"],
)
def test_the_shared_refusals_hold_inside_a_unit(
    tmp_path: Path, change: cabc.Callable[[Path, Path], None], reason: str
) -> None:
    """What declines an earlier-layout tree declines a per-unit one."""
    repository = init_repository(tmp_path / "repo")
    candidate, unit = _partial(repository)
    change(repository, unit)
    try:
        found = omission_reason(repository, candidate)
    finally:
        (unit / "out").chmod(0o700)

    assert found == reason, "the refusal does not reach a unit's output"


@requires_git
@pytest.mark.parametrize(
    "foreign",
    [
        f"debug/build/demo/{UNIT}/notes.txt",
        "debug/build/demo/notes.txt",
        "debug/build/demo/other/notes.txt",
        "debug/build/notes.txt",
        f"debug/build/demo/{'f' * 16}",
    ],
    ids=["in-a-unit", "beside-units", "folder-beside-units", "in-build", "unit-file"],
)
def test_one_foreign_entry_declines_a_per_unit_tree(
    tmp_path: Path, foreign: str
) -> None:
    """A tree that would otherwise qualify is kept."""
    repository = init_repository(tmp_path / "repo")
    candidate, _ = _partial(repository)
    path = candidate / foreign
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("keep", encoding="utf-8")

    assert omission_reason(repository, candidate) == UNRECOGNIZED, (
        "the tree was not refused for its unit entries"
    )


@requires_git
def test_a_manifest_still_declines_a_per_unit_tree(tmp_path: Path) -> None:
    """The existing vetoes come first."""
    repository = init_repository(tmp_path / "repo")
    candidate, unit = _partial(repository)
    (unit / "out" / "Cargo.toml").write_text("[package]\n", encoding="utf-8")

    assert omission_reason(repository, candidate) == "fallback-source-marker", (
        "the manifest did not veto"
    )


@requires_git
def test_earlier_layout_entries_beside_units_are_not_foreign(tmp_path: Path) -> None:
    """A toolchain upgrade leaves both layouts in one ``build`` directory."""
    repository = init_repository(tmp_path / "repo")
    candidate, unit = _partial(repository)
    earlier = unit.parents[1] / f"demo-{UNIT}"
    earlier.mkdir()
    (earlier / "output").write_text("cargo:rerun-if-changed=build.rs", encoding="utf-8")

    assert accepted(repository, candidate), omission_reason(repository, candidate)


@requires_git
def test_an_earlier_layout_tree_keeps_its_odd_build_entries(tmp_path: Path) -> None:
    """With no unit directory, nothing in ``build`` is judged."""
    repository = init_repository(tmp_path / "repo")
    candidate = build_candidate(repository, "fingerprint", "metadata")
    odd = candidate / "debug" / "build" / "odd"
    odd.mkdir(parents=True)
    (odd / "notes.txt").write_text("generated", encoding="utf-8")

    assert accepted(repository, candidate), omission_reason(repository, candidate)


@requires_git
@pytest.mark.parametrize(
    "holder", [f"old-{UNIT}", f"demo/{UNIT}"], ids=["earlier", "unit"]
)
def test_a_build_directory_inside_build_contents_is_not_judged(
    tmp_path: Path, holder: str
) -> None:
    """Whatever a build script writes, however it names it, is not a unit."""
    repository = init_repository(tmp_path / "repo")
    candidate, _ = _partial(repository)
    notes = candidate / "debug" / "build" / holder / "out" / "build" / "tool" / UNIT
    notes.mkdir(parents=True)
    (notes / "notes.txt").write_text("generated", encoding="utf-8")

    assert accepted(repository, candidate), omission_reason(repository, candidate)


_SEGMENTS = st.sampled_from([
    "build",
    "tool",
    "debug",
    "deps",
    "out",
    UNIT,
    f"demo-{UNIT}",
])


@settings(max_examples=40)
@example(path=["build", "tool", UNIT])
@given(path=st.lists(_SEGMENTS, min_size=1, max_size=6))
def test_contents_of_out_never_change_an_earlier_tree_verdict(
    path: list[str],
) -> None:
    """With no unit at a profile's own ``build``, the per-unit reading is moot."""
    with tempfile.TemporaryDirectory() as directory:
        candidate = build_candidate(Path(directory), "fingerprint", "metadata")
        nested = candidate.joinpath("debug", "build", f"old-{UNIT}", "out", *path)
        nested.mkdir(parents=True)
        (nested / "notes.txt").write_text("generated", encoding="utf-8")

        def verdict() -> str | None:
            """Decide as a Git-ignored candidate.

            Returns
            -------
            str | None
                The fallback's token.
            """
            return decline(
                survey(candidate, ownership=lambda _: "ignored", notices=DISCARD)
            )

        judged = verdict()
        with mock.patch.object(
            cargo_units, "_per_unit", return_value=cargo_units.ProfileEvidence()
        ):
            earlier = verdict()

    assert (judged, earlier) == (None, None), "the per-unit reading changed it"
