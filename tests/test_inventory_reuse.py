"""One walk's entries are enough for the selection roadmap 2.1.2 will make.

``INV-reusable``: each corpus tree is walked once, then removed, and design
§11.2's selection is made from the collected entries alone. The view it reads
is a pure path, so any question the entries cannot answer fails.
"""

import fnmatch
import functools
import shutil
import time
import typing as typ
from pathlib import PurePosixPath
from stat import S_ISDIR, S_ISREG

import pytest
import upstream_corpus_support as support

from rust_cleanup.activity import inventory_target

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import os
    from pathlib import Path


class _Collected(PurePosixPath):
    """A path that answers from collected statuses, never from a filesystem."""

    def __init__(
        self, *segments: str, entries: dict[str, os.stat_result] | None = None
    ) -> None:
        """Remember the statuses every path derived from this one shares."""
        super().__init__(*segments)
        self.entries = {} if entries is None else entries

    def with_segments(self, *segments: str | os.PathLike[str]) -> _Collected:
        """Derive a path over the same statuses.

        Returns
        -------
        _Collected
            The derived path.
        """
        return _Collected(*map(str, segments), entries=self.entries)

    def glob(self, pattern: str) -> cabc.Iterator[_Collected]:
        """Match collected entries below this path, one part for each part.

        Yields
        ------
        _Collected
            Each match.
        """
        wanted = PurePosixPath(pattern).parts
        for name in self.entries:
            path = self.with_segments(name)
            if path != self and path.is_relative_to(self):
                parts = path.relative_to(self).parts
                if len(parts) == len(wanted) and all(
                    map(fnmatch.fnmatchcase, parts, wanted, strict=True)
                ):
                    yield path

    def iterdir(self) -> cabc.Iterator[_Collected]:
        """Give the collected children.

        Returns
        -------
        collections.abc.Iterator[_Collected]
            One for each.
        """
        return self.glob("*")

    def stat(self) -> os.stat_result:
        """Give the collected status.

        Returns
        -------
        os.stat_result
            As the walk read it.
        """
        return self.entries[str(self)]

    def exists(self) -> bool:
        """Say whether the walk saw this path.

        Returns
        -------
        bool
            Whether it was collected.
        """
        return str(self) in self.entries

    def _is_kind(self, matches: cabc.Callable[[int], bool]) -> bool:
        """Say whether an entry of a kind was collected here, links not followed.

        Returns
        -------
        bool
            ``False`` too when nothing was collected.
        """
        return self.exists() and matches(self.stat().st_mode)

    is_dir = functools.partialmethod(_is_kind, S_ISDIR)
    is_file = functools.partialmethod(_is_kind, S_ISREG)


@pytest.mark.parametrize(
    "tree", support.CORPUS["trees"], ids=[t["name"] for t in support.CORPUS["trees"]]
)
def test_the_collected_entries_give_the_recorded_selection(
    tree: dict, tmp_path: Path
) -> None:
    """Nothing but the walk's entries is needed to select as recorded."""
    now = float(int(time.time()))  # whole seconds, so the limit is exact
    target = support.build_tree(tree, tmp_path, now)
    collected = _Collected("/collected")

    def keep(path: Path, status: os.stat_result | None) -> None:
        """Keep one entry's status under its place in the view."""
        assert status is not None, f"{path} was not read"
        collected.entries[str(collected / str(path.relative_to(target)))] = status

    inventory_target(target, keep)
    shutil.rmtree(target)

    selected = support.select(typ.cast("Path", collected), now)

    assert selected == set(tree["ours_selected"]), tree["why"]
