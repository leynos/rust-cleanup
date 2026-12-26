"""Today's activity value, pinned by a frozen copy of the walk that gives it.

``INV-projection``: for every tree the walk agrees with the frozen one, unknown
included. The named examples hold each kind of entry, dated so that reading it
wrongly would change the answer.
"""

import pytest
from activity_trees import ENTRIES, FUTURE, TIMES, Entry, vanish, written
from hypothesis import event, example, given, settings
from legacy_activity import legacy_inspect_activity

from rust_cleanup.activity import inspect_activity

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
    [_OLD, Entry("unreadable", behind=9)],
)


@settings(max_examples=200, deadline=None)
@given(entries=ENTRIES, directory_time=TIMES)
def test_the_walk_agrees_with_the_frozen_walk(
    entries: list[Entry], directory_time: int
) -> None:
    """Every tree has the same activity, known or not, as before."""
    with written(entries, directory_time) as tree, pytest.MonkeyPatch.context() as os_:
        vanish(os_, tree.vanishing)
        expected = legacy_inspect_activity(tree.root)
        found = inspect_activity(tree.root)

    for kind in {entry.kind for entry in entries}:
        event(f"kind: {kind}")
    if expected.uncertain:
        event("outcome: unknown")
    else:
        event("outcome: empty" if expected.newest_mtime == float("-inf") else "known")
    assert found == expected, entries


for _entries in _NAMED:
    test_the_walk_agrees_with_the_frozen_walk = example(
        entries=_entries, directory_time=FUTURE
    )(test_the_walk_agrees_with_the_frozen_walk)
