"""Generate small target trees holding every kind of entry the walk can meet.

A tree is drawn as a list of :class:`Entry` values and written by
:func:`written` below a temporary directory, beside an ``outside`` directory
that links point into. Times are few, so that ties are common.
"""

import contextlib
import dataclasses
import errno
import os
import tempfile
import typing as typ
from pathlib import Path

from hypothesis import strategies as st

from rust_cleanup.cargo_layout import CACHEDIR_TAG
from rust_cleanup.holding import HOLDING_PREFIX, MARKER_NAME, marker_text

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import pytest

# The superuser lists any directory, so none can be made unreadable.
_CAN_REFUSE = os.geteuid() != 0
FUTURE = 4_000_000_000
TIMES = st.one_of(st.integers(1, 9), st.just(FUTURE))
PARENTS = ("", "a", "a/b")
# Kinds that leave activity known, and kinds that make it unknown.
_READABLE = (
    "file",
    "marker",
    "directory",
    "link_to_file",
    "link_outside",
    "link_to_directory",
    "pipe",
    "holding",
    "unmarked_holding",
    "vanishing_directory",
)
_FAILING = (
    "dangling_link",
    "vanishing",
    *(("unreadable",) if _CAN_REFUSE else ()),
)
# Readable kinds twice over, so that most trees have an activity to get wrong.
KINDS = (*_READABLE, *_READABLE, *_FAILING)


@dataclasses.dataclass(frozen=True, slots=True)
class Entry:
    """One entry to write, and its times in seconds.

    ``time`` dates the entry itself. ``behind`` dates what it leads to: a
    link's destination, or the file inside a directory.
    """

    kind: str
    parent: str = ""
    time: int = 1
    behind: int = 1


@dataclasses.dataclass(frozen=True, slots=True)
class Tree:
    """A written tree and the paths whose ``stat`` is to fail."""

    root: Path
    vanishing: frozenset[str]


ENTRIES = st.lists(
    st.builds(Entry, st.sampled_from(KINDS), st.sampled_from(PARENTS), TIMES, TIMES),
    max_size=6,
)


def _file(path: Path, time: int) -> Path:
    """Write an empty file dated ``time`` in a directory that exists.

    Returns
    -------
    Path
        The file.
    """
    path.touch()
    os.utime(path, (time, time))
    return path


def _link(path: Path, destination: Path, time: int) -> None:
    """Make a symbolic link dated ``time`` itself."""
    path.symlink_to(destination)
    os.utime(path, (time, time), follow_symlinks=False)


def _plain(entry: Entry, path: Path, _outside: Path) -> None:
    """Write a file, the marker, a directory, or a named pipe."""
    match entry.kind:
        case "marker":
            _file(path.parent / CACHEDIR_TAG, entry.time)
        case "directory" | "vanishing_directory":
            path.mkdir()
        case "pipe":
            os.mkfifo(path)
            os.utime(path, (entry.time, entry.time))
        case "unreadable":
            path.mkdir()
            _file(path / "inside", entry.behind)
        case _:
            _file(path, entry.time)


def _linked(entry: Entry, path: Path, outside: Path) -> None:
    """Write a symbolic link and whatever it leads to."""
    match entry.kind:
        case "link_to_file":
            destination = _file(path.with_name(f"{path.name}-to"), entry.behind)
        case "link_outside":
            destination = _file(outside / path.name, entry.behind)
        case "link_to_directory":
            destination = outside / path.name
            destination.mkdir()
            _file(destination / "inside", entry.behind)
        case _:
            destination = outside / "absent"
    _link(path, destination, entry.time)


def _held(entry: Entry, path: Path, _outside: Path) -> None:
    """Write a holding directory, marked completely or not at all."""
    holding = path.with_name(f"{HOLDING_PREFIX}{path.name}")
    holding.mkdir()
    _file(holding / "held", entry.behind)
    marker = _file(holding / MARKER_NAME, entry.time)
    if entry.kind == "holding":
        marker.write_bytes(marker_text(holding))
        os.utime(marker, (entry.time, entry.time))


_WRITERS = {
    **dict.fromkeys(
        (
            "file",
            "vanishing",
            "vanishing_directory",
            "marker",
            "directory",
            "pipe",
            "unreadable",
        ),
        _plain,
    ),
    **dict.fromkeys(
        ("link_to_file", "link_outside", "dangling_link", "link_to_directory"),
        _linked,
    ),
    **dict.fromkeys(("holding", "unmarked_holding"), _held),
}


@contextlib.contextmanager
def written(entries: cabc.Sequence[Entry], directory_time: int) -> cabc.Generator[Tree]:
    """Write ``entries`` to a temporary tree and date every directory.

    Yields
    ------
    Tree
        The tree, removed afterwards.

    Examples
    --------
    >>> with written([Entry("file")], 1) as tree:
    ...     len(list(tree.root.iterdir()))
    1
    """
    with tempfile.TemporaryDirectory() as scratch:
        root, outside = Path(scratch) / "target", Path(scratch) / "outside"
        root.mkdir()
        outside.mkdir()
        vanishing: set[str] = set()
        refused: list[Path] = []
        for index, entry in enumerate(entries):
            path = root / entry.parent / f"{entry.kind}-{index}"
            path.parent.mkdir(parents=True, exist_ok=True)
            _WRITERS[entry.kind](entry, path, outside)
            match entry.kind:
                case "vanishing" | "vanishing_directory":
                    vanishing.add(str(path))
                case "unreadable":
                    refused.append(path)
        # Last, so that creating an entry does not move a directory's time again.
        for here, _dirs, _files in os.walk(root, topdown=False):
            os.utime(here, (directory_time, directory_time))
        try:
            for path in refused:
                path.chmod(0)
            yield Tree(root, frozenset(vanishing))
        finally:
            for path in refused:
                path.chmod(0o700)


def vanish(monkeypatch: pytest.MonkeyPatch, paths: frozenset[str]) -> None:
    """Make ``stat`` and ``lstat`` find nothing at any of ``paths``.

    A listing still names them, as when an entry is removed between the two.
    """
    for name in ("stat", "lstat"):
        real = getattr(os, name)

        def refuse(
            path: int | str | os.PathLike[str],
            *args: object,
            _real: cabc.Callable[..., os.stat_result] = real,
            **kwargs: object,
        ) -> os.stat_result:
            """Fail for a vanished path and answer for any other.

            Returns
            -------
            os.stat_result
                What the real call gives.

            Raises
            ------
            FileNotFoundError
                For a vanished path.
            """
            if not isinstance(path, int) and os.fspath(path) in paths:
                raise FileNotFoundError(errno.ENOENT, "vanished", os.fspath(path))
            return _real(path, *args, **kwargs)

        monkeypatch.setattr(os, name, refuse)
