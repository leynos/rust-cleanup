"""What the baseline record keeps, and when it refuses an entry."""

import contextlib
import json
import resource
import signal
import threading
import time
import typing as typ

import baseline_record
import pytest
import workload_baseline as baseline

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from cmd_mox import CmdMox, Invocation

_HEAD = "a" * 40
_OLD = '{"records": [{"revision": "old"}]}'


class _Tree:
    """What git says of the tree a measurement runs on."""

    head = _HEAD
    changes = ""

    def git(self, invocation: Invocation) -> tuple[str, str, int]:
        """Answer as git would.

        Returns
        -------
        tuple[str, str, int]
            The finished query.
        """
        answer = self.changes if "status" in invocation.args else f"{self.head}\n"
        return answer, "", 0


@pytest.fixture
def record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Give the measurement a record of its own.

    Returns
    -------
    Path
        The record, holding one old entry.
    """
    path = tmp_path / "record.json"
    path.write_text(_OLD, "utf-8")
    monkeypatch.setattr(baseline, "RECORD", path)
    return path


def _measure(
    monkeypatch: pytest.MonkeyPatch, meanwhile: cabc.Callable[[], object]
) -> None:
    """Run the command with the sweeps replaced by ``meanwhile``."""

    def run(_: str) -> dict[str, typ.Any]:
        """Stand in for the measurement.

        Returns
        -------
        dict[str, typing.Any]
            An entry that reports nothing.
        """
        meanwhile()
        return {}

    monkeypatch.setattr(baseline, "run", run)
    baseline.main()


def _revisions(record: Path) -> list[str]:
    """List the revisions a record holds.

    Returns
    -------
    list[str]
        In the order written.
    """
    return [entry["revision"] for entry in json.loads(record.read_text())["records"]]


def test_an_entry_written_while_measuring_is_kept(
    record: Path, monkeypatch: pytest.MonkeyPatch, cmd_mox: CmdMox
) -> None:
    """The record is read again when the measurement is added to it."""
    cmd_mox.stub("git").runs(_Tree().git)
    other = '{"records": [{"revision": "old"}, {"revision": "other"}]}'

    _measure(monkeypatch, lambda: record.write_text(other, "utf-8"))

    assert _revisions(record) == ["old", "other", _HEAD], "an entry was lost"


def test_two_writers_lose_nothing(
    record: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One writer cannot read the record while the other is replacing it."""
    read = baseline_record.read

    def slow_read(path: Path) -> dict[str, typ.Any]:
        """Give the other writer time to read the same document.

        Returns
        -------
        dict[str, typing.Any]
            The record.
        """
        document = read(path)
        time.sleep(0.2)
        return document

    monkeypatch.setattr(baseline_record, "read", slow_read)
    writers = [
        threading.Thread(
            target=baseline_record.append, args=(record, {"revision": name})
        )
        for name in ("first", "second")
    ]
    for writer in writers:
        writer.start()
    for writer in writers:
        writer.join(timeout=30)

    assert sorted(_revisions(record)) == ["first", "old", "second"], "lost"


@contextlib.contextmanager
def _files_no_larger_than(size: int) -> cabc.Generator[None]:
    """Fail any write past ``size`` bytes, as a full disk would."""
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, hard))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
        signal.signal(signal.SIGXFSZ, handler)


def test_a_failed_write_leaves_the_old_record_whole(
    record: Path, monkeypatch: pytest.MonkeyPatch, cmd_mox: CmdMox
) -> None:
    """Neither a part of a record nor a temporary file is left behind."""
    cmd_mox.stub("git").runs(_Tree().git)

    with _files_no_larger_than(len(_OLD) + 5), pytest.raises(OSError, match="large"):
        _measure(monkeypatch, lambda: None)

    assert record.read_text("utf-8") == _OLD, "the record was damaged"
    assert list(record.parent.glob("*record*")) == [record], "a file was left"


@pytest.mark.parametrize(
    "case",
    [
        ({"head": "b" * 40}, "moved while measuring"),
        ({"changes": " M tests/sweep_events.py"}, "commit before measuring"),
    ],
    ids=["another-commit", "edited"],
)
def test_a_change_still_present_after_measuring_is_not_recorded(
    case: tuple[dict[str, str], str],
    record: Path,
    monkeypatch: pytest.MonkeyPatch,
    cmd_mox: CmdMox,
) -> None:
    """Later repeats may have run code the entry's commit does not hold."""
    changed, message = case
    tree = _Tree()
    cmd_mox.stub("git").runs(tree.git)

    with pytest.raises(ValueError, match=message):
        _measure(monkeypatch, lambda: vars(tree).update(changed))

    assert record.read_text("utf-8") == _OLD, "it was recorded"
