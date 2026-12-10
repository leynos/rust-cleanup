"""Contracts for the ordered checks that guard a deletion.

Planning decides what may be reclaimed, but deletion happens later, and the
filesystem can change in between. The reclaimer therefore re-checks every
candidate immediately before removing it, and these tests pin both the order of
those checks and the fixed reason each failed check records.

The order is part of the contract. A build that started after planning is the
race the re-check exists to close, so it is named before the activity checks
that would otherwise report the same candidate as merely changed.

Evidence that has gone, and a candidate that has left the planned scope, are
contracts of their own; :mod:`test_reclamation_evidence` holds them.
"""

import typing as typ

import pytest
from conftest import make_target, synthetic_identity
from deletion_support import FailingDeleter
from test_reclamation_support import (
    CUTOFF,
    RECORDED_IDENTITY,
    FixedLock,
    ProtectEverything,
    ReclaimCase,
    RefusingLocks,
    ScriptedLock,
    diagnostic_record,
    one_reason,
    plan_for,
    reclaim,
    reclaimer_for,
)

from rust_cleanup.diagnostics import (
    PROTECT_ACTIVE_BUILD,
    PROTECT_CARGO_LOCK,
    PROTECT_RECENT,
    PROTECT_REVALIDATION_CHANGED,
    PROTECT_UNKNOWN_ACTIVITY,
    PROTECT_USAGE_UNAVAILABLE,
)
from rust_cleanup.plans import FilesystemPlan
from rust_cleanup.receipts import DECISION_RECOVERY_WATERMARK
from rust_cleanup.reclaim import TargetCandidate

if typ.TYPE_CHECKING:
    from pathlib import Path


class CheckCase(typ.NamedTuple):
    """Script the activity readings one pre-deletion check case observes.

    The fields describe one decision, so they travel together: the snapshot
    discovery recorded, the reading the immediate re-check takes, the cutoff the
    plan was built against, and the reason the pass must record.
    """

    last_activity: float
    current_activity: float | None
    cutoff_time: float
    expected_reason: str | None


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(CheckCase(100.0, 100.0, CUTOFF, None), id="unchanged-stale"),
        pytest.param(
            CheckCase(100.0, 200.0, CUTOFF, PROTECT_REVALIDATION_CHANGED),
            id="changed",
        ),
        pytest.param(
            CheckCase(100.0, None, CUTOFF, PROTECT_UNKNOWN_ACTIVITY), id="unknown"
        ),
        pytest.param(CheckCase(100.0, 100.0, 50.0, PROTECT_RECENT), id="recent"),
    ],
)
def test_every_pre_deletion_check_records_its_fixed_reason(
    tmp_path: Path, case: CheckCase
) -> None:
    """Each transition between discovery and deletion keeps its own reason.

    The unchanged-stale witness proves the checks are not protecting
    everything, and each protected witness proves one branch is live.
    """
    plan = plan_for(
        tmp_path, last_activity=case.last_activity, cutoff_time=case.cutoff_time
    )

    deleter = reclaim(plan, ReclaimCase(case.current_activity))

    if case.expected_reason is None:
        assert deleter.deleted == [plan.candidates[0].path], (
            "an unchanged stale candidate was not deleted"
        )
        assert not plan.diagnostics.protection_reasons, (
            "an eligible candidate recorded a reason: "
            f"{plan.diagnostics.protection_reasons!r}"
        )
        return
    assert not deleter.deleted, (
        f"a protected candidate was offered for deletion: {deleter.deleted!r}"
    )
    one_reason(plan.diagnostics, case.expected_reason)


def test_revalidation_unknown_activity_is_counted(tmp_path: Path) -> None:
    """A re-read that cannot establish activity is counted, not merely protected."""
    plan = plan_for(tmp_path, last_activity=100.0)

    deleter = reclaim(plan, ReclaimCase(current_activity=None))

    assert not deleter.deleted, "an unreadable candidate was deleted"
    one_reason(plan.diagnostics, PROTECT_UNKNOWN_ACTIVITY)
    assert plan.diagnostics.unknown_activity == 1, (
        "revalidation uncertainty was not counted"
    )


def test_a_failed_removal_refreshes_usage_before_the_next_decision(
    tmp_path: Path,
) -> None:
    """A partial removal can free space, so a failure still re-reads usage."""
    candidates = [
        TargetCandidate(
            make_target(tmp_path, f"crate{index}", 1),
            synthetic_identity(tmp_path),
            100.0,
            RECORDED_IDENTITY,
        )
        for index in range(2)
    ]
    plan = FilesystemPlan(diagnostic_record(tmp_path), candidates, CUTOFF, 75)
    plan.diagnostics.usage_after = 85.0
    reads = iter([74.0])

    def usage(_path: Path) -> float:
        """Return the next scripted usage reading.

        Returns
        -------
        float
            The next reading from the scripted sequence.
        """
        return next(reads)

    deleter = reclaim(
        plan,
        ReclaimCase(
            current_activity=100.0,
            delete_directory=FailingDeleter("partial removal"),
            usage_getter=usage,
        ),
    )

    assert not deleter.deleted, "a failed removal was recorded as a deletion"
    assert plan.diagnostics.failed == 1, (
        "the next decision did not stop on the re-read usage: "
        f"{plan.diagnostics.failed} attempts failed"
    )
    assert plan.diagnostics.deletion_failures[0].message == "partial removal", (
        "the failure was not recorded"
    )
    assert plan.diagnostics.usage_after == pytest.approx(74.0), (
        "usage after a failed removal was not refreshed"
    )


def test_a_build_started_after_planning_outranks_changed_activity(
    tmp_path: Path,
) -> None:
    """Build detection runs first, so the race is named rather than the symptom.

    The candidate's activity also changed after discovery, so activity alone
    would explain the preservation. Reading activity before the build check
    would therefore record ``revalidation-changed`` and hide the race, which is
    why the activity port below refuses to be consulted at all.
    """
    plan = plan_for(tmp_path, last_activity=100.0)

    def refuse(_directory: Path) -> float | None:
        """Fail if activity is read before the build check runs.

        Raises
        ------
        AssertionError
            When the forbidden operation is attempted.
        """
        message = "activity was read before the build check ran"
        raise AssertionError(message)

    deleter = reclaim(
        plan,
        ReclaimCase(
            current_activity=200.0,
            detector_factory=ProtectEverything,
            activity_getter=refuse,
        ),
    )

    assert not deleter.deleted, "a candidate owned by a live build was deleted"
    one_reason(plan.diagnostics, PROTECT_ACTIVE_BUILD)


def test_a_held_cargo_lock_protects_the_candidate_from_deletion(tmp_path: Path) -> None:
    """A held lock is direct evidence, so the candidate is not deleted.

    The lock probe runs before the activity re-check, so a held lock alone is
    enough: the activity reading is never consulted.
    """
    plan = plan_for(tmp_path, last_activity=100.0)

    def refuse(_directory: Path) -> float | None:
        """Fail if activity is read before the lock probe runs.

        Raises
        ------
        AssertionError
            When the forbidden operation is attempted.
        """
        message = "activity was read before the lock probe ran"
        raise AssertionError(message)

    deleter = reclaim(
        plan,
        ReclaimCase(
            current_activity=100.0,
            lock_probe=FixedLock(ScriptedLock.HELD),
            activity_getter=refuse,
        ),
    )

    assert not deleter.deleted, "a held Cargo lock did not protect the candidate"
    one_reason(plan.diagnostics, PROTECT_CARGO_LOCK)


def test_an_unprobeable_lock_is_treated_as_active(tmp_path: Path) -> None:
    """An unreadable lock state protects rather than counting as free."""
    plan = plan_for(tmp_path, last_activity=100.0)

    deleter = reclaim(
        plan,
        ReclaimCase(current_activity=100.0, lock_probe=FixedLock(ScriptedLock.UNKNOWN)),
    )

    assert not deleter.deleted, "an unknown lock state allowed a deletion"
    one_reason(plan.diagnostics, PROTECT_CARGO_LOCK)


def test_a_protected_build_is_named_before_the_lock_is_consulted(
    tmp_path: Path,
) -> None:
    """The build check outranks the lock probe, so a live build is named.

    Both would preserve the candidate, but only the build check names the race
    an operator can act on, so the lock probe must not run first.
    """
    plan = plan_for(tmp_path, last_activity=100.0)

    deleter = reclaim(
        plan,
        ReclaimCase(
            current_activity=100.0,
            detector_factory=ProtectEverything,
            lock_probe=RefusingLocks(),
        ),
    )

    assert not deleter.deleted, "a candidate owned by a live build was deleted"
    one_reason(plan.diagnostics, PROTECT_ACTIVE_BUILD)


def test_the_unresolved_warning_names_the_protected_count(tmp_path: Path) -> None:
    """An unmet watermark names how many candidates protection left in place."""
    protected = plan_for(tmp_path / "protected", last_activity=0.0, watermark=90)
    protected.diagnostics.usage_after = 95.0
    protected.diagnostics.protected = 1
    warnings: list[str] = []

    reclaimer_for(
        protected,
        ReclaimCase(current_activity=0.0),
        warn=warnings.append,
    ).record_outcome(protected)

    assert any("1 candidate(s) were protected" in message for message in warnings), (
        f"the protected count was missing from the warning: {warnings!r}"
    )

    unprotected = plan_for(tmp_path / "unprotected", last_activity=0.0, watermark=90)
    unprotected.diagnostics.usage_after = 95.0
    unprotected_warnings: list[str] = []

    reclaimer_for(
        unprotected,
        ReclaimCase(current_activity=0.0),
        warn=unprotected_warnings.append,
    ).record_outcome(unprotected)

    assert unprotected_warnings, "the unprotected recovery warning was not emitted"
    assert not any("candidate(s)" in message for message in unprotected_warnings), (
        "an unprotected recovery warning invented a protected count"
    )


def test_candidates_after_the_recovery_stop_are_recorded(tmp_path: Path) -> None:
    """A candidate the watermark leaves in place still receives a decision."""
    plan = plan_for(tmp_path, last_activity=0.0, watermark=90)

    deleter = reclaim(plan, ReclaimCase(current_activity=0.0))

    assert not deleter.deleted, "a recovered filesystem deleted a candidate"
    assert [target.path for target in plan.diagnostics.unprocessed] == [
        candidate.path for candidate in plan.candidates
    ], "the watermark stop left candidates without a decision"
    decisions = [target.decision for target in plan.diagnostics.unprocessed]
    assert decisions == [DECISION_RECOVERY_WATERMARK], (
        "the watermark stop recorded the wrong decision"
    )


def test_candidates_left_by_unmeasurable_usage_are_recorded(tmp_path: Path) -> None:
    """An unmeasurable filesystem leaves a diagnosable decision per candidate."""
    plan = plan_for(tmp_path, last_activity=0.0)
    plan.usage_failed = True
    assert plan.usage_failed, "the fixture did not mark usage unmeasurable"

    deleter = reclaim(plan, ReclaimCase(current_activity=0.0))

    assert not deleter.deleted, "an unmeasurable filesystem deleted a candidate"
    assert [target.decision for target in plan.diagnostics.unprocessed] == [
        PROTECT_USAGE_UNAVAILABLE
    ], "the unmeasurable stop recorded the wrong decision"
