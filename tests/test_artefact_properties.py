"""Properties of grouping and last use over generated targets."""

import tempfile
from pathlib import Path

import artefact_trees as trees
from hypothesis import example, given, settings
from hypothesis import strategies as st

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup.artefact_layout import find_groups
from rust_cleanup.artefact_manifest import manifest_of
from rust_cleanup.artefact_vocabulary import GroupLayout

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
        for g in find_groups(trees.DEVICE, records.found.values()).listings
    }


def test_every_group_holds_exactly_what_it_was_built_from() -> None:
    """``INV-confined``: nothing outside a unit's positions is its member.

    Orphans, other names, a nested root, and a layout too deep lie beside every
    unit; each ruin, and each way of barring a container, must have been drawn.
    """
    drawn: set[str] = set()

    @settings(max_examples=200, deadline=None)
    @given(units=trees.units())
    def the_groups_are_those_built(units: list[trees.Unit]) -> None:
        """Compare what is found with what was built."""
        built = trees.build(units)
        drawn.update(built.kept)

        assert _groups(built.records) == built.groups, "not what was built"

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
    (listing,) = find_groups(trees.DEVICE, records.found.values()).listings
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
    """``INV-last-use``: each source alone keeps it; each must be drawn."""
    drawn: set[tuple[GroupLayout, str]] = set()
    sources = [(layout, name) for layout, names in SOURCES.items() for name in names]

    @settings(max_examples=150, deadline=None)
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


def test_every_member_of_a_walked_group_is_listed() -> None:
    """``INV-confined`` on disk: the collector loses nothing inside a member.

    Each name must have been drawn inside a member.
    """
    drawn: set[str] = set()
    profiles = st.sampled_from(["debug", "tri/release"])
    unit = st.tuples(profiles, st.sampled_from(list(GroupLayout)))

    @settings(max_examples=60, deadline=None)
    @given(
        units=st.sets(unit, min_size=1, max_size=3),
        inner=st.lists(st.sampled_from(NAMES), min_size=1, max_size=3),
    )
    @example(units={("tri/release", GroupLayout.LEGACY)}, inner=["doc"])
    def a_walked_group_lists_every_member(
        units: set[tuple[str, GroupLayout]], inner: list[str]
    ) -> None:
        """Walk what was written and compare each group with its roots."""
        drawn.update(inner)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            made = set[str]()
            for written in units:
                made |= _written(target, written, inner)
            listings = trees.walked(target).listings

            assert {(g.profile, g.layout) for g in listings} == units, "a group"
            listed = {m.relative_path for g in listings for m in g.members}
            assert made <= listed, "written and in no group"
            for listing in listings:
                listed = {member.relative_path for member in listing.members}
                assert listed == _independent(target, listing.roots), "lost"

    a_walked_group_lists_every_member()

    assert drawn == set(NAMES), f"never drawn: {set(NAMES) - drawn}"
