"""Judging a per-unit ``build`` by shape opens nothing and keeps to one budget.

``test_fallback_per_unit`` covers what units prove. These tests cover what
judging them may cost: no evidence file is opened, and one allowance of listed
entries serves a whole walk, however many profiles it meets.
"""

import contextlib
import os
import pathlib
import typing as typ

import pytest
from fallback_support import per_unit_partial_target
from fault_doubles import raises_oserror

from rust_cleanup import (
    bounded_reads,
    cargo_artefacts,
    cargo_units,
    fallback_survey,
)
from rust_cleanup.cargo_units import Listing, profile_shape
from rust_cleanup.fallback import GIT_IGNORED
from rust_cleanup.read_notices import DISCARD
from rust_cleanup.unit_evidence import profile_evidence

if typ.TYPE_CHECKING:
    from pathlib import Path

UNIT = "0123456789abcdef"
BUDGET = 30
PROFILES = 5


def _fill(profile: Path, packages: int) -> None:
    """Give a profile one unit, with an empty ``out``, for each package."""
    for number in range(packages):
        (profile / "build" / f"package{number}" / UNIT / "out").mkdir(parents=True)


def test_the_shape_is_judged_with_every_open_failing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Names and kinds are enough for it, and not for the evidence.

    ``read_record`` binds its opener when it is defined, so it is refused
    itself. Every other file is opened through ``os.open`` or ``Path.open``.
    """
    profile = per_unit_partial_target(tmp_path) / "debug"
    unit = profile / "build" / "demo" / UNIT
    refused = raises_oserror("opened")
    monkeypatch.setattr(bounded_reads.os, "open", refused)
    monkeypatch.setattr(pathlib.Path, "open", refused)
    monkeypatch.setattr(cargo_artefacts, "read_record", refused)

    shape = profile_shape(profile, {"build"}, Listing(BUDGET))

    assert shape.units == (unit,), "the unit was not found by name"
    assert not shape.unrecognized, "the unit's shape was refused"
    with pytest.raises(OSError, match="opened"):
        profile_evidence(profile, {"build"}, Listing(BUDGET), notices=DISCARD)


def test_profiles_share_one_allowance(tmp_path: Path) -> None:
    """Two that fit alone do not fit together."""
    first, second = tmp_path / "first", tmp_path / "second"
    _fill(first, 4)
    _fill(second, 4)
    for profile in (first, second):
        assert profile_shape(profile, {"build"}, Listing(20)).units, "fits alone"

    listing = Listing(20)
    profile_shape(first, {"build"}, listing)

    with pytest.raises(OSError, match="budget"):
        profile_shape(second, {"build"}, listing)


def test_each_directory_is_drawn_from_the_allowance(tmp_path: Path) -> None:
    """Shape draws ``build``, the package and the unit; evidence, its contents."""
    profile = per_unit_partial_target(tmp_path) / "debug"
    unit = profile / "build" / "demo" / UNIT
    shape = 1 + 1 + len(list(unit.iterdir()))
    contents = sum(len(list(part.iterdir())) for part in unit.iterdir())
    judged, read = Listing(BUDGET), Listing(BUDGET)

    profile_shape(profile, {"build"}, judged)
    profile_evidence(profile, {"build"}, read, notices=DISCARD)

    assert BUDGET - judged.budget == shape, "the shape's directories were not drawn"
    assert contents, "the unit must have contents to draw"
    assert BUDGET - read.budget == shape + contents, "the evidence was not drawn"


def test_each_directory_is_listed_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One that grows after it was drawn cannot make the readers list more."""
    profile = per_unit_partial_target(tmp_path) / "debug"
    unit = profile / "build" / "demo" / UNIT
    parts = sorted(unit.iterdir())
    listed: list[Path] = []
    scan = os.scandir

    def growing(
        directory: Path,
    ) -> contextlib.nullcontext[list[os.DirEntry[str]]]:
        """List a directory, which gains a file straight afterwards.

        Returns
        -------
        contextlib.nullcontext[list[os.DirEntry[str]]]
            What it held before.
        """
        listed.append(directory)
        with scan(directory) as found:
            entries = list(found)
        (directory / "late.txt").touch()
        return contextlib.nullcontext(entries)

    monkeypatch.setattr(bounded_reads.os, "scandir", growing)

    evidence = profile_evidence(profile, {"build"}, Listing(BUDGET), notices=DISCARD)

    assert evidence.families, "the unit's evidence was not read"
    assert sorted(listed) == [profile / "build", unit.parent, unit, *parts], (
        "a directory was listed more than once, or not at all"
    )


def test_an_unreadable_holding_marker_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whose directory it is stays unknown, so the shape is not judged."""
    _fill(tmp_path, 1)
    monkeypatch.setattr(cargo_units, "is_holding", raises_oserror("marker"))

    with pytest.raises(OSError, match="marker"):
        profile_shape(tmp_path, {"build"}, Listing(BUDGET))


@pytest.mark.parametrize("is_recheck", [False, True], ids=["survey", "re-check"])
def test_nested_profiles_do_not_multiply_the_entries_listed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, is_recheck: bool
) -> None:
    """Profiles met before the walk reaches their files share its allowance."""
    candidate = tmp_path / "target"
    profile = candidate
    for _ in range(PROFILES):
        profile /= "debug"
        _fill(profile, 6)
    listed = 0
    walked: list[Path] = []
    scan = cargo_units.scan_entries

    def counted(directory: Path, *, limit: int) -> tuple[bounded_reads.Entry, ...]:
        """List for the shape, and count what that read.

        Returns
        -------
        tuple[Entry, ...]
            The entries.
        """
        nonlocal listed
        entries = scan(directory, limit=limit)
        listed += len(entries)
        return entries

    def builds_first(directory: Path, *, limit: int) -> tuple[bounded_reads.Entry, ...]:
        """List for the walk, which takes the last child first.

        Returns
        -------
        tuple[Entry, ...]
            The entries, so ordered that the walk enters each ``build`` last.
        """
        walked.append(directory)
        entries = scan(directory, limit=limit)
        return tuple(sorted(entries, key=lambda entry: entry.name != "build"))

    monkeypatch.setattr(fallback_survey, "MAX_ENTRIES", BUDGET)
    monkeypatch.setattr(cargo_units, "scan_entries", counted)
    monkeypatch.setattr(fallback_survey, "scan_entries", builds_first)

    if is_recheck:
        observation = fallback_survey.survey_shape(candidate)
    else:
        observation = fallback_survey.survey(
            candidate, ownership=lambda _path: GIT_IGNORED, notices=DISCARD
        )

    assert not [path for path in walked if path.name == "build"], (
        "the allowance must run out before the walk's own count rises"
    )
    assert observation.unreadable, "a walk over its allowance must decline"
    assert listed <= BUDGET + 1, f"{listed} entries listed for a budget of {BUDGET}"
