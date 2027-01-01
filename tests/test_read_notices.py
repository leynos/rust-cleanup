"""Check what the fallback reports of reads and queries it could not make.

A record's access time is age evidence (design §11.7), so an operator has to be
able to see that a record was renewed or left unread. Events carry counts and
``errno`` names, never a path.
"""

import errno
import functools
import os
import typing as typ

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from rust_cleanup import bounded_reads, cargo_artefacts, fallback, observability
from rust_cleanup.fallback_git import QueryFailed, ask_git
from rust_cleanup.read_notices import ReadNotices

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def _reported(notices: ReadNotices) -> list[dict[str, object]]:
    """Report through the real emitter, which drops what it does not know.

    Returns
    -------
    list[dict[str, object]]
        The records a sink received.
    """
    records: list[dict[str, object]] = []

    class Sink:
        """Keep each record."""

        def emit(self, record: cabc.Mapping[str, object]) -> None:
            """Keep one."""
            records.append(dict(record))

    events = observability.EventEmitter(Sink())
    notices.publish(events, correlation="run_1", dry_run=False)
    return records


def _record(operation: str, outcome: str, error: str, count: int) -> dict[str, object]:
    """Write the one event expected of a kind of notice.

    Returns
    -------
    dict[str, object]
        The whole record, so that no other field can be in it.
    """
    return {
        "operation": operation,
        "lifecycle": "finish",
        "outcome": outcome,
        "error": error,
        "count": count,
        "dry_run": False,
        "correlation": "run_1",
    }


def _opener(refusal: int, then: int | None = None) -> cabc.Callable[[Path, int], int]:
    """Make an opener that refuses the flag, and may refuse the retry too.

    Returns
    -------
    collections.abc.Callable[[pathlib.Path, int], int]
        The opener.
    """

    def opening(path: Path, flags: int) -> int:
        """Fail as asked, or open.

        Returns
        -------
        int
            The descriptor.

        Raises
        ------
        OSError
            As the case says.
        """
        code = refusal if flags & os.O_NOATIME else then
        if code is not None:
            raise OSError(code, os.strerror(code))
        return os.open(path, flags)

    return opening


@pytest.mark.parametrize(
    ("refusal", "then", "expected"),
    [
        (errno.EPERM, None, bounded_reads.Evidence(b"{}", refused=True)),
        (errno.EPERM, errno.EIO, bounded_reads.Unreadable(errno.EIO, refused=True)),
        (errno.EACCES, None, bounded_reads.Unreadable(errno.EACCES)),
        (errno.ENOENT, None, None),
    ],
    ids=["refused", "refused-then-failed", "failed", "absent"],
)
def test_a_read_says_which_of_the_ways_it_ended(
    refusal: int, then: int | None, expected: object, tmp_path: Path
) -> None:
    """A record left unread is not the same result as no record."""
    record = tmp_path / "lib.json"
    record.write_bytes(b"{}")

    found = bounded_reads.read_record(record, 16, _opener(refusal, then))

    assert found == expected, "result"


@pytest.mark.parametrize(
    ("code", "events"),
    [
        (errno.EPERM, [("refused", "eperm")]),
        (errno.EACCES, [("failed", "eacces")]),
        (errno.ENOENT, []),
    ],
    ids=["refused", "failed", "absent"],
)
def test_a_fingerprint_read_is_reported_without_its_path(
    code: int,
    events: list[tuple[str, str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two records give one event of each kind, with a count of two."""
    for name in ("one", "two"):
        record = tmp_path / ".fingerprint" / name
        record.mkdir(parents=True)
        (record / "lib.json").write_bytes(b"not a record")
    reader = functools.partial(bounded_reads.read_record, opener=_opener(code))
    monkeypatch.setattr(cargo_artefacts, "read_record", reader)
    notices = ReadNotices()

    held = cargo_artefacts.has_fingerprint_record(
        tmp_path, notices=notices.for_target(tmp_path)
    )

    assert not held, "neither record parses"
    assert _reported(notices) == [
        _record("evidence_read", outcome, error, 2) for outcome, error in events
    ], "events"


def test_a_failed_git_query_is_reported_without_its_path(tmp_path: Path) -> None:
    """The error's name is all that the event says of it."""
    notices = ReadNotices()
    notices.for_target(tmp_path).git_failed("eio")

    assert _reported(notices) == [_record("git_query", "failed", "eio", 1)], "events"


def _raising(error: Exception) -> cabc.Callable[[object], str]:
    """Make a query that fails.

    Returns
    -------
    collections.abc.Callable[[object], str]
        It raises ``error``.
    """

    def query(_path: object) -> str:
        """Fail with the error given."""
        raise error

    return query


_ANSWERS = st.sampled_from(["ignored", "owned", "absent"]) | st.text(max_size=12)
_ERRORS = st.one_of(
    st.sampled_from(sorted(errno.errorcode)).map(lambda code: OSError(code, "x")),
    st.builds(OSError),
    st.builds(RuntimeError),
)


@example(answer="ignored", vetoed=False, units=2)
@example(answer="owned", vetoed=False, units=2)
@given(answer=_ANSWERS, vetoed=st.booleans(), units=st.integers(0, 4))
def test_git_is_asked_only_if_its_answer_matters(
    *, answer: str, vetoed: bool, units: int
) -> None:
    """A question not put gives ``absent``; one put gives a known answer."""
    asked: list[None] = []

    def ask() -> str:
        """Note the question.

        Returns
        -------
        str
            The drawn answer.
        """
        asked.append(None)
        return answer

    view = fallback.git_view(ask, vetoed=vetoed, evidence_units=units)

    if vetoed or units < 2:
        assert (asked, view) == ([], "absent"), "Git was asked for nothing"
    else:
        known = answer if answer in {"ignored", "owned"} else "absent"
        assert (len(asked), view) == (1, known), "the answer was changed"


@given(error=_ERRORS)
def test_a_query_that_fails_is_a_value_that_reads_as_absent(
    error: Exception,
) -> None:
    """Both kinds of failure are named, and neither is an answer."""
    found = ask_git(typ.cast("Path", None), _raising(error))

    assert isinstance(found, QueryFailed), "the failure was not returned"
    assert found.error.islower(), found.error
    view = fallback.git_view(lambda: found, vetoed=False, evidence_units=2)
    assert view == "absent", "a failure was read as an answer"


def test_any_other_fault_is_raised() -> None:
    """A programming error is not taken for Git's silence."""
    with pytest.raises(KeyError):
        ask_git(typ.cast("Path", None), _raising(KeyError("x")))
