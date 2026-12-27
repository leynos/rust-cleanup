"""Each kind of entry that yields no group, with its reason (design §11.2)."""

import typing as typ

import artefact_trees as trees
import pytest

from rust_cleanup import artefact_layout
from rust_cleanup.artefact_vocabulary import FileType, GroupLayout, PreservationReason

HASH = "0" * 16
OTHER = "1" * 16


def _found(records: trees.Records) -> tuple[set[str], dict[str, str]]:
    """Group records.

    Returns
    -------
    tuple[set[str], dict[str, str]]
        The groups' hashes, and each preserved path with its reason.
    """
    layout = artefact_layout.find_groups(
        trees.DEVICE, records.found.values(), partial=False
    )
    return (
        {listing.hash for listing in layout.listings},
        {str(entry.relative_path): str(entry.reason) for entry in layout.preserved},
    )


def _both_layouts() -> trees.Records:
    """Build one good unit of each layout in ``debug``.

    Returns
    -------
    trees.Records
        The records.
    """
    records = trees.Records()
    trees.legacy_unit(records, "debug", HASH)
    trees.per_unit(records, "debug", OTHER)
    return records


def test_a_direct_a_custom_and_a_triple_profile_are_grouped() -> None:
    """Profile names are free; a target-specific profile is one level down."""
    records = trees.Records()
    for number, profile in enumerate(("debug", "bench-opt", "tri/release")):
        trees.legacy_unit(records, profile, str(number) * 16)

    hashes, preserved = _found(records)

    assert hashes == {"0" * 16, "1" * 16, "2" * 16}, preserved
    assert not preserved, preserved


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        (f"debug/deps/libghost-{'2' * 16}.rlib", "orphan-entry"),
        (f"debug/stray-{'2' * 16}", "orphan-entry"),
        ("debug/deps/unhashed", "unrecognized-name"),
        ("debug/.fingerprint/unhashed", "unrecognized-name"),
        ("debug/build/unhashed", "unrecognized-name"),
        (f"debug/build/p/{'f' * 15}", "unrecognized-name"),
        ("too/deep", "unsupported-layout"),
    ],
)
def test_an_entry_outside_the_grouping_is_kept(path: str, reason: str) -> None:
    """Both layouts' groups stand, and the entry is named with its reason."""
    records = _both_layouts()
    records.add(path)
    if path == "too/deep":
        trees.legacy_unit(records, "too/deep/debug", "3" * 16)
        path = "too"

    hashes, preserved = _found(records)

    assert hashes == {HASH, OTHER}, preserved
    assert preserved[path] == reason, preserved


def _empty_legacy(records: trees.Records) -> None:
    """Empty the legacy fingerprint directory."""
    records.drop_below(f"debug/.fingerprint/p-{HASH}")


def _second_empty_fingerprint(records: trees.Records) -> None:
    """Add a second, empty fingerprint of the same hash."""
    records.add(f"debug/.fingerprint/q-{HASH}", FileType.DIRECTORY)


def _empty_unit(records: trees.Records) -> None:
    """Empty the unit's fingerprint directory."""
    records.drop_below(f"debug/build/p/{OTHER}/fingerprint")


def _unknown_in_unit(records: trees.Records) -> None:
    """Put an unknown entry in the unit."""
    records.add(f"debug/build/p/{OTHER}/extra")


def _ambiguous(records: trees.Records) -> None:
    """Make the hashed ``build`` child hold a per-unit directory too."""
    records.add(f"debug/build/p-{HASH}/{'3' * 16}/fingerprint/lib-p")


RUINS = {
    "empty": _empty_legacy,
    "second-empty": _second_empty_fingerprint,
    "empty-unit": _empty_unit,
    "unknown-entry": _unknown_in_unit,
    "ambiguous": _ambiguous,
}


@pytest.mark.parametrize(
    ("ruin", "lost", "path", "reason"),
    [
        ("empty", HASH, f"debug/deps/libp-{HASH}.rlib", "fingerprint-unknown"),
        (
            "second-empty",
            HASH,
            f"debug/.fingerprint/p-{HASH}",
            "fingerprint-unknown",
        ),
        ("empty-unit", OTHER, f"debug/build/p/{OTHER}", "fingerprint-unknown"),
        (
            "unknown-entry",
            OTHER,
            f"debug/build/p/{OTHER}",
            "unrecognized-unit-entry",
        ),
        ("ambiguous", HASH, f"debug/build/p-{HASH}", "ambiguous-build-entry"),
    ],
)
def test_a_doubtful_group_is_kept_whole(
    ruin: str, lost: str, path: str, reason: str
) -> None:
    """One doubt keeps every member of its group, and no other group."""
    records = _both_layouts()
    RUINS[ruin](records)

    hashes, preserved = _found(records)

    assert hashes == {HASH, OTHER} - {lost}, preserved
    assert preserved[path] == reason, preserved


@pytest.mark.parametrize(
    ("path", "lost"),
    [
        (f"debug/.fingerprint/p-{HASH}", HASH),
        (f"debug/.fingerprint/p-{HASH}/lib-p", HASH),
        (f"debug/build/p-{HASH}", HASH),
        (f"debug/build/p-{HASH}/out/generated", HASH),
        (f"debug/deps/libp-{HASH}.rlib", HASH),
        (f"debug/native/p-{HASH}", HASH),
        (f"debug/p-{HASH}.d", HASH),
        (f"debug/build/p/{OTHER}", OTHER),
        (f"debug/build/p/{OTHER}/fingerprint", OTHER),
        (f"debug/build/p/{OTHER}/out", OTHER),
        (f"debug/build/p/{OTHER}/out/libp.rlib", OTHER),
    ],
)
@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"file_type": FileType.LINK}, PreservationReason.MEMBER_LINK),
        ({"device": 2}, PreservationReason.MEMBER_OTHER_DEVICE),
    ],
    ids=["link", "other-device"],
)
def test_a_link_or_another_device_anywhere_keeps_the_group(
    path: str, lost: str, change: dict[str, typ.Any], reason: PreservationReason
) -> None:
    """At every position of either layout."""
    records = _both_layouts()
    if "file_type" in change:
        records.drop_below(path)
    records.change(path, **change)

    hashes, preserved = _found(records)

    assert hashes == {HASH, OTHER} - {lost}, preserved
    assert str(reason) in preserved.values(), preserved


@pytest.mark.parametrize(
    "path",
    ["debug", "tri", "tri/release", "debug/.fingerprint", "debug/build", "debug/deps"],
)
@pytest.mark.parametrize(
    "change",
    [{"file_type": FileType.LINK}, {"device": 2}],
    ids=["link", "other-device"],
)
def test_a_doubtful_container_is_named(path: str, change: dict[str, typ.Any]) -> None:
    """A link or another device at a container or profile position."""
    records = _both_layouts()
    trees.legacy_unit(records, "tri/release", "3" * 16)
    if "file_type" in change:
        records.drop_below(path)
    records.change(path, **change)

    _, preserved = _found(records)

    expected = "member-link" if "file_type" in change else "member-other-device"
    assert preserved[path] == expected, preserved


A, B, U = HASH, "2" * 16, OTHER
# The legacy entries outside every container, then what lies in each.
_LEGACY = {
    "": (f"p-{A}.d", f"p-{B}.d"),
    ".fingerprint": (f".fingerprint/p-{A}", f".fingerprint/p-{B}"),
    "build": (f"build/p-{A}",),
    "deps": (f"deps/libp-{A}.rlib",),
    "native": (f"native/p-{A}",),
}
# Per-unit units lie under ``build``; legacy ones can lie anywhere.
_PLANNED = {".fingerprint": {U}, "build": set[str](), "deps": {U}, "native": {U}}


@pytest.mark.parametrize("profile", ["debug", "tri/release"])
@pytest.mark.parametrize("container", _PLANNED)
@pytest.mark.parametrize(
    ("bar", "reason"),
    [
        ("marked", "nested-target-root"),
        ("link", "member-link"),
        ("other-device", "member-other-device"),
    ],
)
def test_an_unread_container_plans_nothing_that_could_lie_in_it(
    profile: str, container: str, bar: str, reason: str
) -> None:
    """``INV-read``: every legacy entry outside it is kept, none inside named."""
    records = trees.Records()
    trees.legacy_unit(records, profile, A)
    records.add(f"{profile}/.fingerprint/p-{B}/lib-p")
    records.add(f"{profile}/p-{B}.d")
    trees.per_unit(records, profile, U)
    trees.bar(records, f"{profile}/{container}", bar)

    hashes, preserved = _found(records)

    assert hashes == _PLANNED[container], preserved
    kept = [p for name, paths in _LEGACY.items() for p in paths if name != container]
    expected = {f"{profile}/{path}": reason for path in [container, *kept]}
    assert preserved == expected, "not what was kept"


def test_a_socket_among_the_members_keeps_the_group() -> None:
    """What is neither file, directory, nor link is not understood."""
    records = _both_layouts()
    records.add(f"debug/build/p/{OTHER}/out/socket", FileType.OTHER)

    hashes, preserved = _found(records)

    assert hashes == {HASH}, preserved


@pytest.mark.parametrize("root", ["nested", "tri/nested"])
def test_a_nested_target_root_is_not_searched(root: str) -> None:
    """Nothing at or beneath it is grouped."""
    records = _both_layouts()
    trees.legacy_unit(records, "tri/release", "3" * 16)
    records.add(f"{root}/.rustc_info.json")
    trees.legacy_unit(records, f"{root}/debug", "4" * 16)

    hashes, preserved = _found(records)

    assert "4" * 16 not in hashes, preserved
    assert preserved[root] == "nested-target-root", preserved


def test_a_build_entry_without_a_unit_name_makes_no_profile() -> None:
    """Design §11.2 asks for at least one per-unit group, under a hash."""
    records = trees.Records()
    records.add("debug/build/p/not-a-hash/fingerprint/lib-p")

    hashes, preserved = _found(records)

    assert not hashes, preserved
    assert preserved == {"debug": "unsupported-layout"}, preserved


def test_one_hash_in_two_layouts_is_two_groups() -> None:
    """A hash never joins across layouts."""
    records = trees.Records()
    trees.legacy_unit(records, "debug", HASH)
    trees.per_unit(records, "debug", HASH)

    layouts = [
        g.layout
        for g in artefact_layout.find_groups(
            1, records.found.values(), partial=False
        ).listings
    ]

    assert sorted(layouts) == sorted(GroupLayout), layouts


@pytest.mark.parametrize("name", [".rustc_info.json", "CACHEDIR.TAG", "holding"])
@pytest.mark.parametrize(
    ("root", "below", "kept"),
    [
        (f"debug/build/p-{HASH}", "out", HASH),
        (f"debug/build/p/{OTHER}", "out/deep", OTHER),
    ],
)
def test_a_target_inside_a_member_keeps_its_group(
    root: str, below: str, kept: str, name: str
) -> None:
    """Judged by name, at any depth; the other layout's group stands."""
    records = _both_layouts()
    if name == "holding":
        records.add(f"{root}/{below}/.rust-cleanup-removing-1", FileType.DIRECTORY)
    else:
        records.add(f"{root}/{below}/{name}")

    hashes, preserved = _found(records)

    assert hashes == {HASH, OTHER} - {kept}, preserved
    assert preserved[root] == "nested-target-root", preserved


@pytest.mark.parametrize(
    "mark", [".rustc_info.json", "CACHEDIR.TAG", ".rust-cleanup-removing-1"]
)
@pytest.mark.parametrize("container", [".fingerprint", "build", "deps", "native"])
def test_a_container_with_a_mark_keeps_the_groups_that_could_lie_in_it(
    container: str, mark: str
) -> None:
    """The marks that keep a member bar a container too."""
    records = _both_layouts()
    path = f"debug/{container}/{mark}"
    kind = FileType.DIRECTORY if mark.startswith(".rust-") else FileType.FILE
    records.add(path, kind)

    hashes, preserved = _found(records)

    assert hashes == (set() if container == "build" else {OTHER}), preserved
    if container != ".fingerprint":
        assert preserved[f"debug/{container}"] == "nested-target-root", preserved


@pytest.mark.parametrize("container", [".fingerprint", "build", "deps", "native"])
def test_a_plain_file_with_a_holding_name_bars_no_container(container: str) -> None:
    """Only a directory holds a removal; a file of that name marks nothing."""
    records = _both_layouts()
    records.add(f"debug/{container}/.rust-cleanup-removing-1")

    hashes, preserved = _found(records)

    assert hashes == {HASH, OTHER}, preserved


def test_a_target_triple_keeps_its_cache_marker() -> None:
    """Cargo writes ``CACHEDIR.TAG`` into ``<target>/<triple>``."""
    records = trees.Records()
    trees.legacy_unit(records, "tri/debug", HASH)
    records.add("tri/CACHEDIR.TAG")

    hashes, preserved = _found(records)

    assert hashes == {HASH}, preserved


@pytest.mark.parametrize(
    ("device", "partial"),
    [(trees.DEVICE, True), (None, False)],
    ids=["partial-walk", "no-device"],
)
def test_a_walk_that_cannot_vouch_for_its_entries_is_refused(
    device: int | None,
    partial: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - pytest
) -> None:
    """Either could show a group without all its members."""
    records = trees.Records()
    trees.per_unit(records, "debug", "0" * 16)

    with pytest.raises(ValueError, match="supplies no group"):
        artefact_layout.find_groups(device, records.found.values(), partial=partial)
