"""Ordered process observations stop on the first veto without changing files."""

import typing as typ
from unittest import mock

import pytest

from rust_cleanup.proc_reader import KERNEL
from rust_cleanup.running_programs import Observation, runs_within

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("sequence", "expected", "reads"),
    [
        ("outside-match", Observation.MATCH, 2),
        ("failure-match", Observation.UNKNOWN, 1),
        ("match-failure", Observation.MATCH, 1),
    ],
)
def test_first_decisive_observation(
    tmp_path: Path, sequence: str, expected: Observation, reads: int
) -> None:
    """Drive the reader in order independently of directory enumeration."""
    target = tmp_path / "debug"
    target.mkdir()
    program = target / "tool"
    program.write_bytes(b"unchanged")
    table = tmp_path / "proc"
    table.mkdir()
    for pid in ("1", "2"):
        (table / pid).mkdir()
    results = {
        "outside": str(tmp_path / "other"),
        "match": str(program),
        "failure": OSError(),
    }
    link = mock.Mock(side_effect=[results[key] for key in sequence.split("-")])
    original = program.stat()

    observed = runs_within(target, table, KERNEL._replace(read_link=link))
    assert observed is expected, sequence
    assert link.call_count == reads, sequence
    assert program.stat() == original, program
    assert program.read_bytes() == b"unchanged", program
    assert set(tmp_path.rglob("*")) == {
        target,
        program,
        table,
        table / "1",
        table / "2",
    }, tmp_path


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("loop", Observation.UNKNOWN),
        ("debug/loop", Observation.MATCH),
        ("missing", Observation.NO_MATCH),
    ],
)
def test_refused_link_resolution(
    tmp_path: Path, location: str, expected: Observation
) -> None:
    """Exercise the real argument read and resolver without rewriting the fixture."""
    target = tmp_path / "debug"
    target.mkdir()
    program = target / "program"
    program.write_bytes(b"retained")
    table = tmp_path / "proc"
    entry = table / "1"
    entry.mkdir(parents=True)
    link = tmp_path / location
    if location != "missing":
        link.symlink_to(link)
    arguments = bytes(link / "tool") + b"\0--option\0"
    (entry / "cmdline").write_bytes(arguments)
    reader = KERNEL._replace(read_link=mock.Mock(side_effect=PermissionError))
    directories = (tmp_path, target, table, entry)
    times = [path.stat().st_mtime_ns for path in directories]
    names = set(tmp_path.rglob("*"))

    assert runs_within(target, table, reader) is expected, location
    assert [path.stat().st_mtime_ns for path in directories] == times, location
    assert set(tmp_path.rglob("*")) == names, location
    assert program.read_bytes() == b"retained", program
    assert (entry / "cmdline").read_bytes() == arguments, entry


@pytest.mark.parametrize("error", [FileNotFoundError, PermissionError])
def test_failed_close_vetoes(tmp_path: Path, error: type[OSError]) -> None:
    """A failure after the real close must never yield a negative result."""
    entry = tmp_path / "1"
    entry.mkdir()
    (entry / "exe").symlink_to(entry / "program")
    (entry / "cmdline").write_bytes(b"other\0")

    close = _closing(error())
    reader = KERNEL._replace(close_directory=close)
    assert runs_within(entry, tmp_path, reader) is Observation.UNKNOWN, error
    close.assert_called_once()


@pytest.mark.parametrize("error", [OSError, RuntimeError])
def test_argument_resolution_failure(tmp_path: Path, error: type[Exception]) -> None:
    """The directory closes before the refused-link fallback can fail."""
    entry = tmp_path / "1"
    entry.mkdir()
    argument = tmp_path / "other"
    calls = mock.Mock()
    calls.attach_mock(mock.Mock(wraps=KERNEL.close_directory), "close")
    calls.attach_mock(mock.Mock(side_effect=error("lookup")), "resolve")
    reader = KERNEL._replace(
        read_link=mock.Mock(side_effect=PermissionError),
        read_path=mock.Mock(return_value=bytes(argument)),
        resolve_program=calls.resolve,
        close_directory=calls.close,
    )
    if error is RuntimeError:
        with pytest.raises(RuntimeError, match="lookup"):
            runs_within(entry, tmp_path, reader)
    else:
        assert runs_within(entry, tmp_path, reader) is Observation.UNKNOWN, error
    assert calls.mock_calls == [
        mock.call.close(mock.ANY),
        mock.call.resolve(argument),
    ], error


@pytest.mark.parametrize(
    ("read_error", "close_error"),
    [
        (RuntimeError, None),
        (KeyboardInterrupt, None),
        (RuntimeError, PermissionError),
        (KeyboardInterrupt, FileNotFoundError),
        (OSError, KeyboardInterrupt),
    ],
)
def test_read_and_close_failures(
    tmp_path: Path,
    read_error: type[BaseException],
    close_error: type[BaseException] | None,
) -> None:
    """A close error cannot disguise a propagating failure as an OS verdict."""
    (tmp_path / "1").mkdir()
    primary = read_error("private read detail")
    secondary = close_error("private close detail") if close_error else None

    close = _closing(secondary)
    reader = KERNEL._replace(
        read_link=mock.Mock(side_effect=primary), close_directory=close
    )
    expected = secondary if isinstance(primary, OSError) else primary
    assert expected is not None, "the scripted case must propagate"
    with pytest.raises(type(expected)) as raised:
        runs_within(tmp_path, tmp_path, reader)
    close.assert_called_once()
    assert raised.value is expected, raised
    notes = []
    if close_error and expected is primary:
        notes.append(f"Process directory close also failed ({close_error.__name__})")
    assert getattr(expected, "__notes__", []) == notes, expected


def _closing(secondary: BaseException | None) -> mock.Mock:
    """Observe the real close and optionally report failure afterwards.

    Returns
    -------
    mock.Mock
        A counted process directory release.
    """

    def release(descriptor: int) -> None:
        """Return the real descriptor before simulating a close failure."""
        KERNEL.close_directory(descriptor)
        if secondary is not None:
            raise secondary

    return mock.Mock(side_effect=release)
