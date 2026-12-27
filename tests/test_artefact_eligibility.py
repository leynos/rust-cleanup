"""Which groups an assembled inventory keeps, and why it counts the rest."""

import dataclasses
import os
import sys
import time
import typing as typ

import artefact_trees as trees
import pytest
from test_fallback_noatime import _backdate, _require_moving_times

from rust_cleanup import artefact_inventory as inventories
from rust_cleanup import artefact_kinds as kinds
from rust_cleanup.activity import inventory_target
from rust_cleanup.artefact_collect import ArtefactCollector
from rust_cleanup.artefact_contracts import ArtefactPolicy, TargetInventory
from rust_cleanup.artefact_vocabulary import AtimeClass
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.atime_mounts import MountClass

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

NOW = trees.NOW_NS / 1e9
HASH = "0" * 16
FINGERPRINT = f"debug/.fingerprint/p-{HASH}"
LOCKS = (".cargo-lock", ".cargo-build-lock")
ELIGIBLE = sorted(kinds.ELIGIBLE_KINDS)


def _records(hashes: cabc.Iterable[str] = (HASH,)) -> trees.Records:
    """Build one legacy unit for each hash, in a profile with its locks.

    Returns
    -------
    trees.Records
        The entries.
    """
    records = trees.Records()
    for lock in LOCKS:
        records.add(f"debug/{lock}")
    for unit_hash in hashes:
        trees.legacy_unit(records, "debug", unit_hash)
    return records


def _rename(records: trees.Records, path: str, name: str) -> None:
    """Give one entry another name in its directory."""
    moved = f"{path.rpartition('/')[0]}/{name}"
    member = records.found.pop(path)
    records.found[moved] = dataclasses.replace(member, relative_path=moved)


def _as_kind(kind: str) -> cabc.Callable[[trees.Records], None]:
    """Make the unit's fingerprint files those of another kind.

    Returns
    -------
    collections.abc.Callable[[trees.Records], None]
        The change.
    """

    def change(records: trees.Records) -> None:
        """Rename both files."""
        _rename(records, f"{FINGERPRINT}/lib-p", f"{kind}-p")
        _rename(records, f"{FINGERPRINT}/lib-p.json", f"{kind}-p.json")

    return change


def _added(path: str) -> cabc.Callable[[trees.Records], None]:
    """Add one more file.

    Returns
    -------
    collections.abc.Callable[[trees.Records], None]
        The change.
    """

    def change(records: trees.Records) -> None:
        """Record the file."""
        records.add(path)

    return change


def _fingerprint_only(records: trees.Records) -> None:
    """Leave the unit no output."""
    for path in list(records.found):
        outside = not path.startswith(("debug/.fingerprint", "debug/.cargo"))
        if outside and HASH in path:
            del records.found[path]


def _shared(source: str, other: str) -> cabc.Callable[[trees.Records], None]:
    """Make two entries names of one inode.

    Returns
    -------
    collections.abc.Callable[[trees.Records], None]
        The change.
    """

    def change(records: trees.Records) -> None:
        """Share the inode, and count its names."""
        inode = records.found[source].inode
        records.change(source, nlink=2)
        records.change(other, inode=inode, nlink=2)

    return change


def _without_a_lock(records: trees.Records) -> None:
    """Forget one required lock file."""
    del records.found["debug/.cargo-lock"]


OUTPUT = f"debug/deps/libp-{HASH}.rlib"
KEPT = {
    "run-unit": (_as_kind("run-build-script"), Reason.UNWITNESSED_KIND),
    "unknown-prefix": (_as_kind("cdylib"), Reason.UNWITNESSED_KIND),
    "two-kinds": (_added(f"{FINGERPRINT}/bin-p"), Reason.UNWITNESSED_KIND),
    **{
        suffix: (_added(f"debug/deps/p-{HASH}.x{suffix}"), Reason.UNWITNESSED_KIND)
        for suffix in (".dwo", ".dwp", ".o")
    },
    "no-output": (_fingerprint_only, Reason.NO_OUTPUT),
    "shared-with-output": (
        _shared(f"{FINGERPRINT}/lib-p", OUTPUT),
        Reason.SHARED_FINGERPRINT,
    ),
    "shared-fingerprints": (
        _shared(f"{FINGERPRINT}/lib-p", f"{FINGERPRINT}/lib-p.json"),
        Reason.SHARED_FINGERPRINT,
    ),
    "lock-missing": (
        _without_a_lock,
        Reason.GUARD_LOCK_MISSING,
    ),
    "lock-unlisted": (_added("debug/.cargo-new-lock"), Reason.GUARD_LOCK_UNLISTED),
}


@pytest.mark.parametrize("case", KEPT)
def test_a_marked_group_is_counted_and_not_recorded(case: str) -> None:
    """``INV-preserved``: each mark, over an otherwise eligible unit."""
    change, reason = KEPT[case]
    records = _records()
    change(records)

    found = trees.assembled(trees.collected(records))

    assert not found.groups, found.groups
    assert found.preserved_groups == ((reason, 1),), found.preserved_groups


@pytest.mark.parametrize("kind", ELIGIBLE)
def test_each_witnessed_kind_is_a_candidate(kind: str) -> None:
    """The kinds of ADR 001 A3, and no others, are recorded as candidates."""
    records = _records()
    _as_kind(kind)(records)

    (group,) = trees.assembled(trees.collected(records)).groups

    assert (group.hash, group.profile.as_posix()) == (HASH, "debug"), group


def test_a_pair_of_linked_outputs_stays_a_candidate() -> None:
    """A build script's two names of one binary form a link group."""
    built = f"debug/build/p-{HASH}"
    records = _records()
    records.add(f"{built}/build-script-build")
    records.add(f"{built}/build_script_build-{HASH}")
    pair = (f"{built}/build-script-build", f"{built}/build_script_build-{HASH}")
    _shared(*pair)(records)

    (group,) = trees.assembled(trees.collected(records)).groups

    assert group.links == (pair,), group.links


@pytest.mark.parametrize(
    "reason",
    [
        Reason.ATIME_DISABLED,
        Reason.ATIME_MOUNT_UNMATCHED,
        Reason.ATIME_SOURCES_DISAGREE,
        Reason.ATIME_UNREADABLE,
    ],
)
@pytest.mark.parametrize("point", [trees.POINT, None])
def test_an_unusable_mount_keeps_its_groups(reason: Reason, point: Path | None) -> None:
    """The mount and its reason are named once for a person to act on."""
    disabled = reason is Reason.ATIME_DISABLED
    atime_class = AtimeClass("disabled" if disabled else "unavailable")
    asked: list[Path] = []
    mounts = trees.mounts(MountClass(atime_class, reason), point, asked)

    found = trees.assembled(trees.collected(_records([HASH, "1" * 16])), mounts)

    under = [path.relative_to(trees.TARGET).as_posix() for path in asked]
    hashed = (HASH, "1" * 16)
    assert under == [f"debug/.fingerprint/p-{name}" for name in hashed], under

    assert not found.groups, found.groups
    assert found.preserved_groups == ((reason, 2),), found.preserved_groups
    named = ((point or trees.TARGET, reason),)
    assert found.unusable_mounts == named, found.unusable_mounts


def test_a_recent_group_is_neither_recorded_nor_counted() -> None:
    """Age alone leaves it, so there is no mark to report."""
    records = _records()
    records.change(f"{FINGERPRINT}/lib-p", atime_ns=trees.NOW_NS)

    found = trees.assembled(trees.collected(records))

    assert (found.groups, found.preserved_groups) == ((), ()), found


@pytest.mark.parametrize(
    ("flag", "newest", "reason"),
    [
        ("partial", 0.0, Reason.INVENTORY_UNAVAILABLE),
        ("", None, Reason.INVENTORY_UNAVAILABLE),
        ("renewed", 0.0, Reason.ATIME_EVIDENCE_READ_REFUSED),
    ],
)
def test_bad_evidence_gives_no_group(
    flag: str, newest: float | None, reason: Reason
) -> None:
    """An incomplete walk, or times that a normal read moved."""
    collector = trees.collected(_records())
    if flag == "partial":
        collector.partial = True

    found = trees.assembled(collector, newest=newest, renewed=flag == "renewed")

    assert (found.unavailable, found.groups) == (reason, ()), found


def test_a_listing_that_no_walk_filled_gives_no_group() -> None:
    """An activity adapter walks nothing, so the collector saw no target."""
    found = trees.assembled(ArtefactCollector(trees.TARGET))

    assert found.unavailable is Reason.INVENTORY_UNAVAILABLE, found


@pytest.mark.parametrize(
    "entries",
    [inventories.MAX_TARGET_PRESERVED, inventories.MAX_TARGET_PRESERVED + 1],
)
def test_entries_beyond_the_bound_are_still_counted(entries: int) -> None:
    """A target lists only so many names, and counts every one by reason."""
    records = _records()
    records.add(f"debug/deps/libz-{'f' * 16}.rlib")
    for number in range(entries - 1):
        records.add(f"debug/deps/stray{number:03}")

    found = trees.assembled(trees.collected(records))

    assert len(found.preserved) == min(entries, 64), "the bound is 64"
    counted = {Reason.ORPHAN_ENTRY: 1, Reason.UNRECOGNIZED_NAME: entries - 1}
    assert dict(found.preserved_entries) == counted, found.preserved_entries


def _on_disk(target: Path) -> Path:
    """Write one legacy unit whose binary is also uplifted, outside its group.

    Returns
    -------
    Path
        The hashed output.
    """
    profile = target / "debug"
    fingerprint = profile / f".fingerprint/p-{HASH}/bin-p"
    output = profile / f"deps/p-{HASH}"
    for path in (fingerprint, output, *(profile / lock for lock in LOCKS)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"four")
    (profile / "p").hardlink_to(output)
    return output


def test_a_name_outside_the_group_is_no_link_group_but_is_seen(
    tmp_path: Path,
) -> None:
    """ADR 001 A3: it preserves nothing until it changes, which moves ``ctime``.

    ``links`` lists only the group's own paths, so an uplifted name does not
    appear there; adding or removing one changes the digest that removal
    compares.
    """
    output = _on_disk(tmp_path / "target")
    (before,) = trees.ten_days_on(tmp_path / "target").groups
    changed = output.stat().st_ctime_ns
    # Past the filesystem's timestamp tick, so that a new change shows.
    while os.stat(tmp_path).st_ctime_ns <= changed:  # ruff: ignore[os-stat] - a tick.
        time.sleep(0.01)
        tmp_path.chmod(0o700)

    (tmp_path / "elsewhere").hardlink_to(output)
    (after,) = trees.ten_days_on(tmp_path / "target").groups

    assert (before.links, after.links) == ((), ()), "an outside name was listed"
    assert before.digest != after.digest, "a new outside name went unseen"


MUTATIONS = frozenset({"os.remove", "os.rmdir", "os.rename", "os.truncate"})
_CHANGES: list[str] = []
_WATCHED: list[str] = []


def _writes(event: str, arguments: tuple[object, ...]) -> bool:
    """Say whether an audited call changes a filesystem.

    Returns
    -------
    bool
        For a mutation, or a file opened to write.
    """
    if event != "open":
        return event in MUTATIONS
    mode, flags = arguments[1], typ.cast("int", arguments[2])
    if mode is None:
        return bool(flags & (os.O_WRONLY | os.O_RDWR))
    return bool(set(str(mode)) & set("wax+"))


def _audit(event: str, arguments: tuple[object, ...]) -> None:
    """Note a change to a filesystem, while one is watched for."""
    if _WATCHED and _writes(event, arguments):
        _CHANGES.append(f"{event} {arguments[0]}")


def test_assembling_changes_nothing(tmp_path: Path) -> None:
    """``INV-no-mutation``: nothing is removed, renamed, or opened to write."""
    _on_disk(tmp_path / "target")
    sys.addaudithook(_audit)
    _WATCHED.append(str(tmp_path))
    try:
        found = trees.ten_days_on(tmp_path / "target")
        seen = list(_CHANGES)
        (tmp_path / "control").write_bytes(b"x")
    finally:
        _WATCHED.clear()

    assert found.groups, found
    assert not seen, seen
    assert _CHANGES, "the hook saw nothing of a write"


def test_assembling_moves_no_time(tmp_path: Path) -> None:
    """``INV-no-mutation``: assembly reads no file, so no time moves."""
    _require_moving_times(tmp_path)
    target = tmp_path / "target"
    _on_disk(target)
    paths = [target, *target.rglob("*")]
    for path in paths:
        _backdate(path)
    collector = ArtefactCollector(target)
    inventory = inventory_target(target, collector)
    later = time.time() + 10 * trees.DAY_NS / 1e9
    invocation = inventories.Invocation(later, ArtefactPolicy(), trees.WORKING)
    before = [(path.stat().st_atime_ns, path.stat().st_mtime_ns) for path in paths]

    found = inventories.assemble(inventory, collector, invocation, renewed=False)

    after = [(path.stat().st_atime_ns, path.stat().st_mtime_ns) for path in paths]
    assert found.groups, found
    assert after == before, "assembling moved a time"


def test_a_disabled_policy_supplies_no_candidate() -> None:
    """Nothing is judged, and no mount is asked about."""
    records = trees.Records()
    trees.per_unit(records, "debug", HASH)
    asked: list[Path] = []
    classifier = trees.mounts(MountClass(AtimeClass.COALESCED), asked=asked)
    inventory = TargetInventory(trees.TARGET, 0.0)
    invocation = inventories.Invocation(
        trees.NOW_NS / 1e9, ArtefactPolicy(enabled=False), classifier
    )

    found = inventories.assemble(
        inventory, trees.collected(records), invocation, renewed=False
    )

    assert found.unavailable is Reason.INVENTORY_UNAVAILABLE, found
    assert not found.groups, found
    assert not asked, "a mount was asked about"
