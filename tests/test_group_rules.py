"""Planning and the second look ask one set of rules, and the verdict is pure."""

import dataclasses
import typing as typ
from pathlib import Path, PurePosixPath

import artefact_trees as trees
import pytest
import relisting_support as planning

from rust_cleanup import artefact_members
from rust_cleanup.artefact_contracts import ArtefactGroup, ArtefactPolicy
from rust_cleanup.artefact_inventory import Invocation
from rust_cleanup.artefact_layout import find_groups
from rust_cleanup.artefact_manifest import manifest_of, revalidation_verdict
from rust_cleanup.artefact_vocabulary import (
    CACHEDIR_TAG,
    HOLDING_PREFIX,
    PROFILE_ENTRIES,
    GroupLayout,
)
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason

_MARKS = sorted({*artefact_members.ABOVE_MARKS, CACHEDIR_TAG, f"{HOLDING_PREFIX}x"})


def _nested(target: Path) -> ArtefactGroup:
    """Plan one legacy unit with a directory above its profile.

    Returns
    -------
    ArtefactGroup
        Its group.
    """
    planning.write_unit(target, GroupLayout.LEGACY, "tri/release")
    (group,) = planning.planned(target, planning.invocation())
    return group


@pytest.mark.parametrize("kind", ["mkdir", "touch"])
@pytest.mark.parametrize("name", [*_MARKS, "other"])
@pytest.mark.parametrize("place", ["tri/release/deps", "tri"])
def test_both_looks_agree_on_every_mark_name(
    tmp_path: Path, place: str, name: str, kind: str
) -> None:
    """In a container and above a profile, one bars what the other does."""
    group = _nested(tmp_path / "target")
    getattr(group.target / place / name, kind)()

    unplanned = not planning.planned(group.target, planning.invocation())
    barred = planning.checked(group) == Reason.NESTED_TARGET_ROOT

    assert barred is unplanned, (place, name, kind)


@pytest.mark.parametrize("entry", PROFILE_ENTRIES)
def test_both_looks_take_the_same_names_to_make_a_profile(
    tmp_path: Path, entry: str
) -> None:
    """Planning then looks no deeper, and the second look keeps the group."""
    group = _nested(tmp_path / "target")
    planning.write_unit(group.target, GroupLayout.PER_UNIT, "made", "f" * 16)
    (group.target / "made" / entry).mkdir(exist_ok=True)
    (group.target / "made" / entry).rename(group.target / "tri" / entry)

    found = planning.planned(group.target, planning.invocation())

    assert group.profile not in {other.profile for other in found}, found
    assert planning.checked(group) == Reason.REVALIDATION_CHANGED, entry


@pytest.mark.parametrize(
    ("changes", "other_device", "reason"),
    [
        ({}, 0, None),
        ({"roots": ()}, 0, Reason.REVALIDATION_CHANGED),
        ({"digest": b""}, 0, Reason.REVALIDATION_CHANGED),
        ({"last_used": 0.0}, 0, Reason.REVALIDATION_CHANGED),
        ({}, 1, Reason.MEMBER_OTHER_DEVICE),
        (None, 0, Reason.REVALIDATION_CHANGED),
    ],
)
def test_the_verdict_needs_no_guard_and_no_file_system(
    changes: dict[str, typ.Any] | None, other_device: int, reason: Reason | None
) -> None:
    """Roots, digest, last use, members, and, with no change, too soon an age."""
    records = trees.Records()
    trees.legacy_unit(records, "debug", planning.HASH)
    (listing,) = find_groups(
        trees.DEVICE, records.found.values(), partial=False
    ).listings
    manifest = manifest_of(listing)
    used = manifest.use.last_used
    assert used is not None, "records carry times"
    group = ArtefactGroup(
        Path("/target"),
        PurePosixPath("debug"),
        listing.hash,
        listing.layout,
        used,
        listing.roots,
        manifest.digest,
    )
    now = used if changes is None else trees.NOW_NS / 1e9

    verdict = revalidation_verdict(
        dataclasses.replace(group, **changes or {}),
        listing,
        trees.DEVICE + other_device,
        Invocation(now, ArtefactPolicy(), trees.WORKING),
    )

    assert verdict == (reason or manifest), verdict
