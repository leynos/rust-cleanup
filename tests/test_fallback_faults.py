"""Contracts for the fallback survey's fail-closed branches.

The survey turns every inspection failure into a bounded decline rather than an
exception, and stops the walk when a veto or the entry budget is reached. These
contracts exercise those branches with scripted readers, so the conservative
behaviour is pinned without constructing a fragile filesystem.
"""

import functools
import typing as typ

import pytest
from cargo_fixture_support import write_fingerprint_record, write_rmeta
from fault_doubles import raises_oserror, raises_runtime_error

from rust_cleanup import fallback_survey
from rust_cleanup.fallback import GIT_ABSENT, GIT_IGNORED, GIT_OWNED
from rust_cleanup.fallback_survey import MAX_ENTRIES
from rust_cleanup.read_notices import DISCARD

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.provenance_store import ProvenanceStore

survey = functools.partial(fallback_survey.survey, notices=DISCARD)


def _broken_scan(_directory: Path, limit: int | None = None) -> tuple[object, ...]:
    """Raise as an unreadable directory listing would.

    Raises
    ------
    PermissionError
        Always.
    """
    del limit
    raise PermissionError(5, "cannot list")


def test_an_unlistable_root_records_unreadable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A root that cannot be listed declines as unreadable, not raising."""
    candidate = tmp_path / "target"
    candidate.mkdir()
    monkeypatch.setattr(fallback_survey, "scan_entries", _broken_scan)

    observation = survey(candidate, ownership=lambda _path: GIT_IGNORED)

    assert observation.unreadable, "an unlistable root was not recorded as unreadable"


def test_an_unreadable_identity_records_unreadable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A candidate whose own status cannot be read declines as unreadable."""
    candidate = tmp_path / "target"
    candidate.mkdir()

    monkeypatch.setattr(fallback_survey.os, "lstat", raises_oserror("cannot stat"))

    observation = survey(candidate, ownership=lambda _path: GIT_IGNORED)

    assert observation.unreadable, "an unreadable candidate was not recorded"


def test_a_symlink_root_records_the_symlink_veto(tmp_path: Path) -> None:
    """A candidate that is itself a link is declined rather than walked."""
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)

    observation = survey(link, ownership=lambda _path: GIT_IGNORED)

    assert observation.has_symlink, "a symlink root was not recorded as a veto"


def test_the_entry_budget_stops_the_walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tree past the entry budget is recorded as unreadable."""
    candidate = tmp_path / "target"
    (candidate / "debug").mkdir(parents=True)
    monkeypatch.setattr(fallback_survey, "MAX_ENTRIES", 0)

    observation = survey(candidate, ownership=lambda _path: GIT_IGNORED)

    assert observation.unreadable, "the exhausted entry budget was not recorded"


def test_an_unreadable_profile_container_declines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A profile that exists but cannot be read declines as unreadable."""
    candidate = tmp_path / "target"
    (candidate / "debug" / "deps").mkdir(parents=True)

    monkeypatch.setattr(
        fallback_survey.unit_evidence.cargo_artefacts,
        "profile_families",
        raises_oserror("cannot inspect profile"),
    )

    observation = survey(candidate, ownership=lambda _path: GIT_IGNORED)

    assert observation.unreadable, "an unreadable profile was not recorded"


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        pytest.param(GIT_ABSENT, GIT_ABSENT, id="absent"),
        pytest.param(GIT_OWNED, GIT_OWNED, id="owned"),
        pytest.param("unrecognized", GIT_ABSENT, id="unrecognized"),
    ],
)
def test_a_git_answer_is_reported_when_it_can_affect_the_verdict(
    tmp_path: Path, answer: str, expected: str
) -> None:
    """A recognized Git answer is reported; an unrecognized one becomes absent.

    The candidate carries two validated families, so the survey actually asks
    Git and the answer is not short-circuited away.

    Parameters
    ----------
    tmp_path : Path
        Test directory.
    answer : str
        The answer the scripted adapter returns.
    expected : str
        The answer the survey must report.
    """
    candidate = tmp_path / "target"
    profile = candidate / "debug"
    write_fingerprint_record(profile)
    write_rmeta(profile)

    observation = survey(candidate, ownership=lambda _path: answer)

    assert observation.git == expected, (
        f"the survey reported {observation.git!r} for {answer!r}"
    )


def test_a_raising_git_adapter_is_reported_as_absent(tmp_path: Path) -> None:
    """An adapter that raises cannot vouch for a candidate.

    The candidate carries two validated families, so the survey actually asks
    Git and the raising adapter is exercised.
    """
    candidate = tmp_path / "target"
    profile = candidate / "debug"
    write_fingerprint_record(profile)
    write_rmeta(profile)

    observation = survey(candidate, ownership=raises_runtime_error())

    assert observation.git == GIT_ABSENT, "a raising adapter was not reported as absent"


def test_a_record_store_error_is_not_a_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A store that raises during revalidation contributes no evidence."""
    candidate = tmp_path / "target"
    (candidate / "debug" / "deps").mkdir(parents=True)

    class BrokenStore:
        """A store whose read raises."""

        def read(self, _path: Path) -> None:
            """Raise as an unreadable store would.

            Raises
            ------
            OSError
                Always.
            """
            raise OSError(5, "store unreadable")

    store = typ.cast("ProvenanceStore", BrokenStore())
    observation = survey(candidate, ownership=lambda _path: GIT_IGNORED, records=store)

    assert not observation.record_matched, "an erroring store produced a match"


def test_the_entry_budget_is_a_positive_limit() -> None:
    """The documented entry budget is a positive, finite bound."""
    assert MAX_ENTRIES > 0, "the entry budget must bound the walk"
