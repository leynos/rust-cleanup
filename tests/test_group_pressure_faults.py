"""Real guarded group effects under scripted recovery histories (4.1.1)."""

import dataclasses
import os
import typing as typ

import pytest
from conftest import synthetic_identity
from profile_guard_support import REQUIRED, states
from test_artefact_preview import OLD, _sweep, _target, make_group
from test_combined_contracts import CASES
from test_combined_reclamation import _intact

from rust_cleanup import group_removal
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.pressure import Mode
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup import CleanupOutcome
    from rust_cleanup.lease_handle import Lease

pytestmark = pytest.mark.usefixtures("isolate_xdg")
READINGS = {
    case["name"]: tuple(case["usage_readings"]) for case in CASES["pressure_cases"]
}
RECOVERED = "recovery-watermark"
UNAVAILABLE = "usage-unavailable"


@dataclasses.dataclass(slots=True)
class History:
    """Give every logical filesystem an independent, exhaustible sequence."""

    root: Path
    streams: dict[Path, tuple[float | None, ...]]
    leased: list[Path] = dataclasses.field(default_factory=list)
    reads: list[tuple[Path, float | None]] = dataclasses.field(default_factory=list)
    warnings: list[str] = dataclasses.field(default_factory=list)

    def usage(self, mount: Path) -> float:
        """Refuse a spare read or a reading borrowed from another mount.

        Returns
        -------
        float
            The next independent reading.

        Raises
        ------
        OSError
            For a deliberate loss of measurement.
        """
        assert self.streams[mount], self.reads
        reading, *tail = self.streams[mount]
        self.streams[mount] = tuple(tail)
        self.reads.append((mount, reading))
        if reading is None:
            msg = "scripted measurement failure"
            raise OSError(msg)
        return reading

    def trace_leases(self, monkeypatch: pytest.MonkeyPatch) -> LeaseRegistry:
        """Observe the lease requests of one private invocation.

        Returns
        -------
        LeaseRegistry
            The registry that still grants or refuses every request.
        """
        registry = LeaseRegistry(self.root / "leases")
        acquire = registry.try_exclusive

        def lease(path: Path) -> tuple[LeaseStatus, Lease | None]:
            """Trace all requests, including unwanted attempts after recovery.

            Returns
            -------
            tuple
                The private registry's actual answer.
            """
            self.leased.append(path)
            return acquire(path)

        monkeypatch.setattr(registry, "try_exclusive", lease)
        return registry

    def run(
        self, monkeypatch: pytest.MonkeyPatch, expected: str, **overrides: object
    ) -> CleanupOutcome:
        """Verify exact eligibility in preview before allowing any mutation.

        Returns
        -------
        CleanupOutcome
            The public sweep outcome, with the real private registry released.
        """
        registry = self.trace_leases(monkeypatch)
        options: dict[str, typ.Any] = {
            "lease_guard": registry,
            "monotonic": lambda: 0.0,
            "identity_getter": lambda p: synthetic_identity(
                next(path for path in self.streams if p.is_relative_to(path))
            ),
            "state_store": StateStore(self.root / "saved.json"),
        }
        options.update(overrides)
        preview = _sweep(
            self.root, usage_getter=lambda p: self.streams[p][0], **options
        )
        assert preview.artefacts is not None, preview
        planned = preview.artefacts.planned
        assert "".join(r.group.hash[0] for r in planned) == expected, preview
        assert not self.leased, self
        result = _sweep(
            self.root,
            dry_run=False,
            prune_groups=True,
            usage_getter=self.usage,
            warn=self.warnings.append,
            **options,
        )
        records = result.group_records
        assert "".join(r.group.hash[0] for r in records) == expected, result
        assert all(not pending for pending in self.streams.values()), self.reads
        for target in set(self.leased):
            status, held = registry.acquire_shared(target, wait=False)
            if held is not None:
                held.release()
            assert status is LeaseStatus.ACQUIRED, target
        return result

    def saved(self, mount: Path) -> Mode | None:
        """Read the final mode using a different store instance.

        Returns
        -------
        Mode | None
            The recorded selection for the exact logical filesystem.
        """
        store = StateStore(self.root / "saved.json")
        store.load(pytest.fail)
        return store.mode_for(synthetic_identity(mount))


def _output(target: Path, digit: str, profile: str = "debug") -> Path:
    """Locate a particular legacy output.

    Returns
    -------
    Path
        Its path whether present or removed.
    """
    return target / profile / "deps" / f"libp-{digit * 16}.rlib"


def _fail_unlink(
    monkeypatch: pytest.MonkeyPatch, target: Path, fault: str
) -> list[str]:
    """Fail the first output or first metadata unlink under a real guard.

    Returns
    -------
    list
        All output unlink attempts, including unsuccessful ones.
    """
    outputs = []
    unlink = os.unlink

    def fail(name: str, *, dir_fd: int | None = None) -> None:
        """Inject a failure for a single, identified group only.

        Raises
        ------
        PermissionError
            Once inside the intended attempt.
        """
        if dir_fd is not None and str(name).endswith(".rlib"):
            outputs.append(name)
        if dir_fd is not None and outputs == [_output(target, "a").name]:
            matches = (
                name in {"lib-p", "lib-p.json"}
                if fault == "partial"
                else name == outputs[0]
            )
            if matches:
                profile = target / "debug"
                assert states(profile) == dict.fromkeys(REQUIRED, "exclusive"), profile
                if fault == "changed":
                    replacement = target.parent / "replacement"
                    replacement.touch()
                    replacement.replace(profile / ".cargo-lock")
                raise PermissionError(name)
        unlink(name, dir_fd=dir_fd)

    monkeypatch.setattr(os, "unlink", fail)
    return outputs


@pytest.mark.parametrize(
    ("readings", "stop"),
    [
        (READINGS["partial-failure-reread"], RECOVERED),
        (READINGS["reread-fails"], UNAVAILABLE),
        ((82, 78, 74), None),
    ],
    ids=["recovered", "lost", "continued"],
)
def test_partial_failure_is_measured_before_an_independent_profile(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    readings: tuple[float | None, ...],
    stop: str | None,
) -> None:
    """A profile veto alone cannot keep either of the independent followers."""
    target = _target(tmp_path, "first")
    pending = _target(tmp_path, "later")
    unit = make_group(target)
    make_group(target, "b", OLD + 1, "release")
    make_group(pending, "c", OLD + 2)
    history = History(tmp_path, {tmp_path: readings})
    with monkeypatch.context() as fault:
        attempts = _fail_unlink(fault, target, "partial")
        outcome = history.run(fault, "abc")
    first, second, third = outcome.group_records
    assert first.state == "failed", first
    assert first.reason == "removal-failed", first
    assert [target / p for p in first.completed_members] == [_output(target, "a")], (
        first
    )
    assert not _output(target, "a").exists(), target
    for name in ("lib-p", "lib-p.json"):
        assert (target / f"debug/.fingerprint/p-{unit}" / name).is_file(), target
    later = _output(target, "b", "release")
    assert attempts == [_output(target, "a").name] + ([] if stop else [later.name]), (
        attempts
    )
    assert second.state == ("preserved" if stop else "completed"), second
    assert second.reason == stop, second
    assert later.exists() == bool(stop), "later.exists() == bool(stop)"
    assert third.reason == (stop or RECOVERED), third
    _intact(pending, "c")
    assert history.leased == [target], history
    assert outcome.unresolved_pressure == (stop == UNAVAILABLE), outcome
    assert history.saved(tmp_path) == (
        None if stop == UNAVAILABLE else Mode.PRESSURE
    ), history


@pytest.mark.parametrize("failure", ["unchanged", "changed"])
def test_first_unlink_failure_and_copied_refusal_have_different_costs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """A changed lock stops its profile without entering the remover again."""
    target = _target(tmp_path, "first")
    make_group(target)
    make_group(target, "b", OLD + 1)
    changed = failure == "changed"
    history = History(tmp_path, {tmp_path: (82, 78) if changed else (82, 78, 74)})
    with monkeypatch.context() as fault:
        attempts = _fail_unlink(fault, target, failure)
        outcome = history.run(fault, "ab")
    first, second = outcome.group_records
    assert first.state == "preserved", first
    assert first.reason == "removal-failed", first
    assert not first.completed_members, first
    _intact(target, "a")
    assert second.state == ("preserved" if changed else "completed"), second
    assert second.reason == (first.reason if changed else None), second
    assert len(attempts) == (1 if changed else 2), attempts
    assert outcome.unresolved_pressure is changed, outcome
    assert history.leased == [target], history


@pytest.mark.parametrize(
    ("readings", "stop"),
    [
        (READINGS["whole-deletion-recovers"], RECOVERED),
        (READINGS["reread-fails"], UNAVAILABLE),
        ((*READINGS["equality-does-not-recover"], 74), None),
    ],
    ids=["last-whole-recovers", "lost-after-last-whole", "equal-then-below"],
)
def test_last_whole_controls_the_first_group_lease(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    readings: tuple[float | None, ...],
    stop: str | None,
) -> None:
    """The last whole attempt may stop every group before another lease."""
    cold = _target(tmp_path, "whole", OLD)
    recent = _target(tmp_path, "kept")
    make_group(recent)
    history = History(tmp_path, {tmp_path: readings})
    outcome = history.run(monkeypatch, "a")
    assert tuple(outcome) == (2, 1), outcome
    assert not cold.exists(), cold
    assert history.leased == ([cold] if stop else [cold, recent]), history
    (record,) = outcome.group_records
    assert record.reason == stop, record
    assert record.state == ("preserved" if stop else "completed"), record
    assert _output(recent, "a").exists() == bool(stop), recent
    assert outcome.unresolved_pressure == (stop == UNAVAILABLE), outcome


@pytest.mark.parametrize(
    "readings",
    [
        READINGS["artefact-batch-recovers"],
        (97, 90, 89),
        (82, 75, 74),
    ],
)
def test_exit_requires_strictly_less_even_inside_a_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, readings: tuple[float, ...]
) -> None:
    """Stop the same batch and skip the next lease after the second group."""
    first = _target(tmp_path, "first")
    last = _target(tmp_path, "later")
    for offset, digit in enumerate("abc"):
        make_group(first, digit, OLD + offset)
    make_group(last, "d", OLD + 3)
    history = History(tmp_path, {tmp_path: readings})
    outcome = history.run(monkeypatch, "abcd")
    assert history.leased == [first], history
    states_seen = [r.state for r in outcome.group_records]
    assert states_seen == ["completed"] * 2 + ["preserved"] * 2, outcome
    reasons = [r.reason for r in outcome.group_records]
    assert reasons == [None, None, RECOVERED, RECOVERED], outcome
    assert not outcome.unresolved_pressure, outcome
    for digit in "ab":
        assert not _output(first, digit).exists(), first
    _intact(first, "c")
    _intact(last, "d")


@pytest.mark.parametrize("reading", [74, None], ids=["recovered", "unavailable"])
def test_a_stop_is_local_and_only_measured_plans_persist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reading: int | None
) -> None:
    """The two logical mounts share a real device and have different histories."""
    a = _target(tmp_path, "first")
    b = _target(tmp_path, "second")
    make_group(a)
    make_group(a, "b", OLD + 1)
    make_group(b, "c")
    initial = StateStore(tmp_path / "saved.json")
    initial.set_mode(synthetic_identity(a.parent), Mode.NORMAL)
    initial.save()
    history = History(tmp_path, {a.parent: (82, reading), b.parent: (97, 89)})
    outcome = history.run(monkeypatch, "abc")
    mounts = [a.parent, b.parent]
    assert [path for path, _ in history.reads] == mounts * 2, history
    readings = [value for _, value in history.reads]
    assert readings == [82, 97, reading, 89], history
    assert history.leased == [a, b], history
    results = [r.state for r in outcome.group_records]
    assert results == ["completed", "preserved", "completed"], outcome
    reason = UNAVAILABLE if reading is None else RECOVERED
    assert outcome.group_records[1].reason == reason, outcome
    assert not _output(a, "a").exists(), "not _output(a, 'a').exists()"
    _intact(a, "b")
    assert not _output(b, "c").exists(), "not _output(b, 'c').exists()"
    assert outcome.unresolved_pressure == (reading is None), outcome
    expected = Mode.NORMAL if reading is None else Mode.PRESSURE
    assert history.saved(a.parent) == expected, history
    assert history.saved(b.parent) is Mode.CRITICAL, history


def test_entering_removal_requires_a_read_even_before_the_first_unlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed opening inside the remover can precede every unlink."""
    target = _target(tmp_path, "kept")
    make_group(target)
    make_group(target, "b", OLD + 1, "release")
    history = History(tmp_path, {tmp_path: (82, 74)})

    def fail(*_args: object) -> typ.Never:
        """Simulate an inaccessible member parent under the acquired guard.

        Raises
        ------
        PermissionError
            When the remover opens parents.
        """
        assert states(target / "debug") == dict.fromkeys(REQUIRED, "exclusive"), target
        raise PermissionError

    monkeypatch.setattr(group_removal, "_places", fail)
    first, second = history.run(monkeypatch, "ab").group_records
    assert first.reason == "inventory-unavailable", first
    assert second.reason == RECOVERED, second
    assert not first.completed_members, first
    _intact(target, "a")
    assert _output(target, "b", "release").exists(), target
