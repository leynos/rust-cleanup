"""What an attempt must leave, over drawn neighbours and changes.

A built unit is planned among other units and files that are not its own, some
change is made after the target's checks, and the production guard, listing and
remover run. The names that may go are written by hand in ``attempt_support``;
everything else, inside the target and outside it, must be as it was.
"""

import os
import stat
import tempfile
import typing as typ
from pathlib import Path

import pytest
import relisting_support as planning
from attempt_support import ORDER, Disturbed
from attempt_support import attempt as _attempt
from group_removal_support import later_tick
from hypothesis import example, given, settings
from hypothesis import strategies as st
from relisting_support import HASH

from rust_cleanup.artefact_vocabulary import GroupLayout, GroupState
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_attempt import Stops

if typ.TYPE_CHECKING:
    from rust_cleanup.artefact_contracts import ArtefactGroup, GroupDisposition

# Where a unit's own record and outputs lie, by layout.
FINGERPRINT: typ.Final = {
    GroupLayout.LEGACY: f"debug/.fingerprint/p-{HASH}",
    GroupLayout.PER_UNIT: f"debug/build/p/{HASH}/fingerprint",
}
OUTPUT: typ.Final = {
    GroupLayout.LEGACY: f"debug/build/p-{HASH}/out",
    GroupLayout.PER_UNIT: f"debug/build/p/{HASH}/out",
}
# Other units, one of them with a hash that differs in its last character.
NEIGHBOURS = st.sets(
    st.tuples(
        st.sampled_from([f"{HASH[:-1]}0", "f" * 16]),
        st.sampled_from(["debug", "release"]),
    ),
    max_size=3,
)
# Files no unit owns: an uplifted copy and names that only resemble the unit's.
UNOWNED = st.sets(
    st.sampled_from([
        "debug/p",
        "debug/deps/notes.txt",
        f"debug/deps/libp-{HASH}x.rlib",
        "debug/build/keep",
    ])
)


def _in(directory: str, target: Path) -> Path:
    """Name a path of the target.

    Returns
    -------
    pathlib.Path
        Below ``target``.
    """
    return target / directory


def _added(target: Path, layout: GroupLayout) -> None:
    """Write a file the plan did not see, inside the unit."""
    (_in(OUTPUT[layout], target) / "extra").write_text("later", "utf-8")


def _first_output(target: Path, layout: GroupLayout) -> Path:
    """Name the first output removal would take.

    Returns
    -------
    pathlib.Path
        The file.
    """
    return target / ORDER[layout][0]


def _touched(target: Path, layout: GroupLayout) -> None:
    """Move an output's access time, as a read does."""
    path = _first_output(target, layout)
    found = path.stat()
    os.utime(path, ns=(found.st_atime_ns + 1_000_000_000, found.st_mtime_ns))


def _record_read(target: Path, layout: GroupLayout) -> None:
    """Move a fingerprint file's access time: the unit's last use."""
    path = _in(FINGERPRINT[layout], target) / "lib-p"
    found = path.stat()
    os.utime(path, ns=(found.st_atime_ns + 1_000_000_000, found.st_mtime_ns))


def _rewritten(target: Path, layout: GroupLayout) -> None:
    """Write other bytes of the same length to an output."""
    _first_output(target, layout).write_bytes(b"y")


def _linked_away(directory: str, target: Path) -> None:
    """Move a directory out of the target and leave a link to it."""
    moved = target.parent / "outside" / "moved"
    (target / directory).rename(moved)
    (target / directory).symlink_to(moved)


def _outputs_linked_away(target: Path, layout: GroupLayout) -> None:
    """Swap the output directory for a link out of the target."""
    _linked_away(OUTPUT[layout], target)


def _record_linked_away(target: Path, layout: GroupLayout) -> None:
    """Swap the fingerprint directory for a link out of the target."""
    _linked_away(FINGERPRINT[layout], target)


def _second_name(target: Path, layout: GroupLayout) -> None:
    """Give a fingerprint file another name outside the target."""
    record = _in(FINGERPRINT[layout], target) / "lib-p"
    (target.parent / "outside" / "record").hardlink_to(record)


def _elsewhere(target: Path, _layout: GroupLayout) -> None:
    """Change the target where the unit is not."""
    (target / "later.txt").write_text("later", "utf-8")


def _nothing(_target: Path, _layout: GroupLayout) -> None:
    """Change nothing."""


# Each change, and whether the unit still goes.
CHANGES: typ.Final = {
    "none": (_nothing, True),
    "elsewhere": (_elsewhere, True),
    "added-inside": (_added, False),
    "touched-output": (_touched, False),
    "record-read": (_record_read, False),
    "rewritten-output": (_rewritten, False),
    "outputs-linked-away": (_outputs_linked_away, False),
    "record-linked-away": (_record_linked_away, False),
    "second-name": (_second_name, False),
}


def _unread(path: Path) -> bytes:
    """Read a file without moving its access time, which is the unit's last use.

    Returns
    -------
    bytes
        Its contents.
    """
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOATIME), "rb") as file:
        return file.read()


def _everything(root: Path) -> dict[str, tuple[int, int, bytes]]:
    """Record every entry below ``root``, following no link.

    Returns
    -------
    dict[str, tuple[int, int, bytes]]
        Path to type, inode, and a file's bytes or a link's text.
    """
    seen = {}
    for path in root.rglob("*"):
        found = path.lstat()
        held = b""
        if stat.S_ISLNK(found.st_mode):
            held = os.fsencode(path.readlink())
        elif stat.S_ISREG(found.st_mode):
            held = _unread(path)
        kind = stat.S_IFMT(found.st_mode)
        seen[path.relative_to(root).as_posix()] = (kind, found.st_ino, held)
    return seen


class Drawn(typ.NamedTuple):
    """What surrounds the unit."""

    layout: GroupLayout
    neighbours: set[tuple[str, str]]
    unowned: set[str]
    linked_outputs: bool
    alias: int | None


def _build(root: Path, drawn: Drawn) -> ArtefactGroup:
    """Write the unit and its surroundings, and plan it.

    Returns
    -------
    ArtefactGroup
        The unit's group.
    """
    target = root / "target"
    planning.write_unit(target, drawn.layout)
    for unit_hash, profile in drawn.neighbours:
        planning.write_unit(target, drawn.layout, profile, unit_hash)
    for name in ("CACHEDIR.TAG", *drawn.unowned):
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_text("kept", "utf-8")
    (root / "outside").mkdir()
    # Either output may have an uplifted alias, independently of whether
    # both owned outputs share an inode and must be removed as one link group.
    first, second = (target / name for name in ORDER[drawn.layout][:2])
    if drawn.linked_outputs:
        second.unlink()
        second.hardlink_to(first)
    if drawn.alias is not None:
        (root / "outside" / "alias").hardlink_to((first, second)[drawn.alias])
    assert first.samefile(second) == drawn.linked_outputs, drawn
    alias = root / "outside" / "alias"
    assert alias.exists() == (drawn.alias is not None), drawn
    if drawn.alias is not None:
        assert alias.samefile((first, second)[drawn.alias]), drawn
    (group,) = (
        found
        for found in planning.planned(target, planning.invocation())
        if (found.hash, found.profile.as_posix()) == (HASH, "debug")
    )
    return group


@pytest.mark.parametrize("change", CHANGES)
@settings(max_examples=12, deadline=None)
@given(
    drawn=st.builds(
        Drawn,
        st.sampled_from(list(ORDER)),
        NEIGHBOURS,
        UNOWNED,
        st.booleans(),
        st.none() | st.integers(0, 1),
    ),
)
# Named examples reach both linked outputs and independent aliases.
@example(
    drawn=Drawn(GroupLayout.LEGACY, set(), set(), linked_outputs=False, alias=None)
)
@example(drawn=Drawn(GroupLayout.PER_UNIT, set(), set(), linked_outputs=False, alias=0))
@example(
    drawn=Drawn(
        GroupLayout.LEGACY,
        {(f"{HASH[:-1]}0", "debug")},
        {"debug/p"},
        linked_outputs=True,
        alias=1,
    )
)
@example(
    drawn=Drawn(
        GroupLayout.PER_UNIT,
        {("f" * 16, "debug")},
        {"debug/p"},
        linked_outputs=True,
        alias=1,
    )
)
def test_only_the_units_own_names_ever_go(change: str, drawn: Drawn) -> None:
    """A disturbed unit loses nothing; an undisturbed one loses itself alone."""
    disturb, goes = CHANGES[change]
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        group = _build(root, drawn)
        after_change: list[dict[str, tuple[int, int, bytes]]] = []

        def intrude() -> None:
            """Change the tree, then note it as the attempt finds it."""
            # Within the tick of the unit's writing a change leaves no trace.
            later_tick(root / "clock", _first_output(group.target, drawn.layout))
            disturb(group.target, drawn.layout)
            after_change.append(_everything(root))

        records: list[GroupDisposition] = []
        answer = _attempt(
            group,
            [],
            Disturbed(before_guard=intrude, remove_for_real=True, kept=records.append),
        )
        expected = after_change[0]
        (record,) = records
        assert record.group == group, "wrong unit"
        if goes:
            assert record.state is GroupState.COMPLETED, "missing completion"
            owned = {f"target/{name}" for name in ORDER[drawn.layout]}
            assert owned <= expected.keys(), "incomplete positive control"
            assert sorted(
                f"target/{name}" for name in record.completed_members
            ) == sorted(owned), "incorrect members"
            expected = {
                name: found for name, found in expected.items() if name not in owned
            }

        assert _everything(root) == expected, "something else went or changed"
    assert answer[1] is Stops.NOTHING or not goes, "stopped"
    assert (answer[0] is None) is goes, answer
    assert answer[0] in {None, Reason.REVALIDATION_CHANGED}, answer
