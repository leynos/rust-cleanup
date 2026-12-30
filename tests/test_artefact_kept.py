"""What keeps a group, which reason is given first, and which of a tie stays."""

import itertools
import typing as typ
from pathlib import Path

import artefact_trees as trees
import pytest

from rust_cleanup import artefact_inventory as inventories
from rust_cleanup import cargo_artefacts
from rust_cleanup.artefact_contracts import ArtefactPolicy, TargetInventory
from rust_cleanup.artefact_vocabulary import AtimeClass, MountClass
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.bounded_reads import DISCARD

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import os

HASH, OTHER = "0" * 16, "1" * 16
FINGERPRINT = f"debug/.fingerprint/p-{HASH}"
OUTPUT = f"debug/deps/libp-{HASH}.rlib"
LOCKS = (".cargo-lock", ".cargo-build-lock")


def _written(target: Path) -> Path:
    """Write two legacy units with their locks.

    Returns
    -------
    pathlib.Path
        The first unit's fingerprint file.
    """
    profile = target / "debug"
    paths = [profile / lock for lock in LOCKS]
    for unit, unit_hash in (("p", HASH), ("q", OTHER)):
        paths += [
            profile / f".fingerprint/{unit}-{unit_hash}/lib-{unit}",
            profile / f"deps/lib{unit}-{unit_hash}.rlib",
        ]
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"four")
    return profile / f".fingerprint/p-{HASH}/lib-p"


@pytest.mark.parametrize(
    "other",
    [
        f"target/debug/deps/p-{HASH}.d",
        f"target/debug/deps/libq-{OTHER}.rmeta",
        "elsewhere",
        f"target/debug/deps/libghost-{'2' * 16}.rmeta",
    ],
    ids=["same-group", "another-unit", "outside-the-target", "read-as-rmeta"],
)
def test_a_fingerprint_file_with_another_name_keeps_its_group(
    other: str, tmp_path: Path
) -> None:
    """Wherever the name is: a plain read through it would renew the time."""
    target = tmp_path / "target"
    (tmp_path / other).parent.mkdir(parents=True, exist_ok=True)
    fingerprint = _written(target)
    (tmp_path / other).hardlink_to(fingerprint)
    # As admission does: the outputs are read with plain opens.
    cargo_artefacts.profile_families(target / "debug", notices=DISCARD)

    found = trees.ten_days_on(target)

    assert {group.hash for group in found.groups} == {OTHER}, found
    assert found.preserved_groups == ((Reason.SHARED_FINGERPRINT, 1),), found


def _refuse_status(fingerprint: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make just the fingerprint unreadable to the inventory walk."""
    real = Path.lstat

    def refusing(path: Path) -> os.stat_result:
        """Fail for the one file.

        Returns
        -------
        os.stat_result
            The real status of any other entry.

        Raises
        ------
        PermissionError
            For that one.
        """
        if path == fingerprint:
            raise PermissionError(path)
        return real(path)

    monkeypatch.setattr(Path, "lstat", refusing)


@pytest.mark.parametrize("flaw", ["marker-inside", "walk-partial"])
def test_a_real_walk_that_cannot_vouch_for_a_group_gives_none(
    flaw: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``INV-partial``, and a mark inside a group, through the assembler."""
    target = tmp_path / "target"
    fingerprint = _written(target)
    built = target / f"debug/build/p-{HASH}"
    built.mkdir(parents=True)
    if flaw == "marker-inside":
        (built / "CACHEDIR.TAG").touch()
    else:
        _refuse_status(fingerprint, monkeypatch)

    found = trees.ten_days_on(target)

    if flaw == "walk-partial":
        assert found.unavailable is Reason.INVENTORY_UNAVAILABLE, found
        assert not found.groups, found
    else:
        assert {group.hash for group in found.groups} == {OTHER}, found
        kept = {str(e.relative_path): e.reason for e in found.preserved}
        root = built.relative_to(target).as_posix()
        assert kept[root] is Reason.NESTED_TARGET_ROOT, kept


def _records() -> trees.Records:
    """Build one legacy unit in a profile with its locks.

    Returns
    -------
    trees.Records
        The entries.
    """
    records = trees.Records()
    for lock in LOCKS:
        records.add(f"debug/{lock}")
    trees.legacy_unit(records, "debug", HASH)
    return records


def test_an_unknown_link_count_keeps_a_group() -> None:
    """A lister that does not fill ``nlink`` removes nothing."""
    records = _records()
    records.change(f"{FINGERPRINT}/lib-p", nlink=0)

    found = trees.assembled(trees.collected(records))

    assert found.preserved_groups == ((Reason.SHARED_FINGERPRINT, 1),), found


def _candidates(records: trees.Records, now: float) -> int:
    """Assemble the records at a moment and count what may be removed.

    Returns
    -------
    int
        How many candidates there are.
    """
    collector = trees.collected(records)
    invocation = inventories.Invocation(now, ArtefactPolicy(), trees.WORKING)
    offered = TargetInventory(collector.target, 0.0)
    return len(
        inventories.assemble(offered, collector, invocation, renewed=False).groups
    )


def test_a_read_through_another_name_ages_from_the_read() -> None:
    """A ``strictatime`` read can bring a future access time back to the present.

    The other name keeps the group while it lasts; once it goes, the group is
    recent until the age limit has passed since that read.
    """
    records, record = _records(), f"{FINGERPRINT}/lib-p"
    read, limit = trees.NOW_NS / 1e9, ArtefactPolicy().stale_after_days * 86400
    records.change(record, atime_ns=trees.NOW_NS + 10 * trees.DAY_NS, nlink=2)
    assert not _candidates(records, read), "kept for its other name"

    records.change(record, atime_ns=trees.NOW_NS)  # The plain read.
    records.change(record, nlink=1, ctime_ns=trees.NOW_NS)  # The name goes.

    assert not _candidates(records, read + limit - 1), "not recent after the read"
    assert _candidates(records, read + limit + 1) == 1, "never aged out"


def _without_a_lock(records: trees.Records) -> None:
    """Forget one required lock file."""
    del records.found["debug/.cargo-lock"]


def _linked(records: trees.Records) -> None:
    """Give a fingerprint file a second name."""
    first = min(p for p in records.found if p.startswith(f"{FINGERPRINT}/"))
    records.change(first, nlink=2)


def _unwitnessed(records: trees.Records) -> None:
    """Add a fingerprint file of a second kind."""
    records.add(f"{FINGERPRINT}/bin-p")


def _no_output(records: trees.Records) -> None:
    """Leave the unit its fingerprint alone."""
    outside = ("debug/.fingerprint", "debug/.cargo")
    for path in list(records.found):
        if HASH in path and not path.startswith(outside):
            del records.found[path]


# In the order the reasons are given; a mount is last and is not a record.
CAUSES: tuple[tuple[Reason, cabc.Callable[[trees.Records], None] | None], ...] = (
    (Reason.GUARD_LOCK_MISSING, _without_a_lock),
    (Reason.SHARED_FINGERPRINT, _linked),
    (Reason.UNWITNESSED_KIND, _unwitnessed),
    (Reason.NO_OUTPUT, _no_output),
    (Reason.ATIME_DISABLED, None),
)


@pytest.mark.parametrize(
    "pair",
    list(itertools.combinations(CAUSES, 2)),
    ids=lambda pair: "-before-".join(reason.value for reason, _ in pair),
)
def test_of_two_reasons_the_earlier_is_given(
    pair: tuple[tuple[Reason, cabc.Callable[[trees.Records], None] | None], ...],
) -> None:
    """Design §11.2 lists the order."""
    records = _records()
    mounts = trees.WORKING
    for reason, cause in pair:
        if cause is None:
            found = MountClass(AtimeClass.DISABLED, reason)
            mounts = trees.mounts(found, trees.POINT, [])
        else:
            cause(records)

    assembled = trees.assembled(trees.collected(records), mounts)

    assert assembled.preserved_groups == ((pair[0][0], 1),), assembled


def _tied(*units: tuple[str, str, str], target: str = "t") -> TargetInventory:
    """Assemble candidates that were all last used at one time.

    Returns
    -------
    TargetInventory
        One group for each profile, layout, and hash.
    """
    records = trees.Records()
    for profile, layout, unit_hash in units:
        for lock in LOCKS:
            records.add(f"{profile}/{lock}")
        builder = trees.legacy_unit if layout == "legacy" else trees.per_unit
        builder(records, profile, unit_hash)
    return trees.assembled(trees.collected(records, Path("/work") / target))


ZERO, ONE = "0" * 16, "1" * 16


@pytest.mark.parametrize(
    ("units", "kept"),
    [
        ((("a-b", "legacy", ZERO), ("a/x", "legacy", ZERO)), ("a/x", "legacy")),
        (
            (("debug", "per-unit", ZERO), ("debug", "legacy", ZERO)),
            ("debug", "legacy"),
        ),
        (
            (("debug", "legacy", ONE), ("debug", "per-unit", ZERO)),
            ("debug", "per-unit"),
        ),
    ],
    ids=["profile-by-component", "layout-last", "hash-before-layout"],
)
def test_a_tie_in_age_is_settled_as_planning_orders(
    units: tuple[tuple[str, str, str], ...], kept: tuple[str, str]
) -> None:
    """The run keeps what design §11.5 would take first."""
    budget = inventories.GroupBudget(max_groups=1)

    budget.offer(_tied(*units))
    (found,) = budget.finish()

    (group,) = found.groups
    assert (group.profile.as_posix(), group.layout.value) == kept, group


@pytest.mark.parametrize("order", [("a/x", "a-b"), ("a-b", "a/x")])
def test_a_tie_between_targets_compares_their_components(
    order: tuple[str, str],
) -> None:
    """As strings ``a-b`` comes first; as paths ``a/x`` does."""
    budget = inventories.GroupBudget(max_groups=1)

    for target in order:
        budget.offer(_tied(("debug", "legacy", ZERO), target=target))
    found = budget.finish()

    (group,) = (group for inventory in found for group in inventory.groups)
    assert group.target == Path("/work/a/x"), group.target
