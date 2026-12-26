"""Contracts for enrolling verified output and using a record as evidence.

A record is created in two ways: an explicit ``--trust-output`` invocation, and
a real sweep that has just accepted a target. Both must be revalidated before
the record is used, and neither may bypass the Git rule or the tree vetoes.

These contracts run the explicit command against a real directory and run the
fallback rule with a real store, so the record's whole lifecycle is exercised
rather than a stubbed one.
"""

import functools
import shutil
import typing as typ
from unittest import mock

import pytest
from cargo_fixture_support import write_fingerprint_record
from deletion_support import RecordingDeleter
from ext4_support import ext4_or_skip, requires_ext4, requires_git
from fallback_support import add_source_marker, remove_fingerprint_family
from fault_doubles import raises_oserror
from git_repo_support import init_repository
from provenance_support import enroled_store
from provenance_support import store_in as _store
from sweep_support import inert_sweep

from rust_cleanup import fallback_survey, provenance_store
from rust_cleanup.bounded_reads import DISCARD
from rust_cleanup.cli import main
from rust_cleanup.provenance import RECORD_IDENTITY_CHANGED, record_for, revalidate
from rust_cleanup.provenance_store import ProvenanceStore

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

checker_for = functools.partial(
    fallback_survey.checker_for,
    on_normal_read=lambda _: None,
    on_unread_record=lambda *_: None,
)
survey = functools.partial(fallback_survey.survey, notices=DISCARD)


def _isolated_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ProvenanceStore:
    """Point the default provenance location at the test's own directory.

    Returns
    -------
    ProvenanceStore
        The store the command line will use.
    """
    state_home = tmp_path / "xdg-state"
    monkeypatch.setenv("XDG_STATE_HOME", str(state_home))
    return ProvenanceStore()


@pytest.mark.parametrize(
    "extra",
    [
        pytest.param(["--dry-run"], id="dry-run"),
        pytest.param(["POSITIONAL"], id="positional-path"),
        pytest.param(["--normal-stale-after", "4h"], id="retention-override"),
    ],
)
def test_trust_output_rejects_sweep_arguments(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    extra: list[str],
) -> None:
    """``--trust-output`` refuses to discard a sweep the operator also asked for.

    Parameters
    ----------
    tmp_path : Path
        Test directory the candidate is created under.
    monkeypatch : pytest.MonkeyPatch
        Fixture that isolates the state location.
    capsys : pytest.CaptureFixture[str]
        Capture fixture holding the reported error.
    extra : list[str]
        The conflicting sweep argument added beside ``--trust-output``.
    """
    _isolated_state(monkeypatch, tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()

    resolved = [str(tmp_path) if value == "POSITIONAL" else value for value in extra]
    status = main(["--trust-output", str(candidate), *resolved])

    captured = capsys.readouterr()
    assert status == 2, "a conflicting invocation did not report a usage error"
    assert "cannot be combined" in captured.err, (
        f"the conflict was not explained: {captured.err!r}"
    )


@requires_ext4
def test_trust_output_records_a_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--trust-output`` records the named directory and exits without sweeping."""
    ext4_or_skip(tmp_path)
    store = _isolated_state(monkeypatch, tmp_path)
    candidate = tmp_path / "target"
    (candidate / "debug" / "deps").mkdir(parents=True)

    status = main(["--trust-output", str(candidate)])

    captured = capsys.readouterr()
    assert status == 0, f"the command failed: {captured.err!r}"
    assert store.read(candidate) is not None, "the directory was not recorded"
    assert "Recorded verified output" in captured.out, (
        f"the confirmation was not printed: {captured.out!r}"
    )


def test_trust_output_rejects_a_missing_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A path that does not exist fails the invocation with a clear message."""
    _isolated_state(monkeypatch, tmp_path)

    status = main(["--trust-output", str(tmp_path / "absent")])

    captured = capsys.readouterr()
    assert status == 1, "a missing directory was accepted"
    assert "does not exist" in captured.err, (
        f"the failure was not explained: {captured.err!r}"
    )


@requires_ext4
def test_trust_output_reports_an_unrecordable_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A directory the platform cannot identify is reported, not silently kept."""
    ext4_or_skip(tmp_path)
    _isolated_state(monkeypatch, tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    with mock.patch.object(provenance_store, "record_for", return_value=None):
        status = main(["--trust-output", str(candidate)])

    captured = capsys.readouterr()
    assert status == 1, "an unrecordable directory reported success"
    assert "cannot record verified output" in captured.err, (
        f"the refusal was not explained: {captured.err!r}"
    )


def _enroled_candidate(tmp_path: Path) -> tuple[Path, ProvenanceStore]:
    """Create a repository whose candidate carries one family and a record.

    Returns
    -------
    tuple[Path, ProvenanceStore]
        The candidate and the store holding its record.
    """
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    write_fingerprint_record(candidate / "debug")
    return candidate, enroled_store(tmp_path, candidate)


def _replace_with_a_lone_family(candidate: Path) -> None:
    """Replace the candidate, keeping one family, so its identity changes."""
    shutil.rmtree(candidate)
    write_fingerprint_record(candidate / "debug")


# Each case mutates the enroled candidate and states what the rule must then
# answer. A record that still matches is the only accepted case.
MUTATIONS = {
    "unchanged": (None, None),
    "source-marker": (add_source_marker, "fallback-source-marker"),
    "replaced": (_replace_with_a_lone_family, "fallback-insufficient-evidence"),
    "family-removed": (remove_fingerprint_family, "fallback-insufficient-evidence"),
}


@requires_ext4
@requires_git
@pytest.mark.parametrize(
    ("mutate", "expected"),
    MUTATIONS.values(),
    ids=MUTATIONS.keys(),
)
def test_a_record_counts_as_one_evidence_unit(
    tmp_path: Path,
    mutate: cabc.Callable[[Path], None] | None,
    expected: str | None,
) -> None:
    """A matched record completes one family and never overrides a veto.

    Parameters
    ----------
    tmp_path : Path
        Test directory the repository is created under.
    mutate : collections.abc.Callable[[pathlib.Path], None] | None
        Change applied after enrolment, or ``None`` for the unchanged case.
    expected : str | None
        The token the rule must record, or ``None`` when it must accept.
    """
    ext4_or_skip(tmp_path)
    candidate, store = _enroled_candidate(tmp_path)
    if mutate is not None:
        mutate(candidate)

    assert checker_for(store)(candidate) == expected, (
        f"the rule answered wrongly after {mutate!r}"
    )


@requires_ext4
@requires_git
def test_a_replaced_directory_is_rejected_as_an_identity_change(tmp_path: Path) -> None:
    """The revalidation names the replacement, not merely that it failed."""
    ext4_or_skip(tmp_path)
    candidate, store = _enroled_candidate(tmp_path)
    _replace_with_a_lone_family(candidate)

    check = revalidate(store.read(candidate), candidate)

    assert check.reason == RECORD_IDENTITY_CHANGED, (
        f"the replacement was rejected for the wrong reason: {check.reason!r}"
    )


@requires_ext4
@requires_git
def test_a_real_sweep_records_an_accepted_target(tmp_path: Path) -> None:
    """A target a sweep accepts is recorded for a later partial cleanup."""
    ext4_or_skip(tmp_path)
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    candidate.mkdir()
    (candidate / "CACHEDIR.TAG").touch()
    store = _store(tmp_path)

    outcome = inert_sweep(
        repository, tmp_path, provenance=store, delete_directory=RecordingDeleter()
    )

    assert outcome.scanned == 1, "the target was not discovered"
    assert record_for(candidate) is not None, "the fixture had no identity"
    assert store.read(candidate) is not None, (
        "an accepted target was not recorded by the sweep"
    )


@requires_ext4
@requires_git
def test_a_dry_run_writes_no_record(tmp_path: Path) -> None:
    """A dry run writes nothing, including a provenance record."""
    ext4_or_skip(tmp_path)
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    candidate.mkdir()
    (candidate / "CACHEDIR.TAG").touch()
    store = _store(tmp_path)

    outcome = inert_sweep(repository, tmp_path, provenance=store, dry_run=True)

    assert outcome.scanned == 1, "the target was not discovered"
    assert store.read(candidate) is None, "a dry run wrote a provenance record"


@requires_ext4
@requires_git
def test_the_survey_reports_a_matched_record(tmp_path: Path) -> None:
    """The survey carries the record fact, so the rule can count it once."""
    ext4_or_skip(tmp_path)
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    profile = candidate / "debug"
    write_fingerprint_record(profile)
    store = enroled_store(tmp_path, candidate)

    observation = survey(candidate, records=store)

    assert observation.record_matched, "the survey did not report the record"
    assert observation.families == {"fingerprint"}, "the survey lost the live family"


def test_an_uninspectable_trust_path_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A path whose status cannot be read is reported, not silently skipped."""
    _isolated_state(monkeypatch, tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()

    monkeypatch.setattr(
        type(candidate), "is_dir", raises_oserror("cannot inspect"), raising=False
    )

    status = main(["--trust-output", str(candidate)])

    captured = capsys.readouterr()
    assert status == 1, "an uninspectable path reported success"
    assert "cannot record verified output" in captured.err, (
        f"the refusal was not explained: {captured.err!r}"
    )
