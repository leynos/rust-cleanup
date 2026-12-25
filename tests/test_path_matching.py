"""Ownership is matched as before, only cheaper.

The rule that was in :mod:`rust_cleanup.proc_inspection` is kept here as the
reference: every path resolved on its own, and containment decided through
``Path.parents``.
"""

import atexit
import errno
import functools
import os
import shutil
import tempfile
import typing as typ
from pathlib import Path

from hypothesis import example, given, settings
from hypothesis import strategies as st

from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.path_resolution import shared_resolver
from rust_cleanup.reclaim import BuildStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import pytest

# A name that is not UTF-8, as ``surrogateescape`` carries it.
_ODD = "\udcff"
_SEGMENTS = (
    "a",
    "target",
    "target2",
    "worktrees",
    "one",
    "link",
    "loop",
    "gone",
    "..",
    ".",
    "",
    _ODD,
)
_DIRECTORIES = (
    "a/target/deep",
    "a/target2",
    "worktrees/one/target",
    "worktrees/one/target2",
    f"{_ODD}/target",
)


@functools.cache
def _tree() -> Path:
    """Build one tree of directories and links for every example.

    Returns
    -------
    pathlib.Path
        Its resolved root.
    """
    root = Path(tempfile.mkdtemp(prefix="path-matching-")).resolve()
    # Collection needs the tree for the examples, before any fixture can run.
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    for name in _DIRECTORIES:
        (root / name).mkdir(parents=True)
    (root / "a" / "link").symlink_to("../worktrees/one")
    (root / "a" / "loop").symlink_to("loop")
    return root


def _within(path: Path, roots: cabc.Iterable[Path]) -> bool:
    """Return the reference answer to whether ``path`` is inside a root.

    Returns
    -------
    bool
        The answer of the rule being replaced.
    """
    return any(root == path or root in path.parents for root in roots)


class _Build(typ.NamedTuple):
    """One build process: where it is, what it names, and its output."""

    cwd: str
    arguments: list[str]
    output: str


def _reference(builds: list[_Build], target: Path) -> BuildStatus:
    """Answer as the replaced rule did.

    Returns
    -------
    BuildStatus
        ``ACTIVE`` when any build owns ``target``.
    """
    resolved = target.resolve()
    worktree = next(
        (parent for parent in resolved.parents if parent.parent.name == "worktrees"),
        target.parent.resolve(),
    )
    roots = (resolved, worktree)
    for build in builds:
        cwd = Path(build.cwd).resolve()
        output = (cwd / build.output).resolve()
        named = [
            Path(argument).resolve()
            for argument in [*build.arguments, build.output]
            if argument.startswith("/")
        ]
        overlaps = _within(output, [resolved]) or _within(resolved, [output])
        if overlaps or any(_within(path, roots) for path in [cwd, *named]):
            return BuildStatus.ACTIVE
    return BuildStatus.FREE


def _process_table(table: Path, builds: list[_Build]) -> Path:
    """Write a process table holding ``builds``.

    Returns
    -------
    pathlib.Path
        The table's root.
    """
    for number, build in enumerate(builds, start=1):
        process = table / str(number)
        process.mkdir()
        (process / "comm").write_text("cargo\n", encoding="utf-8")
        argv = ["cargo", "build", *build.arguments, "--target-dir", build.output]
        (process / "cmdline").write_bytes(
            b"".join(os.fsencode(argument) + b"\0" for argument in argv)
        )
        (process / "environ").write_bytes(b"")
        (process / "cwd").symlink_to(build.cwd)
    return table


@st.composite
def _spellings(draw: st.DrawFn) -> str:
    """Draw one way of writing a path, absolute or relative.

    Returns
    -------
    str
        Segments joined as written, so doubled and trailing slashes survive.
    """
    start = draw(st.sampled_from((f"{_tree()}/", f"/{_tree()}/", "/", "")))
    return start + "/".join(draw(st.lists(st.sampled_from(_SEGMENTS), max_size=5)))


_BUILDS = st.lists(
    st.builds(
        _Build,
        cwd=st.sampled_from(_DIRECTORIES).map(lambda name: f"{_tree()}/{name}"),
        arguments=st.lists(_spellings(), max_size=3),
        output=_spellings().filter(bool),
    ),
    max_size=3,
)


def _one(argument: str) -> list[_Build]:
    """Return a build that names ``argument`` and is otherwise unrelated.

    Returns
    -------
    list[_Build]
        The single build.
    """
    return [_Build(f"{_tree()}/{_ODD}/target", [argument], "/gone")]


@settings(deadline=None, max_examples=300)
@given(builds=_BUILDS, target=_spellings())
@example(builds=_one(f"{_tree()}/a/target2"), target=f"{_tree()}/a/target")
@example(builds=_one(f"{_tree()}/a/link/target/"), target=f"{_tree()}/a/target")
@example(builds=_one(f"{_tree()}//a/gone/../target"), target=f"{_tree()}/a/target/deep")
@example(builds=_one("/"), target="/")
# A relative output is no command path, so only the overlap rule can see it.
@example(
    builds=[_Build(f"{_tree()}/{_ODD}/target", [], "../../a/target2")],
    target=f"{_tree()}/a/target",
)
def test_ownership_matches_the_replaced_rule(builds: list[_Build], target: str) -> None:
    """Links, dots, slashes, missing and odd names answer as they did."""
    candidate = _tree() / target
    with tempfile.TemporaryDirectory() as table:
        detector = ProcActiveBuildDetector.snapshot(_process_table(Path(table), builds))

        answer = detector.detect(candidate)

    assert answer is _reference(builds, candidate), "the answer changed"


def test_a_link_is_resolved_again_by_the_next_snapshot(tmp_path: Path) -> None:
    """Resolution is shared within one snapshot and never kept beyond it."""
    target = tmp_path / "worktrees" / "one" / "target"
    target.mkdir(parents=True)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    link = tmp_path / "link"
    link.symlink_to(elsewhere)
    build = _Build(str(elsewhere), [f"{link}/x"], "/gone")
    table = tmp_path / "proc"
    table.mkdir()
    _process_table(table, [build, build])

    first = ProcActiveBuildDetector.snapshot(table)
    link.unlink()
    link.symlink_to(target)
    second = ProcActiveBuildDetector.snapshot(table)

    assert first.detect(target) is BuildStatus.FREE, "owned before the link moved"
    assert second.detect(target) is BuildStatus.ACTIVE, "a resolution was kept"


def test_a_repeated_argument_is_resolved_once_in_a_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Builds name the same directories over and over."""
    shared = tmp_path / "shared"
    shared.mkdir()
    named = str(shared)
    build = _Build(str(tmp_path), [named, named], "/gone")
    table = tmp_path / "proc"
    table.mkdir()
    _process_table(table, [build, build])
    resolved: list[str] = []
    real = os.path.realpath

    def noting(path: str | Path, *, strict: bool = False) -> str:
        """Note the path and resolve it.

        Returns
        -------
        str
            The resolved path.
        """
        resolved.append(os.fspath(path))
        return real(path, strict=strict)

    monkeypatch.setattr(os.path, "realpath", noting)

    ProcActiveBuildDetector.snapshot(table)

    assert resolved.count(named) == 1, "the same argument was resolved again"


def test_a_path_with_a_missing_part_is_looked_up_again(tmp_path: Path) -> None:
    """The missing part may be there, as a link, by the next build."""
    target = tmp_path / "worktrees" / "one" / "target"
    target.mkdir(parents=True)
    link = tmp_path / "link"
    resolve = shared_resolver()

    before = resolve(f"{link}/x")
    link.symlink_to(target)
    after = resolve(f"{link}/x")

    assert before == link / "x", "a missing path was not answered as named"
    assert after == target / "x", "an incomplete answer was shared"


def test_a_path_that_failed_to_resolve_is_tried_again_for_each_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One build's failed lookup must not hide a target from the next build."""
    target = tmp_path / "worktrees" / "one" / "target"
    target.mkdir(parents=True)
    link = tmp_path / "link"
    link.symlink_to(target)
    build = _Build(str(tmp_path), [str(link)], "/gone")
    table = tmp_path / "proc"
    table.mkdir()
    _process_table(table, [build, build])
    real = os.lstat
    # Resolving once may look the link up twice: strictly, then leniently.
    failures = [errno.EIO, errno.EIO]

    def failing(path: str | Path, *, dir_fd: int | None = None) -> os.stat_result:
        """Fail the first lookups of the link.

        Returns
        -------
        os.stat_result
            What the real call returns.

        Raises
        ------
        OSError
            While there are failures left.
        """
        if os.fspath(path) == str(link) and failures:
            raise OSError(failures.pop(), "a passing failure")
        return real(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "lstat", failing)

    snapshot = ProcActiveBuildDetector.snapshot(table)

    assert snapshot.detect(target) is BuildStatus.ACTIVE, "a failure was shared"
    assert not failures, "the lookups did not fail"
