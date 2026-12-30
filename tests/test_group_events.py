"""Verify the two aggregate operations over real planning and removal."""

import typing as typ
from pathlib import PurePosixPath
from unittest import mock

import pytest
from conftest import RecordingSink
from test_artefact_preview import _sweep, _target, make_group

from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.observability import EventEmitter
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from syrupy.assertion import SnapshotAssertion

    from rust_cleanup import CleanupOutcome

pytestmark = pytest.mark.usefixtures("isolate_xdg")

FULL_DISPATCH_STAGES = (
    ("artefact_inventory", "start"),
    ("artefact_inventory", "finish"),
    ("artefact_deletion", "start"),
    ("artefact_deletion", "finish"),
)


class BrokenFinish(RecordingSink):
    """Fail on delivery of the specified operation's finish."""

    def __init__(
        self, operation: str, failure: BaseException, *, failed_only: bool = False
    ) -> None:
        """Keep a sentinel failure for an identity check after unwinding."""
        super().__init__()
        self.operation = operation
        self.failure = failure
        self.failed_only = failed_only

    def emit(self, record: cabc.Mapping[str, object]) -> None:
        """Deliver the event before interrupting its caller."""
        super().emit(record)
        if self.failed_only and record.get("outcome") != "failed":
            return
        if (
            record.get("operation") == self.operation
            and record.get("lifecycle") == "finish"
        ):
            raise self.failure


def stages(sink: RecordingSink) -> list[dict[str, object]]:
    """Keep the new operations in emission order.

    Returns
    -------
    list[dict[str, object]]
        The inventory and deletion boundaries only.
    """
    return [
        r
        for r in sink.records
        if r["operation"] in {"artefact_inventory", "artefact_deletion"}
    ]


def _dispatch(
    tmp_path: Path, sink: RecordingSink, correlation: str
) -> tuple[CleanupOutcome, list[dict[str, object]]]:
    """Check the shared stage contract on a real normal sweep.

    Returns
    -------
    tuple
        Outcome and ordered events for fixture-specific checks.
    """
    outcome = _sweep(
        tmp_path,
        events=EventEmitter(sink=sink),
        dry_run=False,
        prune_groups=True,
        lease_guard=LeaseRegistry(tmp_path / "leases"),
        correlation=correlation,
        monotonic=lambda: 1.0,
    )
    events = stages(sink)
    assert (
        tuple((r["operation"], r["lifecycle"]) for r in events) == FULL_DISPATCH_STAGES
    ), events
    for event in events:
        assert event["correlation"] == correlation, event
        assert event["dry_run"] is False, event
    return outcome, events


def test_two_stages_with_disjoint_totals(
    tmp_path: Path, snapshot: SnapshotAssertion
) -> None:
    """One planning veto and one success do not alter whole-target counts."""
    refused = _target(tmp_path, "refused")
    make_group(refused)
    (refused / "debug/.cargo-lock").unlink()
    make_group(_target(tmp_path, "selected"))
    sink = RecordingSink()
    events = EventEmitter(sink=sink)
    _sweep(tmp_path, events=events)
    _sweep(tmp_path, events=events, dry_run=False)
    assert not stages(sink), sink.records
    outcome, records = _dispatch(tmp_path, sink, "aggregate")
    assert tuple(outcome) == (2, 0), outcome
    _, inventory, _, deletion = records
    assert records == snapshot, "bounded journal fields changed"
    assert inventory["groups_preserved"] == inventory["groups_planned"] == 1, inventory
    assert deletion["groups_preserved"] == deletion["groups_failed"] == 0, deletion
    assert deletion["groups_completed"] == deletion["affected_retained_targets"] == 1, (
        deletion
    )
    assert deletion["completed_member_paths"] == 4, deletion
    for record in records:
        assert str(tmp_path) not in str(record), record
    for end in inventory, deletion:
        assert end["duration_ms"] == 0, end
        assert end["outcome"] == "completed", end


def test_critical_mode_has_one_deletion_stage(tmp_path: Path) -> None:
    """A critical position appears in both inventory and deletion totals."""
    held = _target(tmp_path, "held")
    unit = make_group(held)
    sink = RecordingSink()
    _sweep(
        tmp_path,
        events=EventEmitter(sink=sink),
        dry_run=False,
        prune_groups=True,
        usage_getter=lambda _: 99.0,
        lease_guard=LeaseRegistry(tmp_path / "leases"),
    )
    start, end, deletion, result = stages(sink)
    assert start["operation"] == "artefact_inventory", start
    assert end["groups_outside_mode"] == 0, end
    assert not (held / f"debug/deps/libp-{unit}.rlib").exists(), held
    assert end["groups_planned"] == result["groups_completed"] == 1, end
    assert deletion["operation"] == "artefact_deletion", deletion


@pytest.mark.parametrize("positions", [1, 512])
def test_aggregate_outer_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, positions: int
) -> None:
    """Many profiles of one unit have one lease attempt and one event pair."""
    target = _target(tmp_path, "shared")
    for index in range(positions):
        make_group(target, profile=f"custom{index}")
    sink = RecordingSink()
    registry = LeaseRegistry(tmp_path / "leases")
    attempts: list[Path] = []

    def refuse(path: Path) -> tuple[LeaseStatus, None]:
        """Decline the exclusive lease after a successful planning probe.

        Returns
        -------
        tuple
            No lease or authority to mutate.
        """
        attempts.append(path)
        return LeaseStatus.BUSY, None

    monkeypatch.setattr(registry, "try_exclusive", refuse)
    outcome = _sweep(
        tmp_path,
        events=EventEmitter(sink=sink),
        dry_run=False,
        prune_groups=True,
        lease_guard=registry,
    )
    assert attempts == [target], attempts
    assert len(outcome.group_records) == positions, outcome
    identities = {
        (r.group.target, str(r.group.profile), r.group.layout.value, r.group.hash)
        for r in outcome.group_records
    }
    assert identities == {
        (target, f"custom{i}", "legacy", "a" * 16) for i in range(positions)
    }, identities
    _, inventory, _, deletion = stages(sink)
    assert inventory["groups_planned"] == positions, inventory
    assert deletion["groups_preserved"] == positions, deletion
    assert deletion["groups_failed"] == deletion["completed_member_paths"] == 0, (
        deletion
    )
    assert deletion["outcome"] == "completed", deletion
    assert len(list(target.glob("*/deps/*.rlib"))) == positions, target


def test_interruption_beats_a_broken_finish_sink(tmp_path: Path) -> None:
    """Retain the original error even when reporting the failed freeze fails."""
    retained = _target(tmp_path, "retained")
    make_group(retained)
    cancelled = KeyboardInterrupt()

    def stop(_path: Path) -> float:
        """Interrupt the first filesystem measurement."""
        raise cancelled

    sink = BrokenFinish("artefact_inventory", RuntimeError("broken sink"))
    with pytest.raises(KeyboardInterrupt) as raised:
        _sweep(
            tmp_path,
            events=EventEmitter(sink=sink),
            dry_run=False,
            prune_groups=True,
            usage_getter=stop,
        )
    assert raised.value is cancelled, "finish sink replaced the primary exception"
    start, finish = stages(sink)
    assert start["lifecycle"] == "start", start
    assert finish["outcome"] == "failed", finish
    assert "groups_planned" not in finish, finish


def test_missing_initial_usage_is_incomplete(tmp_path: Path) -> None:
    """An unmeasured target never becomes an empty but successful scan."""
    retained = _target(tmp_path, "unmeasured")
    unit = make_group(retained)

    unavailable = mock.Mock(side_effect=OSError("usage is unavailable"))

    sink = RecordingSink()
    _sweep(
        tmp_path,
        events=EventEmitter(sink=sink),
        dry_run=False,
        prune_groups=True,
        usage_getter=unavailable,
    )
    unavailable.assert_called_once()
    start, end = stages(sink)
    assert start["operation"] == "artefact_inventory", start
    assert end["outcome"] == "incomplete", end
    assert end["targets_unexamined"] == 1, end
    assert end["groups_planned"] == end["groups_preserved"] == 0, end
    assert (retained / f"debug/deps/libp-{unit}.rlib").exists(), retained


@pytest.mark.parametrize("positions", [1, 512])
def test_full_normal_dispatch(tmp_path: Path, positions: int) -> None:
    """A full batch of successful profiles still has just two stage pairs."""
    target = _target(tmp_path, "shared")
    profiles = [f"custom{index:03}" for index in range(positions)]
    for name in reversed(profiles):
        make_group(target, profile=name)
    outcome, events = _dispatch(tmp_path, RecordingSink(), "full")
    _, inventory, _, deletion = events
    assert inventory["outcome"] == deletion["outcome"] == "completed", events
    assert inventory["groups_planned"] == deletion["groups_completed"] == positions, (
        events
    )
    assert deletion["groups_preserved"] == deletion["groups_failed"] == 0, deletion
    assert deletion["completed_member_paths"] == positions * 4, deletion
    assert deletion["affected_retained_targets"] == 1, deletion
    assert len(outcome.group_records) == positions, "incomplete dispatch"
    unit = "a" * 16
    for name, record in zip(profiles, outcome.group_records, strict=True):
        assert (
            record.group.target,
            str(record.group.profile),
            record.group.layout.value,
            record.group.hash,
        ) == (
            target,
            name,
            "legacy",
            unit,
        ), record
        assert record.state.value == "completed", record
        fingerprint = PurePosixPath(name) / ".fingerprint" / f"p-{unit}"
        expected = (
            PurePosixPath(name) / "deps" / f"libp-{unit}.rlib",
            fingerprint / "lib-p",
            fingerprint / "lib-p.json",
            fingerprint,
        )
        assert record.completed_members == expected, record
        assert not (target / expected[0]).exists(), name
        assert not (target / fingerprint).exists(), name
        for lock in (".cargo-lock", ".cargo-build-lock"):
            assert (target / name / lock).is_file(), name
