"""Contracts for normalizing managed lease identities.

Cargo directory resolution lives in :mod:`test_cargo_resolution`. These tests
pin the path contract both sides share: canonicalization, the ancestor-shaped
unit, aliases, and the ancestor leases a build takes.
"""

import os
import typing as typ

import pytest
from cargo_resolution_support import make_workspace

from rust_cleanup.lease_identity import (
    LeaseIdentityError,
    lease_units,
    reclaim_unit,
)

if typ.TYPE_CHECKING:
    from pathlib import Path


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

    assert first.resolve() in units, "the target itself was not leased"
    assert first.resolve().parent in units, "the target's parent was not leased"
    assert tmp_path.resolve() in units, "a higher ancestor was not leased"
    assert len(units) == len(set(units)), "a unit was leased twice"
    assert list(units) == sorted(units, key=lambda unit: os.fsencode(str(unit))), (
        "units were not sorted bytewise"
    )


def test_a_symlink_loop_is_refused(tmp_path: Path) -> None:
    """A loop is not hashed as if it were a stable identity."""
    loop = tmp_path / "loop"
    loop.symlink_to(loop)

    with pytest.raises(LeaseIdentityError):
        reclaim_unit(loop)
