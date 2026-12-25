"""ADR 001 A3's removal invariants over generated link groups and intruders.

Each case is up to six files in one unit, linked into groups, some in the
fingerprint directory, with at most one intruder acting at one step of the
removal. The fixed schedules are in ``test_removal_interleavings.py``.
"""

import os
import tempfile
from pathlib import Path

import removal_harness as harness
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

LOCK = ".cargo-lock"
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
    (unit / "fp").mkdir(parents=True)
    first: dict[int, Path] = {}
    names = []
    for index, (content, fingerprint) in enumerate(members):
        name = f"fp/m{index}" if fingerprint else f"m{index}"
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


def _run(
    profile: Path,
    members: list[tuple[int, bool]],
    intruder: tuple[int, int, str] | None,
    listed: list[int],
) -> tuple[list[str], list[str], list[str], list[tuple[int, str]]]:
    """Remove a generated unit, letting the intruder act at its step.

    Returns
    -------
    tuple[list[str], list[str], list[str], list[tuple[int, str]]]
        The names, those removed, the step callbacks' names, and the step and
        member at which the intruder acted, if it did.
    """
    (profile / LOCK).touch()
    unit = profile / "unit"
    names = _build(unit, members)
    steps: list[str] = []
    acted: list[tuple[int, str]] = []

    def step(_: str, name: str) -> None:
        """Act once, at the chosen step, on a member that is still there."""
        if intruder and len(steps) == intruder[0]:
            target = names[intruder[1] % len(names)]
            if (unit / target).exists():
                _intrude(unit, target, intruder[2])
                acted.append((len(steps), target))
        steps.append(name)

    with harness.held_unit(profile, unit, [LOCK]) as held:
        found = harness.manifest(held.directory)
        # A manifest may list its members in any order.
        manifest = {names[i]: found[names[i]] for i in listed if i < len(names)}
        removed = harness.remove_members(held, manifest, step, fingerprint="fp")
    return names, removed, steps, acted


@settings(max_examples=200, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(members=MEMBERS, intruder=INTRUDERS, listed=st.permutations(range(6)))
def test_removal_keeps_its_invariants(
    members: list[tuple[int, bool]],
    intruder: tuple[int, int, str] | None,
    listed: list[int],
) -> None:
    """Changed files survive; outputs go first; shared fingerprints are refused."""
    with tempfile.TemporaryDirectory() as directory:
        names, removed, steps, acted = _run(Path(directory), members, intruder, listed)

    groups: dict[int, set[str]] = {}
    for name, (content, _) in zip(names, members, strict=True):
        groups.setdefault(content, set()).add(name)
    if any(len(g) > 1 and any("fp/" in n for n in g) for g in groups.values()):
        assert not removed, "a unit with a shared fingerprint file was touched"
        return
    in_fingerprint = [name.startswith("fp/") for name in removed]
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
