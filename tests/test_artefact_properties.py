"""Properties of grouping and last use over generated targets."""

import tempfile
from pathlib import Path

import artefact_trees as trees
from hypothesis import example, given, settings
from hypothesis import strategies as st

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup.artefact_layout import find_groups
from rust_cleanup.artefact_manifest import Listing, manifest_of
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.holding import HOLDING_PREFIX, MARKER_NAME, marker_text

HASH = "0" * 16
NOW = trees.NOW_NS / 1e9


def _groups(records: trees.Records) -> dict[tuple[str, str, GroupLayout], set[str]]:
    """Group records.

    Returns
    -------
    dict[tuple[str, str, GroupLayout], set[str]]
        Each group's members, by profile, hash, and layout.
    """
    return {
        (g.profile, g.hash, g.layout): {m.relative_path for m in g.members}
        for g in find_groups(
            trees.DEVICE, records.found.values(), partial=False
        ).listings
    }


def test_every_group_holds_exactly_what_it_was_built_from() -> None:
    """``INV-confined``: nothing outside a unit's positions is its member.

    Orphans, other names, a nested root, and a layout too deep lie beside every
    unit; each ruin, and each way of barring a container, is tried.
    """
    drawn: set[str] = set()

    @settings(max_examples=200)
    @given(units=trees.units())
    def the_groups_are_those_built(units: list[trees.Unit]) -> None:
        """Compare what is found with what was built."""
        built = trees.build(units)
        drawn.update(built.kept)

        assert _groups(built.records) == built.groups, "not what was built"

    # Each ruin and bar once by name: a rare draw would else miss one.
    for name in sorted({*trees.DEFECTS, *trees.BARS}):
        ruined = trees.Unit("debug", GroupLayout.PER_UNIT, HASH, name)
        the_groups_are_those_built = example(units=[ruined])(the_groups_are_those_built)

    the_groups_are_those_built()

    expected = {*trees.DEFECTS, *trees.BARS}
    assert drawn == expected, f"never drawn: {expected - drawn}"


# Every place a use of a group can show, by layout; ``{h}`` is its hash.
SOURCES = {
    GroupLayout.LEGACY: {
        "child-atime": ("debug/.fingerprint/p-{h}/lib-p", "atime_ns"),
        "child-mtime": ("debug/.fingerprint/p-{h}/lib-p.json", "mtime_ns"),
        "fingerprint-mtime": ("debug/.fingerprint/p-{h}", "mtime_ns"),
        "second-fingerprint": ("debug/.fingerprint/q-{h}/bin-p", "atime_ns"),
    },
    GroupLayout.PER_UNIT: {
        "child-atime": ("debug/build/p/{h}/fingerprint/lib-p", "atime_ns"),
        "child-mtime": ("debug/build/p/{h}/fingerprint/lib-p", "mtime_ns"),
        "fingerprint-mtime": ("debug/build/p/{h}/fingerprint", "mtime_ns"),
        "unit-mtime": ("debug/build/p/{h}", "mtime_ns"),
        "out-mtime": ("debug/build/p/{h}/out", "mtime_ns"),
        "run-mtime": ("debug/build/p/{h}/run", "mtime_ns"),
    },
}
# Times that say nothing about one group.
SILENT = {
    GroupLayout.LEGACY: (
        f"debug/deps/libp-{HASH}.rlib",
        f"debug/build/p-{HASH}",
        f"debug/build/p-{HASH}/out/generated",
    ),
    GroupLayout.PER_UNIT: (f"debug/build/p/{HASH}/out/libp.rlib",),
}


def _is_eligible(records: trees.Records) -> bool:
    """Say whether the one group is old enough to select.

    Returns
    -------
    bool
        By the production age rule.
    """
    (listing,) = find_groups(
        trees.DEVICE, records.found.values(), partial=False
    ).listings
    return bool(
        contracts.is_artefact_eligible(
            manifest_of(listing).use, NOW, contracts.DEFAULT_ARTEFACT_POLICY
        )
    )


def _old_group(layout: GroupLayout) -> trees.Records:
    """Build one group that nothing has used for thirty days.

    Returns
    -------
    trees.Records
        The records; a legacy group has two fingerprints.
    """
    records = trees.Records()
    if layout is GroupLayout.LEGACY:
        trees.legacy_unit(records, "debug", HASH)
        records.add(f"debug/.fingerprint/q-{HASH}/bin-p")
    else:
        trees.per_unit(records, "debug", HASH)
    return records


def test_one_recent_source_keeps_a_group() -> None:
    """``INV-last-use``: each source alone keeps it; each is tried by name."""
    drawn: set[tuple[GroupLayout, str]] = set()
    sources = [(layout, name) for layout, names in SOURCES.items() for name in names]

    @settings(max_examples=150)
    @given(source=st.sampled_from(sources), age=st.integers(0, 2 * 86400 - 1))
    def one_recent_time_keeps_a_group(
        source: tuple[GroupLayout, str], age: int
    ) -> None:
        """Make one time recent."""
        layout, name = source
        drawn.add(source)
        records = _old_group(layout)
        assert _is_eligible(records), "an old group was kept"

        path, field = SOURCES[layout][name]
        records.change(path.format(h=HASH), **{field: trees.NOW_NS - age * 10**9})

        assert not _is_eligible(records), f"{name} did not keep the group"

    for source in sources:
        named = example(source=source, age=0)
        one_recent_time_keeps_a_group = named(one_recent_time_keeps_a_group)

    one_recent_time_keeps_a_group()

    assert drawn == set(sources), f"never drawn: {set(sources) - drawn}"


def test_times_outside_the_evidence_keep_nothing() -> None:
    """Legacy outputs and what lies below ``out`` date no group."""
    for layout, paths in SILENT.items():
        for path in paths:
            records = _old_group(layout)
            records.change(path, atime_ns=trees.NOW_NS, mtime_ns=trees.NOW_NS)

            assert _is_eligible(records), f"{path} kept the group"


# Names the collector drops or treats as containers elsewhere in a target.
NAMES = ("doc", "examples", "incremental", "build", "deps", ".fingerprint")
# Where a directory can lie inside a member: ``{p}`` is a profile, ``{h}`` a hash.
MEMBERS = {
    GroupLayout.LEGACY: (
        "{p}/.fingerprint/p-{h}",
        "{p}/build/p-{h}",
        "{p}/deps/p-{h}.d",
        "{p}/native/p-{h}",
        "{p}/p-{h}",
    ),
    GroupLayout.PER_UNIT: (
        "{p}/build/p/{h}/fingerprint",
        "{p}/build/p/{h}/out",
        "{p}/build/p/{h}/run",
    ),
}


# Names that mark a target, or a removal from one, wherever they lie.
MARKS = (".rustc_info.json", "CACHEDIR.TAG", f"{HOLDING_PREFIX}1")


def _mark(directory: Path, name: str) -> None:
    """Put a mark into a directory; a holding one is complete and not empty."""
    path = directory / name
    if not name.startswith(HOLDING_PREFIX):
        path.touch()
        return
    path.mkdir()
    (path / MARKER_NAME).write_bytes(marker_text(path))
    (path / "held").touch()


def _marked(
    target: Path, unit: tuple[str, GroupLayout], inner: list[str], place: int
) -> Path:
    """Choose a directory strictly inside one member of a written unit.

    Returns
    -------
    pathlib.Path
        The member, or a directory of its chain, as ``place`` picks them.
    """
    profile, layout = unit
    number = str(list(GroupLayout).index(layout)) * 16
    member = MEMBERS[layout][place % len(MEMBERS[layout])]
    depth = place % (len(inner) + 1)
    return target.joinpath(member.format(p=profile, h=number), *inner[:depth])


def _written(target: Path, unit: tuple[str, GroupLayout], inner: list[str]) -> set[str]:
    """Write one unit, with a chain of named directories inside each member.

    Returns
    -------
    set[str]
        The members written, relative to the target.
    """
    profile, layout = unit
    number = str(list(GroupLayout).index(layout)) * 16
    for member in MEMBERS[layout]:
        directory = target / member.format(p=profile, h=number)
        directory.joinpath(*inner).mkdir(parents=True, exist_ok=True)
        (directory / "lib-p").touch()
        (directory.joinpath(*inner) / "file").touch()
    return {member.format(p=profile, h=number) for member in MEMBERS[layout]}


def _independent(target: Path, roots: tuple[str, ...]) -> set[str]:
    """List the roots and everything below them without the collector.

    Returns
    -------
    set[str]
        Paths relative to the target.
    """
    found = [target / root for root in roots]
    found += [path for root in found for path in root.rglob("*")]
    return {path.relative_to(target).as_posix() for path in found}


def _assert_walk(
    target: Path,
    made: dict[tuple[str, GroupLayout], set[str]],
    listings: tuple[Listing, ...],
) -> None:
    """Check each listing against a fresh independent filesystem walk."""
    assert {(g.profile, g.layout) for g in listings} == set(made), "a group"
    listed = {m.relative_path for g in listings for m in g.members}
    assert set[str]().union(*made.values()) <= listed, "in no group"
    for listing in listings:
        listed = {member.relative_path for member in listing.members}
        assert listed == _independent(target, listing.roots), "lost"


def test_every_member_of_a_walked_group_is_listed() -> None:
    """``INV-confined`` on disk: the collector loses nothing inside a member.

    Each name must have been drawn inside a member. A mark inside a member,
    at any depth, keeps its whole group.
    """
    drawn: set[str] = set()
    profiles = st.sampled_from(["debug", "tri/release"])
    unit = st.tuples(profiles, st.sampled_from(list(GroupLayout)))

    @settings(max_examples=60)
    @given(
        units=st.sets(unit, min_size=1, max_size=3),
        inner=st.lists(st.sampled_from(NAMES), min_size=1, max_size=3),
        mark=st.none() | st.tuples(st.sampled_from(MARKS), st.integers(0, 99)),
    )
    @example(units={("tri/release", GroupLayout.LEGACY)}, inner=["doc"], mark=None)
    @example(
        units={("debug", GroupLayout.PER_UNIT)},
        inner=["doc"],
        mark=("CACHEDIR.TAG", 3),
    )
    def a_walked_group_lists_every_member(
        units: set[tuple[str, GroupLayout]],
        inner: list[str],
        mark: tuple[str, int] | None,
    ) -> None:
        """Walk what was written and compare each group with its roots."""
        drawn.update(inner)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            made = {unit: _written(target, unit, inner) for unit in units}
            if mark:
                marked = sorted(units)[mark[1] % len(units)]
                _mark(_marked(target, marked, inner, mark[1]), mark[0])
                del made[marked]
            listings = trees.walked(target).listings

            _assert_walk(target, made, listings)

    for name in NAMES:
        named = example(
            units={("debug", GroupLayout.PER_UNIT)}, inner=[name], mark=None
        )
        a_walked_group_lists_every_member = named(a_walked_group_lists_every_member)

    a_walked_group_lists_every_member()

    assert drawn == set(NAMES), f"never drawn: {set(NAMES) - drawn}"
