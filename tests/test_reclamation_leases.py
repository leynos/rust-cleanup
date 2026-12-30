"""Contracts for lease-guarded reclamation.

These cases pin the ordering that makes the lease the deletion's safety
boundary: the exclusive lease is taken before any other check and released
after the removal, a busy or unanswerable lease preserves the tree, and a
path replaced after planning is named as a replacement. The registry's own
kernel-level contracts live in :mod:`test_lease_registry`.
"""

import shutil
import typing as typ

import pytest
from conftest import make_target, synthetic_identity
from deletion_support import FailingDeleter, RecordingDeleter
from lease_support import GrantedLeases, RefusingLeases
from receipts_support import decode_receipts
from test_reclamation_support import (
    CUTOFF,
    RECORDED_IDENTITY,
    ReclaimCase,
    diagnostic_record,
    one_reason,
    plan_for,
    reclaim,
)

from rust_cleanup.diagnostics import (
    PROTECT_LEASE_CUSTODY_PENDING,
    PROTECT_LEASE_HELD,
    PROTECT_LEASE_UNKNOWN,
    PROTECT_PATH_REPLACED,
    PROTECT_PATH_UNIDENTIFIED,
)
from rust_cleanup.filesystem import path_identity
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.plans import FilesystemPlan
from rust_cleanup.pressure import Mode
from rust_cleanup.receipts import LocalReceipts
from rust_cleanup.reclaim import FileIdentity, LeaseStatus, TargetCandidate

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.reclaim import FileIdentityGetter


class ProbingDeleter(RecordingDeleter):
    """Record the lease state observed while the deletion is in progress."""

    def __init__(self, registry: LeaseRegistry) -> None:
        """Bind the registry whose exclusion is observed.

        Parameters
        ----------
        registry : LeaseRegistry
            Registry the reclaimer holds its exclusive lease in.
        """
        super().__init__()
        self.registry = registry
        self.observed: list[LeaseStatus] = []

    def __call__(self, directory: Path, /) -> bool:
        """Probe ``directory`` and report whether the lease excludes others.

        Returns
        -------
        bool
            Always ``True``.
        """
        self.observed.append(self.registry.inspect(directory))
        return super().__call__(directory)


def _reclaim_with_registry(
    plan: FilesystemPlan,
    registry: LeaseRegistry,
    deleter: RecordingDeleter | FailingDeleter,
) -> RecordingDeleter | FailingDeleter:
    """Reclaim ``plan`` while holding the real registry's exclusive lease.

    Returns
    -------
    RecordingDeleter | FailingDeleter
        The deletion port the reclaimer used.
    """
    return reclaim(
        plan,
        ReclaimCase(100.0, lease_guard=registry, delete_directory=deleter),
    )


def test_a_completed_deletion_writes_its_receipt_immediately(tmp_path: Path) -> None:
    """The reclaimer records a deletion before the pass returns."""
    receipts = LocalReceipts(tmp_path / "receipts", warn=lambda _message: None)
    plan = plan_for(tmp_path, last_activity=0.0)

    reclaim(plan, ReclaimCase(0.0, receipts=receipts))
    records = decode_receipts(tmp_path / "receipts")
    receipts.close()

    assert any(
        record["decision"] == "deleted"
        and record["path"] == str(plan.candidates[0].path)
        for record in records
    ), "a completed deletion was not recorded before the pass returned"


class ReceiptProbe(RecordingDeleter):
    """Read the receipt file during the deletion that follows the first."""

    def __init__(self, directory: Path) -> None:
        """Bind the receipt directory the probe reads.

        Parameters
        ----------
        directory : pathlib.Path
            Receipt directory written by the same reclamation pass.
        """
        super().__init__()
        self.directory = directory
        self.visible: list[list[dict[str, object]]] = []

    def __call__(self, target: Path, /) -> bool:
        """Read the receipts before recording the next deletion.

        Returns
        -------
        bool
            Always ``True``.
        """
        if self.deleted:
            self.visible.append(decode_receipts(self.directory))
        return super().__call__(target)


def _two_candidate_plan(tmp_path: Path) -> FilesystemPlan:
    """Build a plan with two eligible candidates.

    Returns
    -------
    FilesystemPlan
        A plan whose candidates are examined at the cutoff time.
    """
    candidates = [
        TargetCandidate(
            make_target(tmp_path, name, 0.0),
            synthetic_identity(tmp_path),
            0.0,
            RECORDED_IDENTITY,
        )
        for name in ("first-crate", "second-crate")
    ]
    return FilesystemPlan(diagnostic_record(tmp_path), candidates, CUTOFF, None)


def test_a_receipt_is_visible_before_the_next_deletion(tmp_path: Path) -> None:
    """A decision written during one deletion is readable during the next."""
    receipts = LocalReceipts(tmp_path / "receipts", warn=lambda _message: None)
    plan = _two_candidate_plan(tmp_path)
    probe = ReceiptProbe(tmp_path / "receipts")

    reclaim(plan, ReclaimCase(0.0, receipts=receipts, delete_directory=probe))
    receipts.close()

    assert len(probe.visible) == 1, "the second deletion did not run"
    assert any(record["decision"] == "deleted" for record in probe.visible[0]), (
        "the first deletion's receipt was not visible during the next deletion"
    )


def test_reclamation_creates_the_lock_and_sidecar(tmp_path: Path) -> None:
    """The command path, unlike planning, publishes the lease registry."""
    registry = LeaseRegistry(tmp_path / "leases")
    plan = plan_for(tmp_path, last_activity=0.0)

    _reclaim_with_registry(plan, registry, RecordingDeleter())

    assert len(list(registry.directory.glob("*.lock"))) == 1, (
        "reclamation did not create the unit lock file"
    )
    assert len(list(registry.directory.glob("*.unit"))) == 1, (
        "reclamation did not publish the operator-resolvable sidecar"
    )


def _identity_plan(tmp_path: Path) -> tuple[Path, FilesystemPlan]:
    """Create a real candidate whose identity was captured before planning.

    Returns
    -------
    tuple[pathlib.Path, FilesystemPlan]
        The candidate path and the plan holding its recorded identity.
    """
    target = make_target(tmp_path, "crate", 1).resolve()
    identity = path_identity(target)
    assert identity is not None, "the fixture did not expose a directory identity"
    candidate = TargetCandidate(target, synthetic_identity(tmp_path), 100.0, identity)
    return target, FilesystemPlan(
        diagnostic_record(tmp_path), [candidate], CUTOFF, None
    )


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        pytest.param(LeaseStatus.BUSY, PROTECT_LEASE_HELD, id="busy"),
        pytest.param(
            LeaseStatus.FENCED,
            PROTECT_LEASE_CUSTODY_PENDING,
            id="custody-fence",
        ),
        pytest.param(LeaseStatus.UNKNOWN, PROTECT_LEASE_UNKNOWN, id="unknown"),
        pytest.param(LeaseStatus.ACQUIRED, PROTECT_LEASE_UNKNOWN, id="missing-holder"),
    ],
)
def test_a_refused_lease_preserves_the_candidate(
    tmp_path: Path, status: LeaseStatus, reason: str
) -> None:
    """A held or unanswerable lease protects before any other check runs."""
    plan = plan_for(tmp_path, last_activity=100.0)

    deleter = reclaim(plan, ReclaimCase(100.0, lease_guard=RefusingLeases(status)))

    assert not deleter.deleted, "a candidate with a refused lease was deleted"
    one_reason(plan.diagnostics, reason)


def test_a_candidate_without_a_recorded_identity_is_preserved(
    tmp_path: Path,
) -> None:
    """An unidentifiable path cannot be shown to hold the planned directory."""
    target = make_target(tmp_path, "crate", 1)
    candidate = TargetCandidate(target, synthetic_identity(tmp_path), 0.0)
    plan = FilesystemPlan(diagnostic_record(tmp_path), [candidate], CUTOFF, None)

    deleter = reclaim(plan, ReclaimCase(0.0))

    assert not deleter.deleted, "a candidate without an identity was deleted"
    one_reason(plan.diagnostics, PROTECT_PATH_UNIDENTIFIED)


def test_the_exclusive_lease_is_held_through_the_deletion(tmp_path: Path) -> None:
    """A managed builder cannot acquire the tree while it is being removed."""
    registry = LeaseRegistry(tmp_path / "leases")
    plan = plan_for(tmp_path, last_activity=100.0)
    deleter = ProbingDeleter(registry)

    _reclaim_with_registry(plan, registry, deleter)

    assert deleter.deleted == [plan.candidates[0].path], (
        "the deletion did not run under the lease"
    )
    assert deleter.observed == [LeaseStatus.BUSY], (
        "another holder could acquire the tree during the deletion"
    )
    assert registry.inspect(plan.candidates[0].path) is LeaseStatus.ACQUIRED, (
        "the lease was not released after the deletion"
    )


def test_a_failed_deletion_still_releases_the_lease(tmp_path: Path) -> None:
    """A recursive removal that raises does not leave an immortal lease."""
    registry = LeaseRegistry(tmp_path / "leases")
    plan = plan_for(tmp_path, last_activity=100.0)

    _reclaim_with_registry(plan, registry, FailingDeleter())

    assert plan.diagnostics.failed == 1, "the failed removal was not recorded"
    assert registry.inspect(plan.candidates[0].path) is LeaseStatus.ACQUIRED, (
        "the lease outlived the failed deletion"
    )


def _shifted_identity(identity: FileIdentity) -> FileIdentity:
    """Return a different inode on the same device.

    Returns
    -------
    FileIdentity
        The recorded device with an incremented inode.
    """
    return FileIdentity(identity.device, identity.inode + 1)


@pytest.mark.parametrize("replacement", ["regular-file", "different-inode"])
def test_a_replaced_candidate_path_is_preserved(
    tmp_path: Path, replacement: str
) -> None:
    """A path holding a different object is not what was planned."""
    target, plan = _identity_plan(tmp_path)
    if replacement == "regular-file":
        shutil.rmtree(target)
        target.write_text("replacement", encoding="utf-8")
        path_getter: FileIdentityGetter = path_identity
    else:
        recorded = plan.candidates[0].identity
        assert recorded is not None, "the plan recorded no directory identity"

        def path_getter(path: Path) -> FileIdentity | None:
            """Read a different inode for the same path.

            Returns
            -------
            FileIdentity | None
                The recorded device with an incremented inode.
            """
            del path
            return _shifted_identity(recorded)

    deleter = reclaim(plan, ReclaimCase(100.0, path_identity=path_getter))

    assert not deleter.deleted, "a replacement object was deleted"
    one_reason(plan.diagnostics, PROTECT_PATH_REPLACED)


def test_the_recorded_identity_must_match_the_live_directory(tmp_path: Path) -> None:
    """An unchanged directory passes the identity check and is deleted."""
    target, plan = _identity_plan(tmp_path)

    deleter = reclaim(plan, ReclaimCase(100.0, path_identity=path_identity))

    assert deleter.deleted == [target], "an unchanged candidate was not deleted"


@pytest.mark.parametrize("mode", [Mode.PRESSURE, Mode.CRITICAL])
def test_no_pressure_mode_bypasses_a_busy_lease(tmp_path: Path, mode: Mode) -> None:
    """Critical pressure never becomes permission to delete a leased tree."""
    plan = plan_for(tmp_path, last_activity=100.0, watermark=90)
    plan.diagnostics.selected_mode = mode
    plan.diagnostics.usage_after = 95.0

    deleter = reclaim(
        plan,
        ReclaimCase(100.0, lease_guard=RefusingLeases(LeaseStatus.BUSY)),
    )

    assert not deleter.deleted, f"{mode.value} mode deleted a leased tree"
    one_reason(plan.diagnostics, PROTECT_LEASE_HELD)


def test_a_dry_run_takes_no_lease_and_deletes_nothing(tmp_path: Path) -> None:
    """A preview records planned deletions without claiming the tree."""
    plan = plan_for(tmp_path, last_activity=100.0)
    guard = GrantedLeases()
    deleter = RecordingDeleter()

    reclaim(
        plan,
        ReclaimCase(100.0, lease_guard=guard, delete_directory=deleter, dry_run=True),
    )

    assert not deleter.deleted, "a dry run called the deleter"
    assert not guard.acquired, "a dry run took a lease"
    assert plan.diagnostics.deleted == 1, "the dry run did not record its plan"
