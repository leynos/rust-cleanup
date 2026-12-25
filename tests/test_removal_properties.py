"""Recognition and recovery hold for generated markers, layouts and stops."""

import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from removal_support import (
    Fault,
    Killed,
    contents,
    held,
    record_order,
    stop_at,
)
from test_freeing import LAYOUTS, NAMES, TRIPLES

from rust_cleanup.freeing import free_rebuildable_space
from rust_cleanup.holding import HOLDING_PREFIX, MARKER_NAME, is_holding, marker_text
from rust_cleanup.removal import delete_directory

_SUFFIXES = st.text("0123456789abcdefgxyz-_.", max_size=20)
_PREFIXES = st.sampled_from([HOLDING_PREFIX, ".rust-cleanup-", "removing-", ""])


@st.composite
def _markers(draw: st.DrawFn) -> tuple[str, bytes]:
    """Draw a directory name and marker bytes, often nearly right.

    Returns
    -------
    tuple[str, bytes]
        The name and what its marker holds.
    """
    name = draw(_PREFIXES) + draw(_SUFFIXES) + "d"
    right = marker_text(Path(name))
    content = draw(
        st.one_of(
            st.just(right),
            st.integers(0, len(right) - 1).map(lambda cut: right[:cut]),
            st.binary(max_size=8).map(lambda more: right + more),
            st.binary(max_size=80),
        )
    )
    return name, content


# Each example does real file work, so wall-clock deadlines would only flake.
@given(drawn=_markers())
@settings(deadline=None, max_examples=60)
def test_only_a_complete_marker_under_the_prefix_is_ours(
    drawn: tuple[str, bytes],
) -> None:
    """Any other bytes or name is somebody else's."""
    name, content = drawn
    with tempfile.TemporaryDirectory() as temporary:
        holding = Path(temporary) / name
        holding.mkdir()
        (holding / MARKER_NAME).write_bytes(content)

        ours = name.startswith(HOLDING_PREFIX) and content == marker_text(holding)

        assert is_holding(holding) is ours, f"{name!r} with {content!r}"


_ENTRIES = st.dictionaries(
    st.sampled_from([
        "debug",
        "release",
        "doc",
        "package",
        "notes",
        "tmp",
        MARKER_NAME,
    ]),
    st.lists(
        st.sampled_from([".fingerprint/a", "deps/a", "out/b", "c"]),
        max_size=3,
        unique=True,
    ),
    max_size=5,
)


def _build(target: Path, layout: dict[str, list[str]]) -> None:
    """Create the identity files and each entry, empty or not."""
    target.mkdir(mode=0o700)
    for name in ("CACHEDIR.TAG", ".rustc_info.json"):
        (target / name).touch()
    for entry, files in layout.items():
        if entry == MARKER_NAME and not files:
            (target / entry).write_text("theirs", encoding="utf-8")
            continue
        (target / entry).mkdir()
        for file in files:
            (target / entry / file).parent.mkdir(parents=True, exist_ok=True)
            (target / entry / file).touch()


def _assert_synced_before_deleting(target: Path, log: list[tuple[str, Path]]) -> None:
    """Fail on a held deletion that follows a move not yet synced."""
    synced: set[Path] = set()
    for step, path in log:
        match step:
            case "move":
                synced -= {target, path.parent}
            case "sync":
                synced.add(path)
            case _:
                holding = target / path.relative_to(target).parts[0]
                if holding.name.startswith(HOLDING_PREFIX) and path != holding:
                    assert {target, holding} <= synced, f"deleted early: {log}"


def _assert_whole(target: Path, before: set[str], layout: dict[str, list[str]]) -> None:
    """Fail when a visible entry has lost a file."""
    now = contents(target)
    for entry in layout:
        if (target / entry).exists():
            wanted = {path for path in before if path.startswith(f"{entry}/")}
            assert wanted <= now, f"{entry} is visible but partial"


@given(layout=_ENTRIES, data=st.data())
@settings(deadline=None, max_examples=25)
def test_a_removal_stopped_anywhere_can_be_finished(
    layout: dict[str, list[str]], data: st.DataObject
) -> None:
    """Entries are whole or absent, and nothing held goes before both syncs."""
    with tempfile.TemporaryDirectory() as temporary, pytest.MonkeyPatch.context() as mp:
        root = Path(temporary).resolve()
        count = Fault(Killed())
        _build(root / "count", layout)
        with mp.context() as patch:
            count.install(patch)
            delete_directory(root / "count")
        target = root / "target"
        _build(target, layout)
        before = contents(target)
        step = data.draw(st.integers(1, count.calls), label="stop")
        log = record_order(target, mp)

        stop_at(target, mp, Fault(Killed(), frozenset({step})))

        if target.exists():
            _assert_whole(target, before, layout)
            for holding in held(target):
                unmarked = {path.name for path in holding.iterdir()} - {MARKER_NAME}
                assert is_holding(holding) or not unmarked, "unrecognized content"
            delete_directory(target)
        assert not target.exists(), "a later run finishes"
        _assert_synced_before_deleting(target, log)


_GENERATED_PATHS = st.lists(
    st.lists(st.sampled_from([*NAMES, "out", "gen"]), min_size=1, max_size=4).map(
        "/".join
    ),
    min_size=1,
    max_size=4,
)


@given(
    triple=st.sampled_from(TRIPLES),
    profile=st.sampled_from(["debug", "release", "out"]),
    layout=st.sampled_from(sorted(LAYOUTS)),
    paths=_GENERATED_PATHS,
)
@settings(deadline=None, max_examples=40)
def test_making_room_leaves_any_generated_output_whole(
    triple: str, profile: str, layout: str, paths: list[str]
) -> None:
    """Whatever a build script calls its directories, they stay."""
    fingerprint, out = LAYOUTS[layout]
    below = f"{triple}{profile}/"
    with tempfile.TemporaryDirectory() as temporary:
        target = Path(temporary).resolve()
        (target / below / fingerprint).parent.mkdir(parents=True)
        (target / below / fingerprint).touch()
        for path in paths:
            (target / below / out / path).mkdir(parents=True, exist_ok=True)
            (target / below / out / path / "generated.rs").touch()
        generated = contents(target / below / out)

        free_rebuildable_space(target)

        assert contents(target / below / out) == generated, "OUT_DIR lost files"
        assert not (target / below / fingerprint).exists(), "the fingerprint goes"
