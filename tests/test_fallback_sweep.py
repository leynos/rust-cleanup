"""Sweep-level contracts for a fallback-admitted target.

Discovery and reclamation both decide whether a directory is build output. A
fallback candidate must survive *both* decisions: discovery must offer it, and
the re-check immediately before deletion must accept it on the same evidence.
Re-applying only the base rule would preserve every partially cleaned target at
the last moment, which would make the fallback useless, so these contracts run
the real sweep over a real repository and assert the deletion happens.

They also pin the opposite direction: when the tree changes between discovery
and deletion, the re-check's fresh survey declines it.
"""

import shutil
import typing as typ

import pytest
from deletion_support import RecordingDeleter
from ext4_support import requires_git
from fallback_support import (
    add_source_marker,
    partial_target,
    per_unit_partial_target,
    remove_fingerprint_family,
)
from git_repo_support import init_repository
from sweep_support import inert_sweep

from rust_cleanup import (
    bounded_reads,
    cargo_artefacts,
    fallback_survey,
    sweep_enrolment,
)
from rust_cleanup.active_build import BuildStatus
from rust_cleanup.discovery import fallback_check
from rust_cleanup.evidence import DeclineReasonChecker

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.fallback import FallbackObservation

_EVIDENCE = DeclineReasonChecker(fallback=fallback_check)


def _admitted_candidate(tmp_path: Path) -> tuple[Path, Path]:
    """Create a repository holding a candidate the fallback admits.

    Returns
    -------
    tuple[Path, Path]
        The repository and the partially cleaned candidate inside it.
    """
    repository = init_repository(tmp_path / "repo")
    return repository, partial_target(repository)


@requires_git
def test_a_fallback_target_is_deleted_by_a_real_sweep(tmp_path: Path) -> None:
    """The fallback admission survives the pre-deletion evidence re-check."""
    repository, candidate = _admitted_candidate(tmp_path)

    outcome = inert_sweep(repository, tmp_path)

    assert outcome.scanned == 1, "the fallback target was not offered at all"
    assert not outcome.discovery_failed, "the scan reported itself incomplete"
    assert outcome.deleted == 1, (
        "the fallback target was offered but preserved before deletion"
    )
    assert outcome.filesystems[0].deleted_paths == [candidate.resolve()], (
        "the deleted path was not the fallback candidate"
    )


@requires_git
def test_the_recheck_reapplies_the_fallback(tmp_path: Path) -> None:
    """A fallback-admitted directory is still accepted immediately before use."""
    _repository, candidate = _admitted_candidate(tmp_path)

    assert _EVIDENCE(candidate.resolve()) is None, (
        "the re-check declined a directory discovery admitted"
    )


@requires_git
def test_the_recheck_declines_a_tree_that_became_a_checkout(
    tmp_path: Path,
) -> None:
    """A source marker appearing after discovery protects the candidate."""
    _repository, candidate = _admitted_candidate(tmp_path)
    (candidate / "Cargo.toml").write_text("[package]\n", encoding="utf-8")

    assert _EVIDENCE(candidate.resolve()) == "source-tree", (
        "a directory that became a checkout was still admitted"
    )


@requires_git
def test_the_recheck_declines_a_tree_that_lost_a_family(
    tmp_path: Path,
) -> None:
    """Removing one family drops the candidate below the documented minimum."""
    _repository, candidate = _admitted_candidate(tmp_path)
    shutil.rmtree(candidate / "debug" / "deps")

    assert _EVIDENCE(candidate.resolve()) == "fallback-insufficient-evidence", (
        "a directory that lost a family was still admitted"
    )


@requires_git
def test_the_recheck_declines_a_directory_now_holding_a_symlink(
    tmp_path: Path,
) -> None:
    """A link appearing after discovery protects the candidate."""
    _repository, candidate = _admitted_candidate(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (candidate / "escape").symlink_to(outside, target_is_directory=True)

    assert _EVIDENCE(candidate.resolve()) == "fallback-symlink", (
        "a directory that gained a symlink was still admitted"
    )


class _MutateOnce:
    """A detector that changes the candidate on its first query.

    The reclaimer builds a fresh detector immediately before each deletion and
    asks it whether the target is free. Running a mutation here therefore lands
    between discovery and the pre-deletion evidence re-check, which is exactly
    the interval the re-check exists to close.
    """

    def __init__(self, mutate: cabc.Callable[[Path], None]) -> None:
        """Bind the change applied on the first query."""
        self._mutate = mutate
        self._done = False

    def detect(self, target_path: Path) -> BuildStatus:
        """Apply the change once, then report the target free.

        Parameters
        ----------
        target_path : Path
            Target path the caller asks about.

        Returns
        -------
        BuildStatus
            Always ``FREE``, so the evidence check is the one that decides.
        """
        if not self._done:
            self._done = True
            self._mutate(target_path)
        return BuildStatus.FREE


def _remove_all_families(target: Path) -> None:
    """Remove every validated family from the candidate.

    Both containers go, so no live family remains. A matched provenance
    record is one unit, and one unit is below the documented minimum, so the
    re-check must decline even though the sweep recorded the directory.
    """
    shutil.rmtree(target / "debug" / "deps")
    remove_fingerprint_family(target)


def _add_symlink(target: Path) -> None:
    """Add a symbolic link to the candidate."""
    outside = target.parent / "outside"
    outside.mkdir()
    (target / "escape").symlink_to(outside, target_is_directory=True)


_MUTATIONS = {
    "source-marker": add_source_marker,
    "families-removed": _remove_all_families,
    "symlink-added": _add_symlink,
}


@requires_git
@pytest.mark.parametrize("mutate", _MUTATIONS.values(), ids=_MUTATIONS.keys())
def test_a_change_between_discovery_and_deletion_preserves_the_candidate(
    tmp_path: Path, mutate: cabc.Callable[[Path], None]
) -> None:
    """The sweep re-checks a fallback candidate's evidence before deleting it.

    The mutation runs during the pre-deletion build check, after discovery has
    already offered the candidate. A sweep that reused discovery's answer would
    delete it; a sweep that re-applies the fallback preserves it and records
    ``evidence-lost``.

    Parameters
    ----------
    tmp_path : Path
        Test directory the repository is created under.
    mutate : collections.abc.Callable[[pathlib.Path], None]
        Change applied to the candidate after discovery.
    """
    repository = init_repository(tmp_path / "repo")
    candidate = partial_target(repository)

    def factory() -> _MutateOnce:
        """Return one detector that mutates the candidate only once.

        Returns
        -------
        _MutateOnce
            The single detector shared by the planning and deletion checks, so
            the change lands exactly once, after discovery.
        """
        return detector

    detector = _MutateOnce(mutate)
    outcome = inert_sweep(repository, tmp_path, detector_factory=factory)

    assert outcome.deleted == 0, "a candidate whose evidence changed was deleted"
    assert candidate.exists(), "the changed candidate was removed"
    assert outcome.protection_reasons["evidence-lost"] == 1, (
        f"the re-check did not record lost evidence: {outcome.protection_reasons!r}"
    )


class _FailingStore:
    """A provenance store whose enrolment raises and whose read finds nothing."""

    def read(self, _path: Path) -> object:
        """Report no stored record, as an empty store would.

        Returns
        -------
        object
            Always ``None``, meaning no record.
        """
        return None

    def enrol(self, _path: Path, _identity: object = None) -> object:
        """Raise as a store write failure would.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(5, "store write failed")


@requires_git
def test_a_store_failure_warns_but_does_not_fail_the_sweep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Enrolment never fails a sweep; a store error becomes a bounded warning."""
    repository, _candidate = _admitted_candidate(tmp_path)
    # The store-failure branch is reached only after a generation-bearing
    # identity is read, which needs ext4. Script that read so this contract does
    # not depend on the host filesystem.
    monkeypatch.setattr(sweep_enrolment, "directory_identity", lambda _path: object())
    warnings: list[str] = []

    outcome = inert_sweep(
        repository,
        tmp_path,
        provenance=_FailingStore(),
        warn=warnings.append,
        delete_directory=RecordingDeleter(),
    )

    assert outcome.deleted == 1, "the store failure suppressed the deletion"
    assert any("cannot record" in message for message in warnings), (
        f"the store failure was not warned about: {warnings!r}"
    )


@requires_git
def test_a_nested_manifest_appearing_after_discovery_is_refused(
    tmp_path: Path,
) -> None:
    """A cache marker added beside a nested manifest cannot slip past the re-check.

    The base classifier checks only direct children for source markers, so a
    candidate that gains ``CACHEDIR.TAG`` and a nested ``Cargo.toml`` after
    discovery would be accepted by the base rule alone. The re-check's veto-only
    walk must refuse it.
    """
    _repository, candidate = _admitted_candidate(tmp_path)
    (candidate / "CACHEDIR.TAG").touch()
    nested = candidate / "debug" / "checkout"
    nested.mkdir()
    (nested / "Cargo.toml").write_text("[package]\n", encoding="utf-8")

    reason = DeclineReasonChecker(fallback=fallback_check)(candidate.resolve())

    assert reason == "fallback-source-marker", (
        f"a nested manifest was not refused by the re-check: {reason!r}"
    )


@requires_git
@pytest.mark.parametrize(
    "layout", [partial_target, per_unit_partial_target], ids=["earlier", "per-unit"]
)
def test_the_check_of_a_newly_marked_target_reads_no_record(
    layout: cabc.Callable[[Path], Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Its vetoes need names only, so there is no renewal to go unreported."""
    repository = init_repository(tmp_path / "repo")
    candidate = layout(repository)
    read: list[Path] = []

    def refused(path: Path, _limit: int) -> bounded_reads.Evidence:
        """Note a record read, as one that renewed its access time.

        Returns
        -------
        bounded_reads.Evidence
            Nothing, with the refusal.
        """
        read.append(path)
        return bounded_reads.Evidence(b"", refused=True)

    checked: list[Path] = []
    survey_shape = fallback_survey.survey_shape

    def counted(path: Path) -> FallbackObservation:
        """Note the check before deletion, and make it.

        Returns
        -------
        FallbackObservation
            What the shape shows.
        """
        checked.append(path)
        return survey_shape(path)

    monkeypatch.setattr(fallback_survey, "survey_shape", counted)

    def active(_path: Path) -> float:
        """Mark the target once discovery is over, and report old activity.

        Returns
        -------
        float
            A time long before the sweep's.
        """
        (candidate / "CACHEDIR.TAG").write_text(
            "Signature: 8a477f597d28d172789f06886806bc55\n", "utf-8"
        )
        monkeypatch.setattr(cargo_artefacts, "read_record", refused)
        return 1.0

    outcome = inert_sweep(repository, tmp_path, activity_getter=active)

    assert checked == [candidate.resolve()], "the check before deletion did not run"
    assert outcome.filesystems[0].deleted_paths == [candidate.resolve()], "not deleted"
    assert not read, "a record was read again, with nothing told of it"
