"""Compare short mixed histories to a latch over committed initial readings."""

import dataclasses
import tempfile
import typing as typ
from pathlib import Path

from conftest import InactiveBuilds, build_run, make_target, synthetic_identity
from hypothesis import example, given, settings
from hypothesis import strategies as st
from pressure_strategies import latched_mode, usage_readings
from test_artefact_preview import make_group
from test_group_pressure_faults import History, _output
from test_mixed_policy import DAY, NOW, stamp

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.pressure import Mode
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from test_mixed_policy import Readings

    from rust_cleanup import CleanupOutcome
    from rust_cleanup.diagnostics import FilesystemDiagnostics


@dataclasses.dataclass(frozen=True, slots=True)
class Input:
    """One independent stream and the phase of its terminal observation."""

    initial: float | None
    ending: str

    def readings(self, mode: Mode, *, preview: bool) -> Readings:
        """Hold exactly at the exit after the first mutation unless stopped.

        Returns
        -------
        tuple
            Only those measurements expected to be consumed.
        """
        if preview or self.initial is None:
            return (self.initial,)
        if mode is Mode.NORMAL:
            final = {"early": 75, "equal": 90, "late": 82}
            return self.initial, final.get(self.ending)
        limit = 75 if mode is Mode.PRESSURE else 90
        tail = {
            "early": (limit - 1,),
            "lost": (None,),
            "late": (limit, limit - 1),
            "lost-late": (limit, None),
            "equal": (limit, limit),
        }
        return (self.initial, *tail[self.ending])


@dataclasses.dataclass(slots=True)
class Volume:
    """Track only initial readings that reached a successful real save."""

    root: Path
    committed: list[float] = dataclasses.field(default_factory=list)

    @property
    def saved(self) -> Mode | None:
        """Look back independently over the complete accepted prefix."""
        return latched_mode(self.committed, DEFAULT_CONFIG) if self.committed else None

    def prepare(self, turn: int, entry: Input, *, preview: bool) -> Step:
        """Install a fresh pair with no whole/group overlap.

        Returns
        -------
        Step
            The expected mode and measurements for this turn.
        """
        scope = self.root / str(turn)
        whole = make_target(scope, "whole", NOW - DAY)
        retained = make_target(scope, "held", NOW - 10)
        make_group(retained, "a", NOW - 4 * DAY)
        mode = self.saved or Mode.NORMAL
        if entry.initial is not None:
            mode = latched_mode([*self.committed, entry.initial], DEFAULT_CONFIG)
        return Step(
            self, whole, retained, mode, entry, entry.readings(mode, preview=preview)
        )


@dataclasses.dataclass(frozen=True, slots=True)
class Step:
    """Compare one volume to its independent readings and physical effects."""

    volume: Volume
    whole: Path
    retained: Path
    expected: Mode
    entry: Input
    readings: Readings

    @property
    def scope(self) -> Path:
        """Select only this turn's trees."""
        return self.whole.parent.parent

    @property
    def unresolved(self) -> bool:
        """Distinguish an unobserved baseline from unresolved pressure."""
        return (
            self.expected is not Mode.NORMAL
            and self.entry.initial is not None
            and self.entry.ending in {"lost", "lost-late", "equal"}
        )

    def check(
        self, outcome: CleanupOutcome, history: History, *, preview: bool
    ) -> None:
        """Confirm effects, prior state and commitment independently per key."""
        mount = self.volume.root
        (diag,) = (d for d in outcome.filesystems if d.identity.mount_point == mount)
        assert diag.previous_mode == self.volume.saved, diag
        assert diag.selected_mode == self.expected, diag
        assert diag.exit_reached == (preview or not self.unresolved), diag
        initial = self.readings[0]
        assert diag.recovery_unavailable == (initial is None), diag
        mutated = not preview and initial is not None
        self._check_effects(outcome, diag, mutated=mutated)
        if mutated and self.entry.ending not in {"lost", "lost-late"}:
            assert initial is not None, self.readings
            self.volume.committed.append(initial)
        assert history.saved(mount) == self.volume.saved, history

    def _check_effects(
        self, outcome: CleanupOutcome, diag: FilesystemDiagnostics, *, mutated: bool
    ) -> None:
        """Compare whole and partial effects with the delivered records."""
        assert self.whole.exists() != mutated, diag
        group_attempted = mutated and (
            self.expected is Mode.NORMAL or self.entry.ending not in {"early", "lost"}
        )
        assert _output(self.retained, "a").exists() != group_attempted, diag
        records = [r for r in outcome.group_records if r.group.target == self.retained]
        assert len(records) == int(mutated), records
        if records:
            assert (records[0].state == "completed") == group_attempted, records


type Turn = tuple[bool, Input, Input]
_WORLD = st.builds(
    Input,
    st.one_of(usage_readings(DEFAULT_CONFIG), st.none()),
    st.sampled_from(["early", "lost", "late", "lost-late", "equal"]),
)


def _turn(turn: Turn, volumes: tuple[Volume, Volume], index: int) -> None:
    """Require exact read consumption even through failed or preview turns."""
    preview, a, b = turn
    root = volumes[0].root.parent
    steps = [
        v.prepare(index, e, preview=preview)
        for v, e in zip(volumes, (a, b), strict=True)
    ]
    history = History(root, {s.volume.root: s.readings for s in steps})
    path = root / "saved.json"
    before = stamp(path)
    run = build_run(
        dry_run=preview,
        prune_groups=not preview,
        now=NOW,
        monotonic=lambda: 0.0,
        state_store=StateStore(path),
        lease_guard=LeaseRegistry(root / "leases"),
        active_build_detector=InactiveBuilds(),
        usage_getter=history.usage,
        identity_getter=lambda p: synthetic_identity(
            next(m for m in history.streams if p.is_relative_to(m))
        ),
    )
    result = cleanup_scan_roots(tuple(s.scope for s in steps), run)
    _check_result(result, history, steps, preview=preview)
    if preview:
        assert stamp(path) == before, path
    for step in steps:
        step.check(result, history, preview=preview)


def _check_result(
    result: CleanupOutcome, history: History, steps: list[Step], *, preview: bool
) -> None:
    """Require a complete result and exact usage consumption across both volumes."""
    assert len(result.filesystems) == 2, result
    assert result.unresolved_pressure == (
        not preview and any(s.unresolved for s in steps)
    ), result
    assert not any(history.streams.values()), history


@settings(max_examples=12, deadline=None)
@given(st.lists(st.tuples(st.booleans(), _WORLD, _WORLD), max_size=4))
@example([
    (False, Input(50, "early"), Input(50, "equal")),
    (False, Input(50, "lost"), Input(50, "late")),
])
@example([
    (False, Input(97, "late"), Input(80, "equal")),
    (True, Input(74, "late"), Input(97, "early")),
    (False, Input(89, "lost-late"), Input(None, "early")),
    (False, Input(92, "early"), Input(76, "lost")),
])
def test_only_committed_initial_readings_drive_latches(turns: list[Turn]) -> None:
    """Keep volume histories independent across zero to four invocations."""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        volumes = Volume(root / "a"), Volume(root / "b")
        for index, turn in enumerate(turns):
            _turn(turn, volumes, index)
        if not turns:
            assert not (root / "saved.json").exists(), root
