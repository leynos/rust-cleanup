"""The survey's contracts for a record it cannot read, and for asking Git."""

import errno
import functools
import os
import tempfile
import typing as typ
from pathlib import Path

import pytest
from cargo_fixture_support import (
    write_dep_info,
    write_incremental_session,
    write_rmeta,
)
from ext4_support import requires_git
from fallback_support import (
    add_source_marker,
    build_candidate,
    partial_target,
)
from git_repo_support import init_repository
from hypothesis import given, settings
from hypothesis import strategies as st
from notice_support import KeptEvents, scripted_opener
from sweep_support import inert_sweep

from rust_cleanup import bounded_reads, cargo_artefacts, fallback, fallback_survey
from rust_cleanup.provenance import RecordCheck
from rust_cleanup.provenance_store import ProvenanceStore
from rust_cleanup.read_notices import DISCARD

_WRITERS = {
    "metadata": write_rmeta,
    "dep-info": write_dep_info,
    "incremental": write_incremental_session,
}


def _fail_reads(
    patch: pytest.MonkeyPatch, refusal: int, then: int | None = None
) -> None:
    """Have the fingerprint reader open through a scripted kernel."""
    opener = scripted_opener(refusal, then)
    reader = functools.partial(bounded_reads.read_record, opener=opener)
    patch.setattr(cargo_artefacts, "read_record", reader)


@requires_git
@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any directory")
def test_an_incomplete_scan_still_reports_its_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The sweep deletes nothing, and says which reads renewed a record."""
    repository = init_repository(tmp_path / "repo")
    candidate = partial_target(repository)
    sealed = repository / "sealed"
    sealed.mkdir()
    _fail_reads(monkeypatch, errno.EPERM)
    events = KeptEvents()

    sealed.chmod(0)
    try:
        outcome = inert_sweep(repository, tmp_path, events=events)
    finally:
        sealed.chmod(0o700)

    assert outcome.discovery_failed, "the scan was complete"
    assert candidate.exists(), "an incomplete scan deleted a target"
    assert events.evidence_reads() == [("refused", "eperm", 1)], (
        "the sweep said nothing"
    )


@requires_git
@pytest.mark.parametrize("retry", [errno.ENOENT, errno.ENOTDIR])
def test_a_sweep_reports_a_refusal_whose_record_then_went(
    retry: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The event is emitted though the retry found no record."""
    repository = init_repository(tmp_path / "repo")
    partial_target(repository)
    _fail_reads(monkeypatch, errno.EPERM, retry)
    events = KeptEvents()

    inert_sweep(repository, tmp_path, events=events)

    assert events.evidence_reads() == [("refused", "eperm", 1)], "the sweep's events"


@pytest.mark.parametrize("vetoed", [False, True], ids=["enough", "vetoed"])
def test_git_is_asked_once_and_not_for_a_vetoed_candidate(
    *, vetoed: bool, tmp_path: Path
) -> None:
    """The survey puts the question only where the answer can matter."""
    candidate = partial_target(tmp_path)
    if vetoed:
        add_source_marker(candidate)
    asked: list[Path] = []

    def ownership(path: Path) -> str:
        """Note the question.

        Returns
        -------
        str
            ``ignored``.
        """
        asked.append(path)
        return "ignored"

    fallback_survey.survey(candidate, ownership=ownership, notices=DISCARD)

    assert asked == ([] if vetoed else [candidate]), "questions put to Git"


@requires_git
@pytest.mark.parametrize(
    ("refusal", "expected"),
    [
        (None, None),
        (errno.EPERM, None),
        (errno.EACCES, "fallback-insufficient-evidence"),
    ],
    ids=["readable", "refused", "unread"],
)
def test_the_default_check_decides_as_a_survey_that_reports_nothing(
    refusal: int | None,
    expected: str | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``fallback_check`` is that survey and the rule, refused record or not."""
    candidate = partial_target(init_repository(tmp_path / "repo"))
    if refusal is not None:
        _fail_reads(monkeypatch, refusal)

    surveyed = fallback.decline(fallback_survey.survey(candidate, notices=DISCARD))

    assert (fallback.fallback_check(candidate), surveyed) == (expected, expected), (
        "the default check decided otherwise"
    )


class _Case(typ.NamedTuple):
    """What surrounds the fingerprint record."""

    others: frozenset[str]
    veto: str | None
    git: str
    recorded: bool


_CASES = st.builds(
    _Case,
    others=st.frozensets(st.sampled_from(sorted(_WRITERS))),
    veto=st.sampled_from([None, "source", "repository", "symlink"]),
    git=st.sampled_from(["ignored", "owned", "absent"]),
    recorded=st.booleans(),
)
_OTHER_ERRNOS = st.sampled_from(sorted(set(errno.errorcode) - {errno.EPERM}))
# How the record stays unread: at once, or on the retry after a refused flag.
_FAILURES = st.one_of(
    st.tuples(_OTHER_ERRNOS, st.none()),
    st.tuples(st.just(errno.EPERM), _OTHER_ERRNOS),
)


def _decided(candidate: Path, case: _Case) -> str | None:
    """Apply the rule to one survey, with Git and the record as drawn.

    Returns
    -------
    str | None
        The decline token.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            fallback_survey,
            "revalidate",
            lambda *_: RecordCheck(matched=case.recorded),
        )
        seen = fallback_survey.survey(
            candidate,
            ownership=lambda _: case.git,
            records=ProvenanceStore(candidate.parent / "records"),
            notices=DISCARD,
        )
    return fallback.decline(seen)


def _surround(candidate: Path, veto: str | None) -> None:
    """Add the drawn veto to ``candidate``."""
    match veto:
        case "source":
            add_source_marker(candidate)
        case "repository":
            (candidate / ".git").mkdir()
        case "symlink":
            (candidate / "escape").symlink_to(candidate.parent)


def test_a_read_record_admits_what_an_unread_or_absent_one_does_not(
    tmp_path: Path,
) -> None:
    """The baseline for the property: the fingerprint evidence does count."""
    case = _Case(frozenset({"metadata"}), veto=None, git="ignored", recorded=False)
    candidate = build_candidate(tmp_path, "fingerprint", *case.others)
    read = _decided(candidate, case)
    with pytest.MonkeyPatch.context() as patch:
        _fail_reads(patch, errno.EACCES)
        unread = _decided(candidate, case)
    (record,) = candidate.glob("debug/.fingerprint/*/*.json")
    record.unlink()
    absent = _decided(candidate, case)

    short = "fallback-insufficient-evidence"
    assert (read, unread, absent) == (None, short, short), "the record did not count"


@settings(max_examples=60)
@given(case=_CASES, failure=_FAILURES)
def test_an_unread_record_decides_as_an_absent_one(
    case: _Case, failure: tuple[int, int | None]
) -> None:
    """The other evidence decides alone, and admits nothing new."""
    with tempfile.TemporaryDirectory() as directory:
        candidate = build_candidate(Path(directory), "fingerprint", *case.others)
        _surround(candidate, case.veto)
        plain = _decided(candidate, case)
        with pytest.MonkeyPatch.context() as patch:
            _fail_reads(patch, *failure)
            unread = _decided(candidate, case)
        (record,) = candidate.glob("debug/.fingerprint/*/*.json")
        record.unlink()
        absent = _decided(candidate, case)

    assert unread == absent, "an unread record counted for or against"
    assert plain is None or unread is not None, "a declined target was admitted"
