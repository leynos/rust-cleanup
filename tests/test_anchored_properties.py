"""A walk by handle refuses a link or a device change at any component."""

import errno
import os
import tempfile
import types
import typing as typ
from os import fstat as _fstat
from pathlib import Path, PurePosixPath
from unittest import mock

from hypothesis import example, given, settings
from hypothesis import strategies as st
from removal_support import opened as opened_on

from rust_cleanup import anchored, lease_lock

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_DEPTH = 5


def _tree(root: Path, depth: int, link: int | None) -> PurePosixPath:
    """Write a chain of directories, one of them perhaps a link to elsewhere.

    Returns
    -------
    PurePosixPath
        The chain, below ``root/parent``.
    """
    names = [f"d{level}" for level in range(depth)]
    here = root / "parent"
    here.mkdir()
    for level, name in enumerate(names):
        if level == link:
            elsewhere = root / "elsewhere"
            elsewhere.joinpath(*names[level + 1 :]).mkdir(parents=True)
            (here / name).symlink_to(elsewhere)
        else:
            (here / name).mkdir(exist_ok=True)
        here /= name
    return PurePosixPath(*names)


def _moved(inode: int | None) -> cabc.Callable[[int], object]:
    """Answer ``fstat`` with another device for one directory.

    Returns
    -------
    collections.abc.Callable[[int], object]
        The stand-in.
    """

    def fstat(descriptor: int) -> object:
        """Read the status, and move the chosen directory to another device.

        Returns
        -------
        object
            The status, or a copy of its two identities.
        """
        status = _fstat(descriptor)
        if status.st_ino != inode:
            return status
        return types.SimpleNamespace(st_dev=status.st_dev + 1, st_ino=inode)

    return fstat


@st.composite
def _walks(draw: st.DrawFn) -> tuple[int, int | None, int | None]:
    """Draw a depth, and perhaps a component to link and one to move.

    Returns
    -------
    tuple[int, int | None, int | None]
        The three.
    """
    depth = draw(st.integers(1, _DEPTH))
    component = st.none() | st.integers(0, depth - 1)
    return depth, draw(component), draw(component)


def _walk(root: Path, walk: tuple[int, int | None, int | None]) -> tuple:
    """Walk a written tree, and then try its last directory by name.

    Returns
    -------
    tuple
        The error number of a refusal or ``None``, where each descriptor the
        walk opened is, and whether the last directory could not be opened.
    """
    relative, inode = _tree(root, walk[0], walk[1]), None
    parent = root / "parent"
    if (moved := walk[2]) is not None:
        inode = (parent / PurePosixPath(*relative.parts[: moved + 1])).stat().st_ino
    opened: list[int] = []
    refused, unopened = None, False
    try:
        top = anchored.open_directory(parent, opened)
        with mock.patch.object(os, "fstat", _moved(inode)):
            anchored.open_below(top, relative, opened)
    except OSError as error:
        refused = error.errno
    found = [opened_on(descriptor) for descriptor in opened]
    try:
        anchored.open_directory(parent / relative, opened)
    except OSError:
        unopened = True
    lease_lock.close_all(opened)
    return refused, found, unopened


@settings(max_examples=80, deadline=None)
@given(walk=_walks())
@example(walk=(3, None, None))  # nothing to refuse
@example(walk=(3, 0, None))  # a link at the first component
@example(walk=(3, 1, None))  # in the middle
@example(walk=(3, 2, None))  # at the last
@example(walk=(3, None, 0))  # another device at the first component
@example(walk=(3, None, 2))  # at the deepest
def test_a_walk_refuses_every_link_and_device_change(
    walk: tuple[int, int | None, int | None],
) -> None:
    """Whatever it refuses, it has opened nothing but directories below."""
    depth, link, moved = walk
    with tempfile.TemporaryDirectory() as work:
        root = Path(work).resolve()
        refused, found, unopened = _walk(root, walk)
    parent = root / "parent"

    # A moved directory behind the link is never reached.
    first = min((at for at in (link, moved) if at is not None), default=None)
    if first is None:
        assert refused is None, refused
    else:
        expected = {errno.ENOTDIR, errno.ELOOP} if first == link else {errno.EXDEV}
        assert refused in expected, (walk, refused)
    assert all(path == parent or parent in path.parents for path in found), found
    assert unopened is (link == depth - 1), "only a final link is refused"
