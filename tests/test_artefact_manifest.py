"""A manifest's digest and last use, and the paths that records may hold."""

import builtins
import dataclasses
import hashlib
import io
import os
import struct
import time
import typing as typ
from pathlib import Path

import artefact_trees as trees
import pytest
from fault_doubles import raises_oserror
from hypothesis import example, given
from hypothesis import strategies as st

from rust_cleanup.activity import inventory_target
from rust_cleanup.artefact_collect import ArtefactCollector
from rust_cleanup.artefact_contracts import Member
from rust_cleanup.artefact_layout import find_groups
from rust_cleanup.artefact_manifest import Listing, Manifest, manifest_of
from rust_cleanup.artefact_vocabulary import FileType, GroupLayout

if typ.TYPE_CHECKING:
    import collections.abc as cabc

HASH = "0" * 16
UNIT = f"debug/build/p/{HASH}"
# Names whose order differs between a plain string and its components, and one
# that is not UTF-8, decoded as Python decodes it from a directory.
NAMES = (
    "a",
    "a-b",
    "a/c",
    os.fsdecode(b"n\xff"),
    "\ue000",
    "\U00010000",
)


def _listed(target: Path) -> Manifest:
    """Walk a target and reduce its one group.

    Returns
    -------
    Manifest
        The group's.
    """
    collector = ArtefactCollector(target)
    inventory_target(target, collector)
    assert collector.device is not None, "the target was not read"
    assert not collector.partial, "something was not read"
    (listing,) = find_groups(
        collector.device, collector.members, partial=False
    ).listings
    return manifest_of(listing)


def _unit(target: Path) -> Path:
    """Write one per-unit group with a nested output.

    Returns
    -------
    Path
        The unit directory.
    """
    unit = target / UNIT
    for name in ("fingerprint/lib-p", "out/deep/libp.rlib", "run/stdout"):
        (unit / name).parent.mkdir(parents=True, exist_ok=True)
        (unit / name).write_bytes(b"four")
    old = time.time() - 30 * 86400
    for path in (unit, *unit.rglob("*")):
        os.utime(path, (old, old))
    return unit


def test_a_manifest_covers_every_descendant(tmp_path: Path) -> None:
    """``INV-manifest``: it equals an independent ``lstat`` listing."""
    unit = _unit(tmp_path)
    independent = []
    for path in (unit, *unit.rglob("*")):
        found = path.lstat()
        kind = FileType.DIRECTORY if path.is_dir() else FileType.FILE
        identity = (found.st_dev, found.st_ino, found.st_size)
        times = (found.st_mtime_ns, found.st_ctime_ns)
        relative = path.relative_to(tmp_path).as_posix()
        independent.append(Member(relative, kind, *identity, *times))

    listed = _listed(tmp_path)
    expected = manifest_of(
        Listing("debug", HASH, GroupLayout.PER_UNIT, (), tuple(independent), (), ())
    )

    assert listed.entries == len(independent) == 8, "a member is missing"
    assert listed.digest == expected.digest, "an identity differs"


def test_the_digest_is_over_a_tag_a_count_and_each_entry() -> None:
    """Pinned so that a part left out is seen; nothing stores the digest."""
    member = Member("a", FileType.LINK, 1, 2, 3, 4, 5)
    listing = Listing("debug", HASH, GroupLayout.LEGACY, (), (member,), (), ())
    identity = struct.pack(">QQQ", 1, 2, 3)
    identity += b"".join(time.to_bytes(16, "big", signed=True) for time in (4, 5))
    encoded = b"rust-cleanup-manifest-v1\0" + struct.pack(">Q", 1) + b"la\0"

    expected = hashlib.sha256(encoded + identity).digest()

    assert manifest_of(listing).digest == expected, "the encoding differs"


def _records_listing() -> Listing:
    """Give one group's listing from records.

    Returns
    -------
    Listing
        A per-unit group.
    """
    records = trees.Records()
    trees.per_unit(records, "debug", HASH)
    (listing,) = find_groups(
        trees.DEVICE, records.found.values(), partial=False
    ).listings
    return listing


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("relative_path", f"{UNIT}/out/renamed"),
        ("file_type", FileType.LINK),
        ("device", 7),
        ("inode", 7),
        ("size", 7),
        ("mtime_ns", 7),
        ("ctime_ns", 7),
    ],
)
def test_any_change_of_identity_changes_the_digest(field: str, value: object) -> None:
    """Of any one member; so does adding or removing one."""
    listing = _records_listing()
    before = manifest_of(listing).digest
    changes = typ.cast("dict[str, typ.Any]", {field: value})

    for index, member in enumerate(listing.members):
        changed = list(listing.members)
        changed[index] = dataclasses.replace(member, **changes)
        after = dataclasses.replace(listing, members=tuple(changed))
        assert manifest_of(after).digest != before, f"{field} of {member}"
    fewer = dataclasses.replace(listing, members=listing.members[1:])
    assert manifest_of(fewer).digest != before, "a removed member"


def test_an_access_time_moves_last_use_and_not_the_digest() -> None:
    """A read is seen only by last use, which the same call returns."""
    listing = _records_listing()
    read = tuple(
        dataclasses.replace(member, atime_ns=trees.NOW_NS) for member in listing.members
    )

    before = manifest_of(listing)
    after = manifest_of(dataclasses.replace(listing, members=read))

    assert after.digest == before.digest, "the digest holds an access time"
    assert after.use.last_used == pytest.approx(trees.NOW_NS / 1e9), "not seen"
    assert before.use.last_used == pytest.approx(trees.OLD_NS / 1e9), "too new"


def test_reading_a_fingerprint_file_moves_only_last_use(tmp_path: Path) -> None:
    """On disk, where a control read shows that the mount moves times."""
    unit = _unit(tmp_path / "target")
    control = tmp_path / "control"
    control.write_bytes(b"x")
    old = time.time() - 30 * 86400
    os.utime(control, (old, old))
    control.read_bytes()
    if control.stat().st_atime < old + 86400:
        reason = "this mount does not move access times"
        # A hosted runner's mount does, so there the witness must not be lost.
        if os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail(reason)
        pytest.skip(reason)
    before = _listed(tmp_path / "target")

    (unit / "fingerprint/lib-p").read_bytes()
    after = _listed(tmp_path / "target")

    assert after.digest == before.digest, "a read changed the digest"
    moved, start = after.use.last_used, before.use.last_used
    assert moved is not None, "no last use"
    assert start is not None, "no last use"
    assert moved > start, "the read was not seen"


def test_members_that_share_an_inode_are_a_link_group(tmp_path: Path) -> None:
    """Counted once in the size."""
    unit = _unit(tmp_path)
    (unit / "out/again.rlib").hardlink_to(unit / "out/deep/libp.rlib")

    listed = _listed(tmp_path)

    shared = (f"{UNIT}/out/again.rlib", f"{UNIT}/out/deep/libp.rlib")
    assert listed.links == (shared,), listed.links
    assert listed.logical_bytes == 12, "three files of four bytes"


def test_a_path_named_twice_is_refused() -> None:
    """One tree must have one manifest."""
    listing = _records_listing()
    twice = dataclasses.replace(listing, members=listing.members * 2)

    with pytest.raises(ValueError, match="once"):
        manifest_of(twice)


def _record(path: str) -> Member:
    """Build a file record.

    Returns
    -------
    Member
        With a fixed identity.
    """
    return Member(path, FileType.FILE, 1, 2, 3, 4, 5)


@pytest.mark.parametrize(
    "path", ["", "/x", "a//b", "a/", ".", "a/./b", "..", "a/../b", "a\0b"]
)
def test_an_unconfined_path_is_refused(path: str) -> None:
    """``INV-paths``: a record cannot name something outside its target."""
    with pytest.raises(ValueError, match="confined"):
        _record(path)
    with pytest.raises(ValueError, match="confined"):
        Member.check_path(path)


def test_the_order_is_by_component_and_names_keep_their_bytes() -> None:
    """A second listing, in any order, gives the same digest."""
    members: cabc.Sequence[Member] = [_record(name) for name in NAMES]
    listing = Listing("debug", HASH, GroupLayout.LEGACY, (), tuple(members), (), ())
    backwards = dataclasses.replace(listing, members=tuple(reversed(members)))

    first, second = manifest_of(listing), manifest_of(backwards)
    linked = first.links[0]

    assert first.digest == second.digest, "the order of listing changed it"
    ordered = ("a", "a/c", "a-b", os.fsdecode(b"n\xff"), "\ue000", "\U00010000")
    assert linked == ordered, "not ordered by component"
    assert os.fsencode(linked[3]) == b"n\xff", "the bytes were not restored"


# Every way this code could reach a file system, through ``os`` or ``pathlib``.
_REACHING = (
    (os, ("stat", "lstat", "open", "scandir", "listdir", "readlink")),
    (Path, ("stat", "lstat", "open", "iterdir", "resolve", "exists")),
    (io, ("open",)),
    (builtins, ("open",)),
)


def test_grouping_and_manifests_read_no_file_system() -> None:
    """The same records give the same answer, unchanged, from records alone."""
    records = trees.Records()
    trees.per_unit(records, "debug", HASH)
    trees.legacy_unit(records, "release", HASH)
    given = tuple(records.found.values())
    before = tuple(map(dataclasses.astuple, given))

    with pytest.MonkeyPatch.context() as patched:
        for owner, names in _REACHING:
            for name in names:
                patched.setattr(owner, name, raises_oserror("a file system was read"))
        first, second = (
            find_groups(trees.DEVICE, given, partial=False) for _ in range(2)
        )
        manifests = [
            [manifest_of(listing) for listing in layout.listings]
            for layout in (first, second)
        ]

    assert len(first.listings) == 2, "no group was made to reduce"
    assert (first, manifests[0]) == (second, manifests[1]), "the answer moved"
    assert tuple(map(dataclasses.astuple, given)) == before, "a record was changed"


# Seconds are a signed 64-bit number, so these bound any ``st_mtime_ns``.
_FIRST_NS, _LAST_NS = -(2**63) * 10**9, 2**63 * 10**9 - 1
_TIMES = st.integers(_FIRST_NS, _LAST_NS)
_UNSIGNED = st.integers(0, 2**64 - 1)


@example(numbers=(2**64 - 1,) * 3, mtime=_LAST_NS, ctime=_FIRST_NS)
@example(numbers=(0, 0, 0), mtime=2**63, ctime=-(2**63) - 1)
@given(numbers=st.tuples(_UNSIGNED, _UNSIGNED, _UNSIGNED), mtime=_TIMES, ctime=_TIMES)
def test_every_stat_value_has_a_digest_of_its_own(
    numbers: tuple[int, int, int], mtime: int, ctime: int
) -> None:
    """D9: no file a ``stat`` can describe stops a listing being reduced."""

    def digest(*times: int) -> bytes:
        """Reduce one member with these times.

        Returns
        -------
        bytes
            The digest.
        """
        member = Member("a", FileType.FILE, *numbers, *times)
        listing = Listing("debug", HASH, GroupLayout.LEGACY, (), (member,), (), ())
        return manifest_of(listing).digest

    nearby = mtime - 1 if mtime == _LAST_NS else mtime + 1

    assert digest(mtime, ctime) != digest(nearby, ctime), "a nanosecond went unseen"
