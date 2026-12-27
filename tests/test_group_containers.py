"""A mark in a container keeps the legacy groups of its profile, at either look."""

import typing as typ

import pytest
import relisting_support as planning

from rust_cleanup.artefact_vocabulary import HOLDING_PREFIX
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def _tagged(container: Path) -> None:
    """Mark a container as a cache of its own."""
    (container / "CACHEDIR.TAG").touch()


def _held(container: Path) -> None:
    """Put in it a directory a removal holds things in."""
    (container / f"{HOLDING_PREFIX}x").mkdir()


@pytest.mark.parametrize("mark", [_tagged, _held])
@pytest.mark.parametrize("container", ["deps", "build", "native", ".fingerprint"])
def test_any_mark_in_a_container_keeps(
    tmp_path: Path, container: str, mark: cabc.Callable[[Path], None]
) -> None:
    """Planning bars a container that holds one, so the check does too."""
    target = tmp_path / "target"
    group = planning.one_legacy(target)
    mark(target / "debug" / container)

    assert not planning.planned(target, planning.invocation()), "planning kept it"
    assert planning.checked(group) == Reason.NESTED_TARGET_ROOT, container


@pytest.mark.parametrize(
    ("name", "marks"), [("CACHEDIR.TAG", True), (f"{HOLDING_PREFIX}x", False)]
)
def test_a_file_named_like_a_holding_directory_marks_only_as_planning_says(
    tmp_path: Path,
    name: str,
    marks: bool,  # ruff: ignore[boolean-annotated-positional-parameter]
) -> None:
    """A tag marks; a plain file with the holding prefix does not."""
    target = tmp_path / "target"
    group = planning.one_legacy(target)
    (target / "debug/deps" / name).touch()

    selected = bool(planning.planned(target, planning.invocation()))
    refused = planning.checked(group) == Reason.NESTED_TARGET_ROOT

    assert selected is not marks, "what planning says"
    assert refused is marks, "what the second look says"
