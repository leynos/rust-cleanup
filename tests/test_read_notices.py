"""Check what the fallback reports of reads and queries it could not make.

A record's access time is age evidence (design §11.7), so an operator has to be
able to see that a record was renewed or left unread. Events carry counts and
``errno`` names, never a path.
"""

import collections
import errno
import functools
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - scripting Git's results.
import typing as typ
from pathlib import Path

import pytest
from cargo_fixture_support import write_incremental_session
from hypothesis import example, given
from hypothesis import strategies as st
from notice_support import scripted_opener

from rust_cleanup import (
    bounded_reads,
    cargo_artefacts,
    fallback,
    fallback_survey,
    git_evidence,
    observability,
)
from rust_cleanup.fallback_git import QueryFailed, ask_git
from rust_cleanup.read_notices import ReadNotices

if typ.TYPE_CHECKING:
    import collections.abc as cabc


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

    found = bounded_reads.read_record(record, 16, scripted_opener(refusal, then))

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
    reader = functools.partial(bounded_reads.read_record, opener=scripted_opener(code))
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
    code = getattr(error, "errno", None)
    named = errno.errorcode[code] if code else type(error).__name__
    assert found.error == named.lower(), found.error
    view = fallback.git_view(lambda: found, vetoed=False, evidence_units=2)
    assert view == "absent", "a failure was read as an answer"


def test_any_other_fault_is_raised() -> None:
    """A programming error is not taken for Git's silence."""
    with pytest.raises(KeyError):
        ask_git(typ.cast("Path", None), _raising(KeyError("x")))


@pytest.mark.parametrize(
    ("failure", "error"),
    [("missing", "no_git"), ("timeout", "timeout"), ("unstartable", "eacces")],
)
def test_a_git_that_cannot_be_asked_is_reported(
    failure: str, error: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The default adapter reads it as ``absent``, and says that it did."""

    def run(*_arguments: object, **_options: object) -> typ.NoReturn:
        """Fail as the drawn case does.

        Raises
        ------
        subprocess.TimeoutExpired
            For the timeout.
        OSError
            Otherwise.
        """
        if failure == "timeout":
            raise subprocess.TimeoutExpired("git", 1)
        raise OSError(errno.EACCES, "refused")

    found = None if failure == "missing" else "/usr/bin/git"
    monkeypatch.setattr(git_evidence, "git_executable", lambda: found)
    monkeypatch.setattr(git_evidence.subprocess, "run", run)
    notices = ReadNotices()
    for name in ("deps", "incremental"):
        (tmp_path / "debug" / name).mkdir(parents=True)
    (tmp_path / "debug" / "deps" / "a.d").write_text("a: src/lib.rs\n", "utf-8")
    write_incremental_session(tmp_path / "debug")

    seen = notices.for_target(tmp_path)
    observation = fallback_survey.survey(tmp_path, notices=seen)

    assert observation.git == "absent", "an unanswered query was an answer"
    assert _reported(notices) == [_record("git_query", "failed", error, 1)], "events"


@pytest.mark.parametrize("asked", ["check-ignore", "ls-files"])
def test_a_question_git_refuses_is_reported_and_decides_as_before(
    asked: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inside a repository, a failing status leaves the question unanswered."""

    def run(
        arguments: list[str], **_options: object
    ) -> subprocess.CompletedProcess[bytes]:
        """Find the repository, ignore the path, and fail the drawn question.

        Returns
        -------
        subprocess.CompletedProcess[bytes]
            The scripted result.
        """
        if "rev-parse" in arguments:
            return subprocess.CompletedProcess(arguments, 0, bytes(tmp_path) + b"\n")
        return subprocess.CompletedProcess(arguments, 128 if asked in arguments else 0)

    monkeypatch.setattr(git_evidence, "git_executable", lambda: "/usr/bin/git")
    monkeypatch.setattr(git_evidence.subprocess, "run", run)
    errors: list[str] = []

    view = git_evidence.git_ownership(tmp_path, unanswered=errors.append)

    expected = "absent" if asked == "check-ignore" else "owned"
    assert (view, errors) == (expected, ["exit_status"]), "view and report"


@pytest.mark.parametrize("retry", [errno.ENOENT, errno.ENOTDIR, None])
def test_a_refusal_is_kept_whatever_the_retry_finds(
    retry: int | None, tmp_path: Path
) -> None:
    """The record can go, or stop being a file, between the two opens."""

    def opener(_path: Path, flags: int) -> int:
        """Refuse the flag, then fail as drawn or open a directory.

        Returns
        -------
        int
            A descriptor of the directory.

        Raises
        ------
        OSError
            For the flag, and for a drawn failure of the retry.
        """
        code = errno.EPERM if flags & os.O_NOATIME else retry
        if code:
            raise OSError(code, os.strerror(code))
        return os.open(tmp_path, os.O_RDONLY)

    found = bounded_reads.read_record(tmp_path / "record", 16, opener=opener)

    assert found == bounded_reads.Evidence(b"", refused=True), found


_CODES = st.sampled_from([errno.EACCES, errno.EIO, errno.ELOOP, errno.ESTALE])
_NOTICES = st.lists(
    st.tuples(
        st.integers(0, 2),
        st.one_of(
            st.tuples(st.just("refused"), st.none()),
            st.tuples(st.just("unread"), _CODES),
            st.tuples(st.just("query"), st.sampled_from(["eio", "runtimeerror"])),
        ),
    ),
    max_size=30,
)


@given(drawn=_NOTICES)
def test_each_kind_of_notice_is_one_event_counting_every_one(
    drawn: list[tuple[int, tuple[str, int | str | None]]],
) -> None:
    """The count is of notices, over all targets, and no event holds a path."""
    notices = ReadNotices()
    tally: collections.Counter[tuple[str, str, str]] = collections.Counter()
    for index, (kind, detail) in drawn:
        seen = notices.for_target(Path("build", f"target-{index}"))
        match kind:
            case "refused":
                seen.atime_refused()
                tally["evidence_read", "refused", "eperm"] += 1
            case "unread":
                code = typ.cast("int", detail)
                seen.open_failed(code)
                name = errno.errorcode[code].lower()
                tally["evidence_read", "failed", name] += 1
            case _:
                error = typ.cast("str", detail)
                seen.git_failed(error)
                tally["git_query", "failed", error] += 1

    events = _reported(notices)

    expected = [_record(*kind, count) for kind, count in sorted(tally.items())]
    assert events == expected, "one event for each kind, with its count"
    assert sum(typ.cast("int", e["count"]) for e in events) == len(drawn), "a total"
    assert not any("target-" in str(v) for e in events for v in e.values()), "a path"


def test_a_refused_target_is_kept_by_name() -> None:
    """The events hold no path; the preview takes the targets from here."""
    notices = ReadNotices()
    notices.for_target(Path("refused")).atime_refused()
    notices.for_target(Path("unread")).open_failed(errno.EACCES)

    assert notices.refused_targets == {Path("refused")}, "the targets kept"
