"""Properties of the corpus selection's age rule, beside the recorded trees.

Ages are whole seconds before ``now``; a negative age is a time in the future.
The expected answer comes from the generated ages alone (design §11.3: a unit
is selected when the age of its newest time is at least the limit).
"""

import dataclasses
import os
import tempfile
from pathlib import Path

import upstream_corpus_support as support
from hypothesis import example, given, settings
from hypothesis import strategies as st

DAY = 86400
LIMIT = support.CORPUS["stale_after_days"] * DAY
NOW = 1_800_000_000
AGES = st.one_of(
    st.sampled_from([LIMIT - 1, LIMIT, LIMIT + 1]), st.integers(-DAY, 3 * LIMIT)
)
OLD = st.integers(LIMIT, 3 * LIMIT)
# The directories of one unit alone, by layout: ``{h}`` is its hash.
OWN = {
    "legacy": (".fingerprint/a-{h}",),
    "per-unit": ("build/a/{h}", "build/a/{h}/fingerprint", "build/a/{h}/out"),
}


@dataclasses.dataclass(frozen=True, slots=True)
class Unit:
    """One unit: each fingerprint file's access and modification ages."""

    layout: str
    files: tuple[tuple[int, int], ...]
    directories: tuple[int, ...]

    def newest(self) -> int:
        """Find what dates the unit.

        Returns
        -------
        int
            The smallest age among its files and own directories.
        """
        return min(*(age for pair in self.files for age in pair), *self.directories)


def units(ages: st.SearchStrategy[int] = AGES) -> st.SearchStrategy[list[Unit]]:
    """Generate one to three units in either layout.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[list[Unit]]
        The units.
    """
    files = st.lists(st.tuples(ages, ages), min_size=1, max_size=3).map(tuple)
    unit = st.sampled_from(sorted(OWN)).flatmap(
        lambda layout: st.builds(
            Unit,
            st.just(layout),
            files,
            st.tuples(*(ages for _ in OWN[layout])),
        )
    )
    return st.lists(unit, min_size=1, max_size=3)


def _paths(unit: Unit, index: int) -> tuple[str, list[str], set[str]]:
    """Name a unit's fingerprint directory, outputs, and selected entries.

    Returns
    -------
    tuple[str, list[str], set[str]]
        Relative to the profile, and to the target for the selection.
    """
    h = f"{index:016x}"
    if unit.layout == "legacy":
        fingerprint, output = f".fingerprint/a-{h}", f"deps/liba-{h}.rlib"
        return fingerprint, [output], {f"debug/{fingerprint}", f"debug/{output}"}
    return f"build/a/{h}/fingerprint", [f"build/a/{h}/out/o"], {f"debug/build/a/{h}"}


def _select(tree: list[Unit], now: int) -> set[str]:
    """Write the units with their ages and select from them.

    Returns
    -------
    set[str]
        What :func:`upstream_corpus_support.select` returns.
    """
    with tempfile.TemporaryDirectory() as scratch:
        target = Path(scratch)
        profile = target / "debug"
        dated: list[tuple[Path, int, int]] = []
        for index, unit in enumerate(tree):
            fingerprint, outputs, _ = _paths(unit, index)
            (profile / fingerprint).mkdir(parents=True)
            for number, (accessed, modified) in enumerate(unit.files):
                path = profile / fingerprint / f"lib-{number}"
                path.touch()
                dated.append((path, accessed, modified))
            for name in outputs:
                (profile / name).parent.mkdir(parents=True, exist_ok=True)
                (profile / name).touch()
            for name, age in zip(OWN[unit.layout], unit.directories, strict=True):
                directory = profile / name.format(h=f"{index:016x}")
                dated.append((directory, age, age))
        # Last, so that creating an entry does not move a directory's time again.
        for path, accessed, modified in dated:
            os.utime(path, (now - accessed, now - modified))
        return support.select(target, float(now))


def _expected(tree: list[Unit]) -> set[str]:
    """Say from the ages alone what must be selected.

    Returns
    -------
    set[str]
        The entries of every unit whose newest age reaches the limit.
    """
    chosen = (
        _paths(unit, index)[2]
        for index, unit in enumerate(tree)
        if unit.newest() >= LIMIT
    )
    return set().union(*chosen)


def _boundary(age: int) -> list[Unit]:
    """Return one unit of each layout whose newest time has ``age``.

    Returns
    -------
    list[Unit]
        The units.
    """
    old = 2 * LIMIT
    return [
        Unit("legacy", ((old, age),), (old,)),
        Unit("per-unit", ((age, old),), (old, old, old)),
    ]


@settings(max_examples=60, deadline=None)
@given(tree=units(), now=st.integers(1_600_000_000, 2_000_000_000))
@example(tree=_boundary(LIMIT - 1), now=NOW)
@example(tree=_boundary(LIMIT), now=NOW)
@example(tree=_boundary(LIMIT + 1), now=NOW)
def test_a_unit_is_selected_by_its_newest_time(tree: list[Unit], now: int) -> None:
    """Selected exactly when nothing that dates it is within the limit."""
    assert _select(tree, now) == _expected(tree), "the age rule differs"


def _replaced(tree: list[Unit], index: int, unit: Unit) -> list[Unit]:
    """Copy the tree with one unit changed.

    Returns
    -------
    list[Unit]
        The new tree.
    """
    return [*tree[:index], unit, *tree[index + 1 :]]


@settings(max_examples=60, deadline=None)
@given(
    tree=units(),
    pick=st.tuples(st.integers(0, 2), st.integers(0, 2), st.booleans()),
    seconds=st.integers(1, 4 * LIMIT),
)
@example(tree=_boundary(LIMIT + 1), pick=(0, 0, False), seconds=2)
def test_a_newer_file_never_adds_a_unit(
    tree: list[Unit], pick: tuple[int, int, bool], seconds: int
) -> None:
    """Making one access or modification time newer can only keep more."""
    index = pick[0] % len(tree)
    unit = tree[index]
    number = pick[1] % len(unit.files)
    accessed, modified = unit.files[number]
    changed = (
        (accessed - seconds, modified) if pick[2] else (accessed, modified - seconds)
    )
    files = (*unit.files[:number], changed, *unit.files[number + 1 :])
    newer = _replaced(tree, index, dataclasses.replace(unit, files=files))

    assert _select(newer, NOW) <= _select(tree, NOW), "a newer time added a unit"


@settings(max_examples=40, deadline=None)
@given(tree=units(OLD), data=st.data())
def test_a_fresh_own_directory_keeps_the_unit(
    tree: list[Unit], data: st.DataObject
) -> None:
    """In each layout, one recently changed own directory is enough."""
    index = data.draw(st.integers(0, len(tree) - 1), label="unit")
    unit = tree[index]
    which = data.draw(st.integers(0, len(unit.directories) - 1), label="directory")
    ages = list(unit.directories)
    ages[which] = data.draw(st.integers(0, LIMIT - 1), label="age")
    fresh = _replaced(tree, index, dataclasses.replace(unit, directories=tuple(ages)))
    gone = _paths(unit, index)[2]

    assert _select(tree, NOW) >= gone, "an old unit was not selected at first"
    assert not _select(fresh, NOW) & gone, "the changed directory was not counted"
