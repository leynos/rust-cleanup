"""Exercise a measured stop using the prefix of independent removal entries."""

import dataclasses
import os
import tempfile
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from conftest import RecordingSink, synthetic_identity
from hypothesis import example, given, settings
from hypothesis import strategies as st
from profile_guard_support import REQUIRED, states
from test_artefact_preview import OLD, _target, make_group
from test_group_pressure_faults import RECOVERED, UNAVAILABLE, History, _output

from rust_cleanup.errors import CleanupError
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.observability import EventEmitter
from rust_cleanup.pressure import Mode
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.removal import delete_directory
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from rust_cleanup import CleanupOutcome
    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.lease_handle import Lease


type Step = tuple[str, float | None]
_RESULTS = {
    "complete": ("completed", None, 4),
    "partial": ("failed", "removal-failed", 1),
    "zero": ("preserved", "removal-failed", 0),
    "refused": ("preserved", "guard-lock-missing", 0),
    RECOVERED: ("preserved", RECOVERED, 0),
    UNAVAILABLE: ("preserved", UNAVAILABLE, 0),
}


@dataclasses.dataclass(frozen=True, slots=True)
class Script:
    """Pair each intended effect with the reading it would expose."""

    initial: int
    whole: Step | None
    groups: tuple[Step, ...]

    @property
    def entries(self) -> list[tuple[int, float | None]]:
        """Compute the inclusive prefix among removal entries alone."""
        threshold = 90 if self.initial == 97 else 75
        steps = (self.whole, *self.groups)
        offered = [(i, s[1]) for i, s in enumerate(steps) if s and s[0] != "refused"]
        stops = [
            i
            for i, (_, value) in enumerate(offered)
            if value is None or value < threshold
        ]
        return offered[: stops[0] + 1] if stops else offered

    @property
    def stop(self) -> str | None:
        """Identify the suffix by the final delivered measurement."""
        value = self.entries[-1][1] if self.entries else self.initial
        if value is None:
            return UNAVAILABLE
        return RECOVERED if value < (90 if self.initial == 97 else 75) else None


@st.composite
def histories(draw: st.DrawFn) -> Script:
    """Generate strict boundaries, rising pressure, missed reads and refusals.

    Returns
    -------
    Script
        Up to eight fixed operations with at most one whole target first.
    """
    initial = draw(st.sampled_from((82, 97)))
    limit = 90 if initial == 97 else 75
    step = st.tuples(
        st.sampled_from(("complete", "partial", "zero", "refused")),
        st.sampled_from((limit, limit - 1, limit + 1, 99, None)),
    )
    whole = draw(st.one_of(st.none(), step))
    groups = draw(st.lists(step, max_size=8 - int(whole is not None)))
    return Script(initial, whole, tuple(groups))


@dataclasses.dataclass(frozen=True, slots=True)
class Group:
    """One independent profile and its identified member paths."""

    target: Path
    digit: str
    fault: str

    @property
    def profile(self) -> Path:
        """Locate the custom Cargo profile."""
        return self.target / f"bench{self.digit}"

    @property
    def output(self) -> Path:
        """Name the first removal entry."""
        return _output(self.target, self.digit, self.profile.name)

    def should_fail(self, name: str) -> bool:
        """Recognize only the intended held unlink.

        Returns
        -------
        bool
            Whether this operation should raise a scripted error.
        """
        if self.fault == "zero":
            return name == self.output.name
        return self.fault == "partial" and name in {"lib-p", "lib-p.json"}

    def check(self, record: GroupDisposition, expected: str) -> None:
        """Verify all four paths and the release of every remaining lock."""
        assert record.group.target == self.target, record
        assert record.group.hash == self.digit * 16, record
        assert (record.state, record.reason, len(record.completed_members)) == _RESULTS[
            expected
        ], record
        assert self.output.exists() == (expected not in {"complete", "partial"}), self
        directory = self.profile / ".fingerprint" / f"p-{self.digit * 16}"
        for path in (directory, directory / "lib-p", directory / "lib-p.json"):
            assert path.exists() == (expected != "complete"), expected
        assert states(self.profile) == dict.fromkeys(
            (name for name in REQUIRED if (self.profile / name).exists()), "free"
        ), self


def _arrange(root: Path, script: Script, size: int) -> list[Group]:
    """Keep an observed recent target even for an empty pressure plan.

    Returns
    -------
    list
        Groups in increasing last-use order over two consecutive units.
    """
    first = _target(root, "first")
    split = (len(script.groups) + 1) // 2
    second = _target(root, "later") if len(script.groups) > split else first
    groups = []
    for i, (fault, _) in enumerate(script.groups):
        group = Group(first if i < split else second, f"{i:x}", fault)
        make_group(group.target, group.digit, OLD + i, group.profile.name)
        group.output.write_bytes(b"x" * size)
        os.utime(group.output, (OLD + i, OLD + i))
        groups.append(group)
    return groups


@dataclasses.dataclass(slots=True)
class Trial:
    """Observe calls at the whole deleter and held output boundaries."""

    script: Script
    cold: Path | None
    groups: list[Group]
    calls: list[int] = dataclasses.field(default_factory=list)

    def delete(self, target: Path) -> bool:
        """Raise before or after a real confirmed whole member removal.

        Returns
        -------
        bool
            The ordinary whole-target result on success.

        Raises
        ------
        CleanupError
            For an injected failure.
        """
        assert target == self.cold, target
        assert self.script.whole is not None, self
        self.calls.append(0)
        fault = self.script.whole[0]
        if fault == "complete":
            return delete_directory(target)
        if fault == "partial":
            (target / "build.o").unlink()
        raise CleanupError(fault)

    def observe(self, history: History, patch: pytest.MonkeyPatch) -> None:
        """Require the initial read and one read after every entry."""
        usage = history.usage

        def measured(_history: History, mount: Path) -> float:
            """Detect delayed, prepaid or repeated measurements.

            Returns
            -------
            float
                The next script reading.
            """
            assert len(self.calls) == len(history.reads), self
            return usage(mount)

        patch.setattr(History, "usage", measured)

    def disturb(self, patch: pytest.MonkeyPatch) -> None:
        """Refuse a whole lease or remove a required lock after planning."""
        acquire = LeaseRegistry.try_exclusive
        refusal = self.script.whole and self.script.whole[0] == "refused"

        def lease(
            registry: LeaseRegistry, path: Path
        ) -> tuple[LeaseStatus, Lease | None]:
            """Expose the difference between refusing and entering removal.

            Returns
            -------
            tuple
                The true grant, except for a scripted whole veto.
            """
            if path == self.cold and refusal:
                return LeaseStatus.BUSY, None
            for group in self.groups:
                if path == group.target and group.fault == "refused":
                    (group.profile / ".cargo-lock").unlink()
            return acquire(registry, path)

        patch.setattr(LeaseRegistry, "try_exclusive", lease)

    def inject_unlinks(self, patch: pytest.MonkeyPatch) -> None:
        """Install held-path faults without replacing the real remover."""
        unlink = os.unlink
        names = {group.output.name: i for i, group in enumerate(self.groups, 1)}

        def remove(name: str, *, dir_fd: int | None = None) -> None:
            """Record an output before either it or its metadata fails.

            Raises
            ------
            PermissionError
                For a scripted first or second unlink failure.
            """
            if dir_fd is not None and name in names:
                self.calls.append(names[name])
            last = self.calls[-1] if self.calls else 0
            if dir_fd is not None and last:
                group = self.groups[last - 1]
                if group.should_fail(name):
                    assert states(group.profile) == dict.fromkeys(
                        REQUIRED, "exclusive"
                    ), group
                    raise PermissionError(name)
            unlink(name, dir_fd=dir_fd)

        patch.setattr(os, "unlink", remove)

    def check_effects(self, history: History, outcome: CleanupOutcome) -> None:
        """Compare the measured prefix with actual leases and remaining files."""
        script, cold, groups = self.script, self.cold, self.groups
        end = self.calls[-1] if script.stop else len(groups)
        leases = list(dict.fromkeys(g.target for g in groups[:end]))
        if cold is not None:
            assert script.whole is not None, script
            leases.insert(0, cold)
            fault = script.whole[0]
            assert cold.exists() == (fault != "complete"), cold
            assert (cold / "build.o").exists() == (fault in {"zero", "refused"}), cold
            assert outcome.deleted == int(fault == "complete"), outcome
            assert outcome.filesystems[0].failed == int(fault in {"zero", "partial"}), (
                outcome
            )
        assert history.leased == leases, history
        for i, (group, record) in enumerate(
            zip(groups, outcome.group_records, strict=True), 1
        ):
            group.check(record, script.stop if script.stop and i > end else group.fault)


def _exercise(script: Script, size: int) -> list[int]:
    """Compare actual calls, reads, effects and leases with the measured prefix.

    Returns
    -------
    list
        The exact removal-entry indices.
    """
    with (
        tempfile.TemporaryDirectory() as directory,
        pytest.MonkeyPatch.context() as patch,
    ):
        root = Path(directory)
        cold = _target(root, "cold", OLD) if script.whole else None
        groups = _arrange(root, script, size)
        trial = Trial(script, cold, groups)
        trial.disturb(patch)
        trial.inject_unlinks(patch)
        readings = (script.initial, *(v for _, v in script.entries))
        history = History(root, {root: readings})
        trial.observe(history, patch)
        outcome = history.run(
            patch, "".join(g.digit for g in groups), delete_directory=trial.delete
        )
        assert trial.calls == [i for i, _ in script.entries], trial
        assert outcome.unresolved_pressure == (script.stop != RECOVERED), outcome
        assert [v for _, v in history.reads] == list(readings), history
        trial.check_effects(history, outcome)
        return trial.calls


@settings(max_examples=24, deadline=None)
@given(histories())
@example(Script(82, None, ()))
@example(Script(82, ("partial", None), (("complete", 74),)))
@example(Script(82, ("partial", 74), (("complete", 78),)))
@example(Script(82, ("refused", None), (("zero", 75), ("complete", 74))))
@example(
    Script(
        97,
        ("complete", 90),
        (("refused", None), ("partial", 99), ("complete", 89), ("complete", 89)),
    )
)
@example(Script(97, ("zero", 99), (("complete", 89), ("partial", 99))))
def test_sizes_cannot_change_the_measured_prefix(script: Script) -> None:
    """Relabel output sizes across independent trees with identical readings."""
    assert _exercise(script, 9) == _exercise(script, 8192), script


def test_partial_failure_then_equality_still_reaches_another_unit() -> None:
    """Rising usage allows the next profile and equality permits the next lease."""
    script = Script(
        82,
        None,
        (("partial", 84), ("complete", 75), ("complete", 74), ("complete", 70)),
    )
    assert _exercise(script, 9) == [1, 2, 3], script


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize("fails", [False, True])
def test_state_replacement_after_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, fails: bool
) -> None:
    """A failed commit cannot undo measured recovery or advance the latch."""
    path = tmp_path / "saved.json"
    store = StateStore(path)
    store.set_mode(synthetic_identity(tmp_path), Mode.NORMAL)
    store.save()
    first = _target(tmp_path, "first")
    later = _target(tmp_path, "later")
    make_group(first)
    make_group(later, "b", OLD + 1)
    history = History(tmp_path, {tmp_path: (82, 74)})
    sink = RecordingSink()
    if fails:
        _fail_state_commit(history, monkeypatch, sink)
    else:
        history.run(monkeypatch, "ab", events=EventEmitter(sink=sink))
    assert not list(tmp_path.glob(".saved.json.*")), path
    assert history.saved(tmp_path) == (Mode.NORMAL if fails else Mode.PRESSURE), history
    assert history.reads == [(tmp_path, 82), (tmp_path, 74)], history
    assert [event["outcome"] for event in sink.for_operation("recovery_watermark")] == [
        "skipped",
        "reached",
    ], history
    assert not history.warnings, history.warnings
    assert history.leased == [first], history
    assert not _output(first, "a").exists(), first
    assert _output(later, "b").exists(), later
    stage = sink.for_operation("artefact_deletion")[-1]
    assert stage["outcome"] == "completed", stage
    assert (stage["groups_completed"], stage["groups_preserved"]) == (1, 1), stage
    save = sink.for_operation("state_save")[-1]
    assert save["outcome"] == ("failed" if fails else "saved"), save
    status, held = LeaseRegistry(tmp_path / "leases").acquire_shared(first, wait=False)
    if held is not None:
        held.release()
    assert status is LeaseStatus.ACQUIRED, first


def _fail_state_commit(
    history: History, monkeypatch: pytest.MonkeyPatch, sink: RecordingSink
) -> None:
    """Fail only the final replacement and check the exact prior bytes."""
    path = history.root / "saved.json"
    original = path.read_bytes()
    fault = OSError("private replacement failure")
    with (
        mock.patch.object(Path, "replace", autospec=True, side_effect=fault) as replace,
        pytest.raises(OSError, match="private replacement") as raised,
    ):
        history.run(monkeypatch, "ab", events=EventEmitter(sink=sink))
    assert raised.value is fault, raised
    replace.assert_called_once_with(mock.ANY, path)
    assert path.read_bytes() == original, path
    assert str(fault) not in sink.serialized(), sink
