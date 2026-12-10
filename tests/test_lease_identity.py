"""Contracts for normalizing managed lease identities.

Cargo directory resolution lives in :mod:`test_cargo_resolution`. These tests
pin the path contract both sides share: canonicalization, the ancestor-shaped
unit, aliases, and the ancestor leases a build takes.
"""

import itertools
import os
import tempfile
from pathlib import Path

import pytest
from cargo_resolution_support import make_workspace
from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup.lease_identity import (
    LeaseIdentityError,
    canonical_path,
    lease_units,
    reclaim_unit,
)


def test_a_named_target_is_normalized_to_its_outermost_target_ancestor(
    tmp_path: Path,
) -> None:
    """A nested target leases the ancestor candidate that contains it."""
    outer = tmp_path / "outer" / "target"
    nested = outer / "fixture" / "target"
    nested.mkdir(parents=True)

    assert reclaim_unit(nested) == outer.resolve(), (
        "a nested target did not map to its enclosing candidate"
    )


def test_a_marked_ancestor_is_a_reclaim_unit(tmp_path: Path) -> None:
    """An ancestor carrying Cargo's metadata is the unit, not just its name."""
    outer = tmp_path / "output"
    outer.mkdir()
    (outer / ".rustc_info.json").write_text("{}", encoding="utf-8")
    inner = outer / "nested"
    inner.mkdir()

    assert reclaim_unit(inner) == outer.resolve(), (
        "a marked ancestor did not become the managed unit"
    )


def test_a_path_without_output_markers_is_its_own_unit(tmp_path: Path) -> None:
    """An ordinary directory maps to itself."""
    plain = tmp_path / "plain"
    plain.mkdir()

    assert reclaim_unit(plain) == plain.resolve(), (
        "an ordinary directory was mapped elsewhere"
    )


def test_a_symlinked_alias_resolves_to_the_same_unit(tmp_path: Path) -> None:
    """Two spellings of one directory produce one lease identity."""
    real = make_workspace(tmp_path / "real")
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)

    assert reclaim_unit(alias) == reclaim_unit(real), (
        "an alias produced a different lease identity"
    )


def test_lease_units_cover_every_ancestor_and_sort_bytewise(
    tmp_path: Path,
) -> None:
    """A build leases the tree, every ancestor, and nothing twice."""
    first = tmp_path / "b" / "target"
    second = tmp_path / "a" / "target"
    first.mkdir(parents=True)
    second.mkdir(parents=True)

    units = lease_units((first, second, first))

    expected: set[Path] = set()
    for candidate in (first, second):
        resolved = canonical_path(candidate)
        expected.add(resolved)
        expected.update(resolved.parents)
    assert set(units) == expected, (
        "an input path or one of its ancestors was not leased"
    )
    assert len(units) == len(set(units)), "a unit was leased twice"
    assert list(units) == sorted(units, key=lambda unit: os.fsencode(str(unit))), (
        "units were not sorted bytewise"
    )


def test_a_link_exposed_by_a_missing_parent_is_resolved(tmp_path: Path) -> None:
    """Collapsing ``..`` can expose an existing link, which is then resolved."""
    real = tmp_path / "build" / "cache"
    real.mkdir(parents=True)
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)

    assert canonical_path(tmp_path / "new" / ".." / "link" / "target") == (
        real / "target"
    ), "an existing link exposed by a missing parent was not resolved"


def test_a_link_before_a_parent_step_is_resolved_first(tmp_path: Path) -> None:
    """A symlink followed by ``..`` resolves the link before the parent step."""
    real = tmp_path / "other" / "project"
    real.mkdir(parents=True)
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)

    assert canonical_path(tmp_path / "missing" / ".." / "alias" / ".." / "target") == (
        tmp_path / "other" / "target"
    ), "a symlink before a parent step was collapsed lexically"


def test_a_symlink_loop_is_refused(tmp_path: Path) -> None:
    """A loop is not hashed as if it were a stable identity."""
    loop = tmp_path / "loop"
    loop.symlink_to(loop)

    with pytest.raises(LeaseIdentityError):
        reclaim_unit(loop)


_PATH_PARTS = st.lists(
    st.sampled_from(["alpha", "beta", "target", "out"]),
    min_size=1,
    max_size=3,
)
_PATH_SETS = st.lists(_PATH_PARTS, min_size=1, max_size=3)
_LEVELS = st.lists(
    st.tuples(
        st.sampled_from(["target", "plain"]),
        st.sampled_from([None, ".rustc_info.json", "CACHEDIR.TAG"]),
    ),
    min_size=1,
    max_size=4,
)


@given(_PATH_SETS)
@settings(deadline=None, max_examples=30)
def test_lease_units_cover_every_ancestor_for_generated_paths(
    paths: list[list[str]],
) -> None:
    """Every generated target and ancestor is leased exactly once, in order."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        candidates = tuple(itertools.starmap(root.joinpath, paths))

        units = lease_units(candidates)

        expected: set[Path] = set()
        for candidate in candidates:
            resolved = canonical_path(candidate)
            expected.add(resolved)
            expected.update(resolved.parents)
        assert set(units) == expected, "a generated target or ancestor was not leased"
        assert len(units) == len(set(units)), "a generated unit was leased twice"
        assert list(units) == sorted(units, key=lambda unit: os.fsencode(str(unit))), (
            "generated units were not sorted bytewise"
        )
        assert lease_units(tuple(reversed(candidates))) == units, (
            "lease units depended on input order"
        )


@given(_LEVELS)
@settings(deadline=None, max_examples=30)
def test_reclaim_unit_is_the_outermost_generated_marker(
    levels: list[tuple[str, str | None]],
) -> None:
    """Generated nesting maps to its outermost shaped ancestor."""
    with tempfile.TemporaryDirectory() as temporary:
        current = Path(temporary)
        expected: Path | None = None
        for index, (name, marker) in enumerate(levels):
            directory = current / ("target" if name == "target" else f"level{index}")
            directory.mkdir()
            if marker is not None:
                (directory / marker).write_text("{}", encoding="utf-8")
            is_shaped = name == "target" or marker is not None
            if is_shaped and expected is None:
                expected = directory.resolve()
            current = directory

        assert reclaim_unit(current) == (expected or current.resolve()), (
            "generated nesting did not map to its outermost shaped ancestor"
        )
