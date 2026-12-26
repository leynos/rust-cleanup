"""State machine: sweeps stay safe and complete over a history of changes.

One sweep is covered by ``test_sweep_interruptions``. This machine covers what
depends on history: the saved mode, targets that a failure or a protection
left behind and a later sweep meets again, protections that are lifted, and a
dry run followed by a real sweep. Every sweep is held to both judges.

Rules change the world between sweeps; the clock only moves forwards. As in the
one-sweep property, the interleavings are modelled ones.

**The coverage floor.** The test fails if any class in ``FLOOR`` was never
reached across all its histories, counted from what each sweep recorded.

The test runs up to eight rounds of 50 histories of 20 steps, stopping at the
first that completes the floor. Measured over 200 separate rounds, with no
example database, the worst class was missed by 11 (5.5%). All eight rounds
missing one class then has a chance far below one in a million. A lower round
limit, example or step count, or a changed rule, needs that measurement again.
"""

import typing as typ

import history_facts as facts_of
import history_strategies as histories
import history_world as world
import pytest
from history_rules import FLOOR as SWEEP_FLOOR
from history_rules import classes, judge
from hypothesis import note, settings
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

    from rust_cleanup.config import CleanupConfig

_DRY_THEN_REAL = "a dry run followed by a real sweep"
_KEPT_CRITICAL = "a saved mode alone kept a sweep critical"
FLOOR = SWEEP_FLOOR | {_DRY_THEN_REAL, _KEPT_CRITICAL}
# Each round is an independent Hypothesis run; see the floor above.
_ROUNDS = 8
_PER_FILESYSTEM = 4
# A change to one target, or the lifting of everything unusual about it.
_CHANGE = st.one_of(histories.CHANGES, st.just("lift"))


class _Histories(RuleBasedStateMachine):
    """A world that changes between sweeps."""

    # Where the classes reached are collected; each test run sets its own.
    reached: typ.ClassVar[set[str]]

    def __init__(self) -> None:
        """Start before the world is set up."""
        super().__init__()
        self.made = 0
        self.after_dry_run = False
        self.model: world.World

    def _new_target(self, filesystem: int, facts: facts_of.Facts) -> None:
        """Add a target under a name no earlier one had."""
        self.model.targets[facts_of.target(filesystem, self.made)] = facts
        self.made += 1

    def _replenish(self) -> None:
        """Keep two unprotected old targets on each filesystem, while room lasts.

        Without this most sweeps of a long history have nothing left to remove.
        """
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
        """Describe an unremarkable target that every mode finds stale.

        Returns
        -------
        facts_of.Facts
            Activity older than the longest cutoff.
        """
        return facts_of.Facts(
            self.model.now - self.model.config.normal.stale_after - step
        )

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
        self.reached.update(classes(record))
        if record.diagnostics:
            if self.after_dry_run and not script.dry_run:
                self.reached.add(_DRY_THEN_REAL)
            self.after_dry_run = script.dry_run
        critical = self.model.config.critical.enter_percent
        if any(
            found.previous_mode is Mode.CRITICAL is found.selected_mode
            and not found.recovery_unavailable
            and found.usage_before < critical
            for found in record.diagnostics.values()
        ):
            self.reached.add(_KEPT_CRITICAL)


def reach(seen: set[str]) -> cabc.Callable[[], None]:
    """Make one round of histories that reports its classes into ``seen``.

    Returns
    -------
    collections.abc.Callable[[], None]
        The round.
    """

    class _Reporting(_Histories):
        """Histories that report into ``seen``."""

        reached = seen

    def run() -> None:
        """Run one round."""
        run_state_machine_as_test(
            _Reporting,
            settings=settings(
                max_examples=50,
                stateful_step_count=20,
                deadline=None,
                phases=histories.PHASES,
            ),
        )

    return run


# A failure must have time to shrink to a readable history.
@pytest.mark.timeout(300)
def test_histories_of_sweeps_stay_safe_and_complete() -> None:
    """Every sweep of every history satisfies both judges; every class occurs."""
    seen: set[str] = set()
    run = reach(seen)

    # A broken rule raises out of its round at once; only a missing class leads
    # to another.
    rounds = 0
    while rounds < _ROUNDS and not seen >= FLOOR:
        run()
        rounds += 1

    missing = sorted(FLOOR - seen)
    assert not missing, f"never reached after {rounds} rounds: {missing}"
