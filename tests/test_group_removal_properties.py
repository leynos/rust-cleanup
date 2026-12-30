"""ADR 001 A3's removal invariants over generated link groups and intruders.

Each case is up to six files in one unit, linked into groups, some in the
fingerprint directory, with at most one intruder acting before one unlink of the
production remover. The fixed schedules are in
``test_removal_interleavings.py``.
"""

import dataclasses
import os
import tempfile
import typing as typ
from pathlib import Path, PurePosixPath

import group_removal_support as removal
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from profile_guard_support import held_guard

from rust_cleanup.group_removal import remove_group

if typ.TYPE_CHECKING:
    from rust_cleanup.group_relisting import CheckedGroup

# (which file holds its content, whether it is a fingerprint file), per member.
MEMBERS = st.lists(st.tuples(st.integers(0, 5), st.booleans()), min_size=1, max_size=6)
INTRUDERS = st.none() | st.tuples(
    st.integers(0, 6),  # the step callback at which to act
    st.integers(0, 5),  # the member to act on
    st.sampled_from(["rewrite", "replace", "link"]),
)


def _build(unit: Path, members: list[tuple[int, bool]]) -> list[str]:
    """Write the unit: members with the same number share an inode.

    Returns
    -------
    list[str]
        Their names, relative to the unit.
    """
    (unit / "fingerprint").mkdir(parents=True)
    first: dict[int, Path] = {}
    names = []
    for index, (content, fingerprint) in enumerate(members):
        name = f"fingerprint/m{index}" if fingerprint else f"m{index}"
        if content in first:
            (unit / name).hardlink_to(first[content])
        else:
            (unit / name).write_text("built", "utf-8")
            first[content] = unit / name
        names.append(name)
    return names


def _intrude(unit: Path, name: str, action: str) -> None:
    """Change a member as a build that takes no lock might."""
    path = unit / name
    before = path.stat()
    # Change times move in ticks: wait for the next, so the change can be seen.
    clock = unit.parent / "clock"
    clock.touch()
    while clock.stat().st_ctime_ns <= before.st_ctime_ns:
        clock.touch()
    match action:
        case "link":
            (unit.parent / "outside").hardlink_to(path)
        case "replace":
            (unit.parent / "new").write_text("newer", "utf-8")
            (unit.parent / "new").replace(path)
        case _:
            path.write_text("other", "utf-8")
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))


def _shuffled(checked: CheckedGroup, listed: list[int]) -> CheckedGroup:
    """Give the members in another order, as a listing may.

    Returns
    -------
    CheckedGroup
        The same group.
    """
    found = checked.listing.members
    shuffled = [found[i] for i in listed if i < len(found)]
    shuffled += [m for m in found if m not in shuffled]
    listing = checked.listing.__replace__(members=tuple(shuffled))
    return checked.__replace__(listing=listing)


@dataclasses.dataclass(frozen=True, slots=True)
class _Confinement:
    """Observe actual unlink parents and independent, deliberately unlisted files."""

    allowed: set[tuple[int, int, str]]
    protected: dict[Path, tuple[int, int, bytes]]
    observed: list[tuple[int, int, str]] = dataclasses.field(default_factory=list)

    @classmethod
    def capture(cls, unit: Path, names: list[str]) -> typ.Self:
        """Create private same-basename sentinels after the checked listing.

        Returns
        -------
        Self
            An oracle independent of the remover's reported completion list.
        """
        allowed = set()
        for name in names:
            status = (unit / name).parent.stat()
            allowed.add((status.st_dev, status.st_ino, Path(name).name))
        protected = {}
        for parent in (unit, unit / "fingerprint", unit.parent, unit.parents[2]):
            directory = parent / "unlisted"
            directory.mkdir(mode=0o700)
            for name in names:
                path = directory / Path(name).name
                path.write_bytes(b"unlisted sentinel")
                status = path.stat()
                protected[path] = (status.st_dev, status.st_ino, path.read_bytes())
        return cls(allowed, protected)

    def observe(self, directory: int, name: str) -> None:
        """Record the actual parent descriptor used by the unlink adapter."""
        status = os.fstat(directory)
        self.observed.append((status.st_dev, status.st_ino, name))

    def check(self) -> None:
        """Check original parent identities and all independently retained files."""
        assert set(self.observed) <= self.allowed, "unlink used an unlisted parent"
        for path, (device, inode, content) in self.protected.items():
            assert path.exists(), "an unlisted sentinel was removed"
            status = path.stat()
            assert (status.st_dev, status.st_ino) == (device, inode), (
                "an unlisted sentinel was replaced"
            )
            assert path.read_bytes() == content, "an unlisted sentinel was rewritten"


def _run(
    target: Path,
    members: list[tuple[int, bool]],
    intruder: tuple[int, int, str] | None,
    listed: list[int],
) -> tuple[list[str], list[str], list[str], list[tuple[int, str]]]:
    """Remove a generated unit, letting the intruder act at its step.

    Returns
    -------
    tuple[list[str], list[str], list[str], list[tuple[int, str]]]
        The names, the files removed, the names unlinked at each step, and the
        step and member at which the intruder acted, if it did.
    """
    unit = removal.make_unit(target) / "unit"
    (unit / "output").unlink()
    names = _build(unit, members)
    steps: list[str] = []
    acted: list[tuple[int, str]] = []

    def step(args: tuple[object, ...]) -> None:
        """Act once, before the chosen unlink, on a member that is there."""
        if intruder and len(steps) == intruder[0]:
            victim = names[intruder[1] % len(names)]
            if (unit / victim).exists():
                _intrude(unit, victim, intruder[2])
                acted.append((len(steps), victim))
        final = str(args[0])
        steps.append(next(n for n in names if n.rpartition("/")[2] == final))

    actual_unlink = os.unlink

    def watched(name: str, *, dir_fd: int) -> None:
        """Observe the actual syscall parameters and preserve the intruder schedule."""
        oracle.observe(dir_fd, name)
        step((name,))
        actual_unlink(name, dir_fd=dir_fd)

    completed: list[PurePosixPath] = []
    with held_guard(target) as held, pytest.MonkeyPatch.context() as patch:
        checked = removal.listed(held)
        oracle = _Confinement.capture(unit, names)
        patch.setattr(os, "unlink", watched)
        remove_group(_shuffled(checked, listed), completed)
    oracle.check()
    removed = [name for name in steps if not (unit / name).exists()]
    assert set(removed) == set(removal.gone(completed)) & set(names), (
        "reported removals disagree with the independent filesystem observation"
    )
    return names, removed, steps, acted


@settings(max_examples=200, suppress_health_check=[HealthCheck.too_slow])
@given(members=MEMBERS, intruder=INTRUDERS, listed=st.permutations(range(6)))
def test_removal_keeps_its_invariants(
    members: list[tuple[int, bool]],
    intruder: tuple[int, int, str] | None,
    listed: list[int],
) -> None:
    """Changed files survive; outputs go first; shared fingerprints are refused."""
    with tempfile.TemporaryDirectory() as directory:
        names, removed, steps, acted = _run(
            Path(directory) / "target", members, intruder, listed
        )

    groups: dict[int, set[str]] = {}
    for name, (content, _) in zip(names, members, strict=True):
        groups.setdefault(content, set()).add(name)
    if any(len(g) > 1 and any("fingerprint/" in n for n in g) for g in groups.values()):
        assert not removed, "a unit with a shared fingerprint file was touched"
        return
    in_fingerprint = [name.startswith("fingerprint/") for name in removed]
    assert in_fingerprint == sorted(in_fingerprint), f"order: {removed}"
    if not acted:
        # Only here: inside a group's window a change is not seen (A3).
        assert sorted(removed) == sorted(names), "stopped with no intruder"
        return
    at, target = acted[0]
    group = next(g for g in groups.values() if target in g)
    # A group is checked in full just before its first member's step.
    checked = [i for i, name in enumerate(steps) if name in group]
    if not checked or at < checked[0]:
        assert not group & set(removed), f"removed {group} changed before check"


@pytest.mark.parametrize(
    "members",
    [[(0, False), (1, True)], [(0, True), (1, False)]],
    ids=["output-first-input", "fingerprint-first-input"],
)
def test_confinement_oracle_observes_actual_positive_removal(
    members: list[tuple[int, bool]],
) -> None:
    """Independent sentinels cannot make universal refusal a successful test."""
    with tempfile.TemporaryDirectory() as directory:
        names, removed, steps, acted = _run(
            Path(directory) / "target", members, None, [0, 1]
        )
    assert sorted(names) == sorted(removed) == sorted(steps), (
        "the positive control reclaimed no known files"
    )
    assert not acted, "the positive control unexpectedly used an intruder"


@pytest.mark.parametrize("action", ["rewrite", "replace", "link"])
def test_confinement_oracle_reaches_each_intruder(action: str) -> None:
    """Each intentional listed-member change actually reaches the unlink window."""
    with tempfile.TemporaryDirectory() as directory:
        _, _, steps, acted = _run(
            Path(directory) / "target", [(0, False), (1, True)], (0, 0, action), [0, 1]
        )
    assert acted == [(0, "m0")], "the intended intruder never acted"
    assert steps, "the schedule never reached an actual unlink"
