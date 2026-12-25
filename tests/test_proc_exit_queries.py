"""Judging a process reports every failure, changes nothing, and closes all.

A read that fails gives :attr:`Liveness.UNKNOWN`: it is never taken for an
exit, nor for a process seen running. Only an exit counts as gone where the
snapshot inspects a process.
"""

import errno
import os
import typing as typ
from pathlib import Path

import proc_exit_support as support
import pytest

from rust_cleanup import active_build, proc_inspection
from rust_cleanup.proc_exit import (
    KERNEL,
    Liveness,
    ProcReader,
    judge_entry,
    judge_process,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _fails(code: int) -> cabc.Callable[..., typ.NoReturn]:
    """Return a read that always fails with ``code``.

    Returns
    -------
    collections.abc.Callable
        The read.
    """

    def fail(*_args: object) -> typ.NoReturn:
        """Fail.

        Raises
        ------
        OSError
            Always, with ``code``.
        """
        raise OSError(code, os.strerror(code))

    return fail


def _refusing(name: str, code: int, field: str) -> ProcReader:
    """Return a reader whose ``field`` fails for the one ``name``.

    Returns
    -------
    ProcReader
        The reader, the same as the kernel's for every other name.
    """
    real = getattr(KERNEL, field)

    def refuse(first: str | Path | int, second: str | int | None) -> object:
        """Fail for ``name``, and otherwise read.

        Returns
        -------
        object
            What the real read returns.
        """
        wanted = first if field == "open_directory" else second
        if Path(str(wanted)).as_posix().endswith(name):
            _fails(code)()
        return real(first, second)

    # Each field has its own signature, and one stand-in serves them all.
    return KERNEL._replace(**{field: typ.cast("typ.Any", refuse)})


def _open_descriptors() -> int:
    """Return how many descriptors this process holds.

    Returns
    -------
    int
        The number of entries in its descriptor table.
    """
    return len(list(Path("/proc/self/fd").iterdir()))


@pytest.mark.parametrize(
    "reader",
    [
        _refusing("123", errno.EMFILE, "open_directory"),
        _refusing("task", errno.EMFILE, "open_directory"),
        _refusing("task/124", errno.EMFILE, "open_directory"),
        _refusing("stat", errno.EACCES, "read_file"),
        _refusing("status", errno.EIO, "read_file"),
        KERNEL._replace(read_link=_fails(errno.EACCES)),
        KERNEL._replace(list_directory=_fails(errno.EIO)),
        KERNEL._replace(read_file=lambda _directory, _name: b"nonsense"),
        KERNEL._replace(read_file=lambda _directory, _name: b"1 (a) Z"),
        KERNEL._replace(read_file=_fails(errno.ESRCH), look_up=_fails(errno.EACCES)),
    ],
    ids=[
        "open-process",
        "open-tasks",
        "open-thread",
        "read-stat",
        "read-status",
        "read-cwd",
        "list-tasks",
        "malformed",
        "cut-short",
        "look-up",
    ],
)
def test_a_read_that_fails_is_unknown(tmp_path: Path, reader: ProcReader) -> None:
    """Neither gone nor running, and nothing is left open."""
    exiting = support.Thread(private=support.KILL_MASK)
    process = support.write_exited(tmp_path, exiting)
    assert judge_process(process) is Liveness.ENDED, "the process had not ended"
    held = _open_descriptors()

    assert judge_process(process, reader) is Liveness.UNKNOWN, "a failure was read"
    assert _open_descriptors() == held, "a descriptor was left open"


@pytest.mark.parametrize(
    ("leader", "expected"),
    [(support.ZOMBIE, Liveness.ENDED), (support.Thread(), Liveness.RUNNING)],
    ids=["ended", "running"],
)
def test_an_answer_leaves_nothing_open_or_changed(
    tmp_path: Path, leader: support.Thread, expected: Liveness
) -> None:
    """The queries only read."""
    process = support.write_exited(tmp_path, leader=leader)

    def contents() -> dict[Path, object]:
        """Return every entry with its time of change and what it holds.

        Returns
        -------
        dict[pathlib.Path, object]
            The tree.
        """
        return {
            path: (
                path.lstat().st_mtime_ns,
                path.read_bytes() if path.is_file() else None,
            )
            for path in tmp_path.rglob("*")
        }

    before, held = contents(), _open_descriptors()

    judged = judge_process(process)
    entry = judge_entry(process)

    assert (judged, entry) == (expected, Liveness.UNKNOWN), "misjudged"
    assert contents() == before, "a query changed the process table"
    assert _open_descriptors() == held, "a descriptor was left open"


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (None, Liveness.UNKNOWN),
        (errno.ENOENT, Liveness.ENDED),
        (errno.EACCES, Liveness.UNKNOWN),
    ],
    ids=["present", "missing", "refused"],
)
def test_only_an_absent_entry_has_ended(
    tmp_path: Path, failure: int | None, expected: Liveness
) -> None:
    """A refused lookup says nothing about whether the process has gone."""
    process = support.write_exited(tmp_path)
    reader = KERNEL if failure is None else KERNEL._replace(look_up=_fails(failure))

    assert judge_entry(process, reader) is expected, "the lookup was misjudged"


@pytest.mark.parametrize("liveness", list(Liveness), ids=lambda value: value.value)
def test_only_an_exit_is_gone_where_a_process_is_inspected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, liveness: Liveness
) -> None:
    """Running and unknown alike leave the snapshot uncertain."""
    support.write_exited(tmp_path)
    for module, name in (
        (proc_inspection, "judge_process"),
        (active_build, "judge_entry"),
    ):
        monkeypatch.setattr(module, name, lambda _process: liveness)

    gone = liveness is Liveness.ENDED
    assert support.uncertain_snapshot(tmp_path) is not gone, "misread"


def test_locating_a_process_writes_nothing(tmp_path: Path) -> None:
    """The inspection that asks for a judgement only reads too."""
    process = support.write_exited(tmp_path)
    (process / "environ").write_bytes(b"")
    listing = sorted(tmp_path.rglob("*"))
    held = _open_descriptors()

    assert proc_inspection.read_process_location(process) is None, "not gone"
    assert sorted(tmp_path.rglob("*")) == listing, "the process table changed"
    assert _open_descriptors() == held, "a descriptor was left open"
