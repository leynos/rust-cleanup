"""State machine: sweeps stay safe and complete over a history of changes.

``test_sweep_interruptions`` covers one sweep. This covers what depends on
history: the saved mode, targets that a failure or protection left for a later
sweep, lifted protections, and a dry run before a real sweep. Both judges hold
every sweep; time only moves on, and the interleavings are modelled ones.

**The coverage floor.** The test fails if any class in ``FLOOR`` was never
reached across all its histories, counted from what each sweep recorded.

The test runs up to eighteen rounds of 50 histories of 20 steps, stopping at
the first that completes the floor. Over 216 rounds, with a joint 95% upper
limit on each class's miss rate and rounds taken as independent, the chance
that a whole run misses any class is under 2e-7. A lower round limit, example
or step count, or a changed rule, strategy or floor, needs that measurement
again.
"""

import typing as typ

import history_facts as facts_of
import history_strategies as histories
import history_world as world
import pressure_strategies as drawn
import pytest
from history_rules import FLOOR as SWEEP_FLOOR
from history_rules import classes, judge
from hypothesis import event, note
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    initialize,
    rule,
    run_state_machine_as_test,
)

from rust_cleanup.pressure import Mode

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.config import CleanupConfig

_DRY_THEN_REAL = "a dry run followed by a real sweep"
_KEPT_CRITICAL = "a saved mode alone kept a sweep critical"
_LATCH_REMOVED = "an earlier reading removed a target this one would keep"
_AFTER_FAILURE = "a failed reading, then a sweep that used the mode saved before it"
_KEPT_THEN_REMOVED = "a target kept by one sweep was removed by a later one"
_REPLACED_REMOVED = "a replaced path was removed as the new target"
FLOOR = SWEEP_FLOOR | {
    _DRY_THEN_REAL,
    _KEPT_CRITICAL,
    _LATCH_REMOVED,
    _AFTER_FAILURE,
    _KEPT_THEN_REMOVED,
    _REPLACED_REMOVED,
}
_ROUNDS = 18
_PER_FILESYSTEM = 4
_CHANGE = st.one_of(
    histories.CHANGES, st.just("lift"), st.just("replaced"), st.just("unreadable")
)


class _Histories(RuleBasedStateMachine):
    """A world that changes between sweeps."""

    # Where the classes reached are collected; each test run sets its own.
    reached: typ.ClassVar[set[str]]

    def __init__(self) -> None:
        """Start before the world is set up."""
        super().__init__()
        self.made = 0
        self.after_dry_run = False
        # Each incarnation, a path and its inode, that a real sweep left.
        self.kept: set[tuple[Path, int]] = set()
        self.first_seen: dict[Path, int] = {}
        self.unread: dict[int, Mode] = {}
        self.model: world.World

    def _new_target(self, filesystem: int, facts: facts_of.Facts) -> None:
        """Add a target under a name no earlier one had."""
        self.model.targets[facts_of.target(filesystem, self.made)] = facts
        self.made += 1

    def _replenish(self) -> None:
        """Keep two old, unprotected targets a filesystem, so sweeps have work."""
        for filesystem in (0, 1):
            mine = [
                facts
                for path, facts in self.model.targets.items()
                if facts_of.owner(path) == filesystem
            ]
            plain = sum(
                facts == facts_of.Facts(facts.mtime, inode=facts.inode)
                for facts in mine
            )
            for step in range(1, min(2 - plain, _PER_FILESYSTEM - len(mine)) + 1):
                self._new_target(filesystem, self._old(step))

    def _old(self, step: int) -> facts_of.Facts:
        """Describe an unremarkable target, stale in at least one mode.

        Returns
        -------
        facts_of.Facts
            Activity just past a cutoff, so that a sweep's mode decides.
        """
        config = self.model.config
        both = (config.pressure.stale_after, config.critical.stale_after)
        age = (config.normal.stale_after, max(both), min(both))[step % 3]
        return facts_of.Facts(self.model.now - age - step)

    @initialize(
        config=histories.configs(),
        counts=st.tuples(st.integers(2, 3), st.integers(2, 3)),
    )
    def set_up(self, config: CleanupConfig, counts: tuple[int, int]) -> None:
        """Start with old targets on both filesystems."""
        note(histories.described(config))
        self.model = world.World(config, {})
        for filesystem, count in enumerate(counts):
            for step in range(1, count + 1):
                self._new_target(filesystem, self._old(step))

    @rule(filesystem=st.integers(0, 1), data=st.data())
    def add_target(self, filesystem: int, data: st.DataObject) -> None:
        """Discover one more target, up to four on a filesystem."""
        present = [p for p in self.model.targets if facts_of.owner(p) == filesystem]
        if len(present) < _PER_FILESYSTEM:
            facts = data.draw(histories.target_facts(self.model.config))
            self._new_target(filesystem, facts)

    @rule(place=st.integers(0, 2 * _PER_FILESYSTEM - 1), change=_CHANGE)
    def change_fact(self, place: int, change: str) -> None:
        """Change one fact of a target, or lift all that protect it."""
        if not self.model.targets:
            return
        path = list(self.model.targets)[place % len(self.model.targets)]
        facts = self.model.targets[path]
        self.model.targets[path] = (
            facts_of.Facts(facts.mtime or self.model.now, inode=facts.inode)
            if change == "lift"
            else facts_of.changed(facts, change, self.model.now)
        )
        note(f"{path} is now {self.model.targets[path]}")

    @rule(mode=st.sampled_from(Mode), step=st.sampled_from((-1, 1)))
    def pass_time(self, mode: Mode, step: int) -> None:
        """Advance the clock to one second either side of a cutoff."""
        policy = {
            Mode.NORMAL: self.model.config.normal,
            Mode.PRESSURE: self.model.config.pressure,
            Mode.CRITICAL: self.model.config.critical,
        }[mode]
        self.model.now += policy.stale_after + step

    @rule(data=st.data())
    def sweep(self, data: st.DataObject) -> None:
        """Run one sweep, dry or real, and hold it to both judges."""
        self._replenish()
        script = data.draw(
            histories.scripts(
                self.model.config,
                dry_run=st.sampled_from((False, False, False, True)),
            )
        )
        record = self.model.sweep(script)
        differences = record.violations + judge(self.model.config, record)
        assert not differences, "\n".join(differences)
        found = classes(record) | self._history_classes(record)
        if record.diagnostics:
            if self.after_dry_run and not script.dry_run:
                found.add(_DRY_THEN_REAL)
            self.after_dry_run = script.dry_run
        self.reached.update(found)
        for label in sorted(found):
            event(label)

    def _history_classes(self, record: facts_of.Record) -> set[str]:
        """Name what this sweep owes to earlier ones.

        Returns
        -------
        set[str]
            Labels drawn from ``FLOOR``.
        """
        removed = {path for path, done in record.calls if done}
        gone = {(path, record.before[path].inode) for path in removed}
        # A dry run observes a target as well as a real sweep does.
        replaced = any(self.first_seen.get(path, inode) < inode for path, inode in gone)
        happened = [
            (_KEPT_THEN_REMOVED, not self.kept.isdisjoint(gone)),
            (_REPLACED_REMOVED, replaced),
        ]
        for path, facts in record.before.items():
            self.first_seen.setdefault(path, facts.inode)
        for number, found in record.diagnostics.items():
            if not record.script.dry_run:
                left = [item.path for item in found.protected_details]
                self.kept.update(
                    (path, record.before[path].inode)
                    for path in (*left, *record.offered)
                )
            happened += self._latch_classes(record, number, removed)
        return {label for label, true in happened if true}

    def _latch_classes(
        self, record: facts_of.Record, number: int, removed: set[Path]
    ) -> list[tuple[str, bool]]:
        """Name what a mode held from earlier readings changed on a filesystem.

        It changed something only if the sweep selected a target that its own
        first reading would not have selected.

        Returns
        -------
        list[tuple[str, bool]]
            Each label with whether this sweep shows it.
        """
        config = self.model.config
        found, served = record.diagnostics[number], record.served[number]
        history = record.histories[number]
        saved = self.unread.pop(number, Mode.NORMAL)
        if None in served:
            self.unread[number] = drawn.latched_mode(history, config)
        if served[0] is None:
            return []
        mode = drawn.latched_mode([*history, served[0]], config)
        alone = drawn.latched_mode([served[0]], config)
        young = drawn.stale_after(alone, config)
        widened = {
            p
            for p in (*record.offered, *found.planned_deletions)
            if facts_of.owner(p) == number
            and record.now - (record.before[p].mtime or 0) <= young
        }
        after = found.previous_mode is saved is not Mode.NORMAL
        return [
            (_KEPT_CRITICAL, mode is Mode.CRITICAL and bool(widened)),
            (_AFTER_FAILURE, after and bool(widened)),
            (_LATCH_REMOVED, not widened.isdisjoint(removed)),
        ]


def reach(seen: set[str], run_seed: str | None) -> cabc.Callable[[int], None]:
    """Make rounds of histories that report their classes into ``seen``.

    Returns
    -------
    collections.abc.Callable[[int], None]
        Runs the round of the given number.
    """

    class _Reporting(_Histories):
        """Histories that report into ``seen``."""

        reached = seen

    def run(number: int) -> None:
        """Run one round."""
        run_state_machine_as_test(
            histories.round_seeded(_Reporting, run_seed, number),
            settings=histories.round_settings(examples=50, steps=20),
        )

    return run


def test_a_run_seed_reaches_each_round_of_a_state_machine() -> None:
    """A Hypothesis upgrade that ignores a seed on the class would show here."""
    draws: list[int] = []

    class _Recording(RuleBasedStateMachine):
        """Keep what its one rule draws."""

        @rule(value=st.integers())
        def keep(self, value: int) -> None:
            """Keep one draw."""
            draws.append(value)

    rounds = []
    for number in (0, 1, 0):
        draws.clear()
        run_state_machine_as_test(
            histories.round_seeded(_Recording, "7", number),
            settings=histories.round_settings(examples=5, steps=5),
        )
        rounds.append(list(draws))
    assert rounds[0] != rounds[1], "both rounds drew the same histories"
    assert rounds[0] == rounds[2], "the seed did not reproduce the round"


@pytest.mark.timeout(300)
def test_histories_of_sweeps_stay_safe_and_complete(
    pytestconfig: pytest.Config,
) -> None:
    """Every sweep of every history satisfies both judges; every class occurs."""
    seen: set[str] = set()
    run = reach(seen, pytestconfig.getoption("--hypothesis-seed"))

    # A broken rule raises out of its round at once; only a missing class leads
    # to another.
    rounds = 0
    while rounds < _ROUNDS and not seen >= FLOOR:
        run(rounds)
        rounds += 1

    missing = sorted(FLOOR - seen)
    assert not missing, f"never reached after {rounds} rounds: {missing}"
