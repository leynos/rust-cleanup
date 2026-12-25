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
    Liveness,
    Presence,
    judge_process,
    look_up_entry,
)
from rust_cleanup.proc_reader import KERNEL, ProcReader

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


def _replacing(name: str, old: bytes, new: bytes) -> ProcReader:
    """Return a reader whose files called ``name`` hold ``new`` for ``old``.

    Returns
    -------
    ProcReader
        The reader, the same as the kernel's for every other file.
    """

    def read(directory: int, wanted: str) -> bytes:
        """Read a file, making the replacement where it applies.

        Returns
        -------
        bytes
            The content.
        """
        content = KERNEL.read_file(directory, wanted)
        if wanted != name:
            return content
        assert content.count(old) == 1, "there was nothing to replace"
        return content.replace(old, new)

    return KERNEL._replace(read_file=read)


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
    "damaged",
    [
        b"",
        b"{name}:\n",
        b"{name}:\tnone\n",
        b"{name}:\t-100\n",
        b"{name}:\t0x100\n",
        b"{name}:\t1_00\n",
        b"{name}:\t100 100\n",
        b"{name}:\t100\n{name}:\t100\n",
        b"{name}:\t100\n{name}:\tnone\n",
        b"{other}:\t100\n",
    ],
    ids=[
        "missing",
        "empty",
        "a-word",
        "signed",
        "prefixed",
        "underscored",
        "two-values",
        "twice",
        "twice-once-malformed",
        "the-other-twice",
    ],
)
@pytest.mark.parametrize(
    ("name", "other"), [(b"SigPnd", b"ShdPnd"), (b"ShdPnd", b"SigPnd")]
)
def test_a_damaged_mask_is_unknown_though_the_other_kills(
    tmp_path: Path, name: bytes, other: bytes, damaged: bytes
) -> None:
    """Both masks are checked before either is believed."""
    killed = support.Thread(private=support.KILL_MASK, shared=support.KILL_MASK)
    process = support.write_exited(tmp_path, killed)
    line = name + b":\t0000000000000100\n"
    damaged = damaged.replace(b"{name}", name).replace(b"{other}", other)

    judged = judge_process(process, _replacing("status", line, damaged))

    assert judged is Liveness.UNKNOWN, "a damaged mask was believed"


@pytest.mark.parametrize(
    "damaged",
    [
        b" Zz 0 0 0 0 0 4 0 0 0 0 0 0 0 0 0 0 1 0 ",
        b" 0 0 0 0 0 4 0 0 0 0 0 0 0 0 0 0 1 0 ",
        b" Z 0 0 0 0 0 -4 0 0 0 0 0 0 0 0 0 0 1 0 ",
        b" Z 0 0 0 0 0 4 0 0 0 0 0 0 0 0 0 0 +1 0 ",
        b" Z 0 0 0 0 0 4 0 0 0 none 0 0 0 0 0 0 1 0 ",
        b" Z 0 0 0 0 0 4 0 0 0 0 0 0 0 0 0 0 1",
    ],
    ids=["state", "no-state", "flags", "threads", "between", "cut-short"],
)
def test_a_damaged_stat_is_unknown(tmp_path: Path, damaged: bytes) -> None:
    """A line the kernel would not write is not believed in part."""
    process = support.write_exited(tmp_path)
    intact = b"1 (a) Z 0 0 0 0 0 4 0 0 0 0 0 0 0 0 0 0 1 0 "
    readers = [
        KERNEL._replace(read_file=lambda _directory, _name, text=text: text)
        for text in (intact, b"1 (a)" + damaged)
    ]

    judged = [judge_process(process, reader) for reader in readers]

    assert judged == [Liveness.ENDED, Liveness.UNKNOWN], "a damaged line was believed"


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
    entry = look_up_entry(process)

    assert (judged, entry) == (expected, Presence.PRESENT), "misjudged"
    assert contents() == before, "a query changed the process table"
    assert _open_descriptors() == held, "a descriptor was left open"


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (None, Presence.PRESENT),
        (errno.ENOENT, Presence.GONE),
        (errno.ESRCH, Presence.GONE),
        (errno.EACCES, Presence.UNKNOWN),
    ],
    ids=["present", "missing", "reaped", "refused"],
)
def test_a_refused_lookup_is_neither_present_nor_gone(
    tmp_path: Path, failure: int | None, expected: Presence
) -> None:
    """It says nothing about whether the process still has an entry."""
    process = support.write_exited(tmp_path)
    reader = KERNEL if failure is None else KERNEL._replace(look_up=_fails(failure))

    assert look_up_entry(process, reader) is expected, "the lookup was misjudged"


@pytest.mark.parametrize("presence", list(Presence), ids=lambda value: value.value)
@pytest.mark.parametrize("liveness", list(Liveness), ids=lambda value: value.value)
def test_only_an_exit_is_gone_where_a_process_is_inspected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    liveness: Liveness,
    presence: Presence,
) -> None:
    """Every other answer leaves the snapshot uncertain."""
    support.write_exited(tmp_path)
    monkeypatch.setattr(
        proc_inspection, "judge_process", lambda _process, _reader: liveness
    )
    monkeypatch.setattr(
        active_build, "look_up_entry", lambda _process, _reader: presence
    )

    gone = liveness is Liveness.ENDED or presence is Presence.GONE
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
