"""Today's activity value, pinned by a frozen copy of the walk that gives it.

``INV-projection``: for every tree the walk agrees with the frozen one, unknown
included, with a collector or without. A collector told of no failure holds
every entry outside holding directories but the marker. The named examples hold
each kind of entry, dated so that reading it wrongly would change the answer.
"""

import collections
import typing as typ

import pytest
from activity_trees import ENTRIES, FUTURE, TIMES, Entry, vanish, written
from hypothesis import event, example, given, settings
from legacy_activity import legacy_inspect_activity

from rust_cleanup.activity import inspect_activity, inventory_target
from rust_cleanup.cargo_layout import CACHEDIR_TAG
from rust_cleanup.holding import is_holding

if typ.TYPE_CHECKING:
    import os
    from pathlib import Path

    from rust_cleanup.activity import ActivityInspection

_OLD = Entry("file")
# Each entry is newer than the plain file beside it in the way that matters.
_NAMED = (
    [],
    [_OLD, Entry("file", "a/b", time=5)],
    [_OLD, Entry("marker", time=FUTURE), Entry("marker", "a", time=9)],
    [_OLD, Entry("directory", time=9)],
    [Entry("link_to_file", behind=9)],
    [_OLD, Entry("link_outside", behind=9)],
    [_OLD, Entry("dangling_link")],
    [_OLD, Entry("link_to_directory", behind=9)],
    [_OLD, Entry("pipe", time=9)],
    [_OLD, Entry("holding", time=9, behind=9)],
    [_OLD, Entry("unmarked_holding", behind=9)],
    [_OLD, Entry("vanishing", "a", time=9)],
    [_OLD, Entry("vanishing_directory", time=9)],
    [_OLD, Entry("unreadable", behind=9)],
)


def _expected_entries(target: Path) -> collections.Counter[Path]:
    """List a readable tree without the walk under test.

    Returns
    -------
    collections.Counter[Path]
        The target and every entry a collector should be given, once each.
    """
    return collections.Counter(
        path
        for path in (target, *target.rglob("*"))
        if path.name != CACHEDIR_TAG
        and not any(is_holding(part) for part in (path, *path.parents))
    )


def _record_activity(expected: ActivityInspection) -> None:
    """Distinguish empty trees from unknown activity in the coverage report."""
    if expected.uncertain:
        event("outcome: unknown")
    else:
        event("outcome: empty" if expected.newest_mtime == float("-inf") else "known")


@settings(max_examples=200)
@given(entries=ENTRIES, directory_time=TIMES)
def test_the_walk_agrees_with_the_frozen_walk(
    entries: list[Entry], directory_time: int
) -> None:
    """Every tree has the same activity, known or not, as before."""
    with written(entries, directory_time) as tree, pytest.MonkeyPatch.context() as os_:
        vanish(os_, tree.vanishing)
        expected = legacy_inspect_activity(tree.root)
        found = inspect_activity(tree.root)
        calls: list[tuple[Path, os.stat_result | None]] = []
        collected = inventory_target(tree.root, lambda *call: calls.append(call))
        alone = inventory_target(tree.root)
        if complete := all(status is not None for _path, status in calls):
            given_to = collections.Counter(path for path, _ in calls)
            assert given_to == _expected_entries(tree.root), "each entry, once"

    for kind in {entry.kind for entry in entries}:
        event(f"kind: {kind}")
    _record_activity(expected)
    assert found == expected, entries
    assert alone.newest_mtime == collected.newest_mtime == expected.newest_mtime, (
        entries
    )
    assert not (complete and expected.uncertain), "unknown is never complete"
    # Without this, a walk that always gave up would skip the entries check.
    readable = not (tree.vanishing or expected.uncertain)
    event(f"entries compared: {complete}")
    assert complete or not readable, "a readable tree is complete"


for _entries in _NAMED:
    test_the_walk_agrees_with_the_frozen_walk = example(
        entries=_entries, directory_time=FUTURE
    )(test_the_walk_agrees_with_the_frozen_walk)
