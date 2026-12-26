"""The world a generated history runs against, and the ports that read it.

Each sweep runs the production planner and reclaimer over ports that answer
from the world's facts, so a change to a fact is what the sweep sees next. An
interruption names a position in a filesystem's plan and is applied just before
the reclaimer takes that candidate's lease, which is after planning and after
the deletion attempt before it.

The deletion port is the first judge: it looks only at the world at the instant
it is called. Activity is compared with the world's facts as the sweep started,
never with a value the planner or reclaimer hands back, and production is never
given those facts. What the judge finds wrong goes on the record.

Nothing here touches the filesystem, starts a process or reads a clock.
"""

import collections
import contextlib
import typing as typ

import history_facts as model
import planner_doubles as memory
import pressure_strategies as drawn

from rust_cleanup import CleanupError
from rust_cleanup.filesystem import ResolvedTarget
from rust_cleanup.plans import filesystem_sort_key
from rust_cleanup.pressure import Mode
from rust_cleanup.reclaim import BuildStatus, FileIdentity, LeaseStatus, ScopeStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.config import CleanupConfig


class _Lease:
    """A held lease that notes its release."""

    def __init__(self, held: set[Path], path: Path) -> None:
        """Hold ``path`` until released."""
        self.held = held
        self.path = path
        held.add(path)

    def release(self) -> None:
        """Give the lease back."""
        self.held.remove(self.path)


class World:
    """Two filesystems of targets, their saved modes and the clock.

    ``histories`` lists, for each filesystem, the first reading of every sweep
    that was allowed to save its mode. The saved mode follows from that list.
    """

    def __init__(
        self,
        config: CleanupConfig,
        targets: dict[Path, model.Facts],
        histories: tuple[list[float], ...] = ([], []),
    ) -> None:
        """Seed the state store with the modes the histories stand for."""
        self.config = config
        self.targets = dict(targets)
        self.histories = tuple(list(history) for history in histories)
        self.now = model.NOW
        self.store = memory.memory_store()
        for filesystem, history in zip(model.FILESYSTEMS, self.histories, strict=True):
            if history:
                self.store.set_mode(filesystem, drawn.latched_mode(history, config))

    def sweep(self, script: model.Script) -> model.Record:
        """Run one sweep in the orchestrator's order and record it.

        Returns
        -------
        Record
            What the ports saw, and each filesystem's diagnostics.
        """
        ports = _Ports(self, script)
        record = ports.record
        sweep = memory.MemorySweep(
            self.config,
            self.store,
            ports.usage,
            memory.Host(
                detector=ports,
                lock_probe=ports,
                leases=ports,
                activity_getter=lambda path: self.targets[path].mtime,
                path_identity=lambda path: FileIdentity(1, self.targets[path].inode),
                evidence=lambda path: self.targets[path].evidence,
                scope_resolver=lambda path, roots: (
                    self.targets[path].scope if roots else ScopeStatus.OUTSIDE_ROOTS
                ),
                mount_check=lambda path: self.targets[path].mount,
                roots=tuple(item.mount_point for item in model.FILESYSTEMS),
                dry_run=script.dry_run,
                now=self.now,
            ),
        )
        planner = sweep.planner()
        snapshot = planner.snapshot([
            ResolvedTarget(
                path, model.FILESYSTEMS[model.owner(path)], FileIdentity(1, facts.inode)
            )
            for path, facts in record.before.items()
        ])
        reclaimer = sweep.reclaimer((), ports.delete)
        for filesystem in sorted(snapshot.grouped, key=filesystem_sort_key):
            plan = planner.plan(filesystem, list(snapshot.grouped[filesystem]))
            reclaimer.reclaim(plan)
            reclaimer.record_outcome(plan)
            reclaimer.persist_mode(plan)
            number = model.FILESYSTEMS.index(filesystem)
            record.diagnostics[number] = plan.diagnostics
            record.saved[number] = self.store.mode_for(filesystem)
        record.violations.extend(f"lease not released: {p}" for p in record.held)
        for number in record.diagnostics:
            served = record.served[number]
            if not script.dry_run and None not in served:
                self.histories[number].append(typ.cast("float", served[0]))
        return record


class _Ports:
    """Every port of one sweep, answering from the world."""

    def __init__(self, world: World, script: model.Script) -> None:
        """Start a record holding the facts as the sweep begins."""
        self.world = world
        self.script = script
        self.record = model.Record(
            script,
            dict(world.targets),
            world.now,
            tuple(list(history) for history in world.histories),
        )
        self.attempts: collections.Counter[int] = collections.Counter()

    def usage(self, mount_point: Path) -> float:
        """Serve the next scripted reading, repeating the last.

        Returns
        -------
        float
            Used capacity.

        Raises
        ------
        OSError
            When the scripted reading fails.
        """
        number = [item.mount_point for item in model.FILESYSTEMS].index(mount_point)
        readings, served = self.script.readings[number], self.record.served[number]
        value = readings[min(len(served), len(readings) - 1)]
        served.append(value)
        if value is None:
            raise OSError
        return value

    def detect(self, target_path: Path) -> BuildStatus:
        """Report the build fact.

        Returns
        -------
        BuildStatus
            Who owns the target.
        """
        return self.world.targets[target_path].build

    def holds_lock(self, candidate: Path) -> bool | None:
        """Report the Cargo lock fact.

        Returns
        -------
        bool | None
            Held, free, or unknown.
        """
        return self.world.targets[candidate].lock

    inspection_pass = staticmethod(contextlib.nullcontext)

    def inspect(self, path: Path) -> LeaseStatus:
        """Report the lease fact without taking it.

        Returns
        -------
        LeaseStatus
            Free, busy, or unknown.
        """
        return self.world.targets[path].lease

    def try_exclusive(self, path: Path) -> tuple[LeaseStatus, _Lease | None]:
        """Apply the interruptions due at this attempt, then take the lease.

        Returns
        -------
        tuple[LeaseStatus, _Lease | None]
            The status and, when acquired, the held lease.
        """
        number = model.owner(path)
        place = (number, self.attempts[number])
        self.attempts[number] += 1
        self.record.offered.append(path)
        for item in self.script.interruptions:
            if (item.filesystem, item.position) == place:
                self.world.targets[path] = model.changed(
                    self.world.targets[path], item.change, self.world.now
                )
        status = self.world.targets[path].lease
        held = self.record.held
        return status, _Lease(held, path) if status is LeaseStatus.ACQUIRED else None

    def delete(self, path: Path) -> bool:
        """Check the world at the moment of removal, then remove or fail.

        Returns
        -------
        bool
            Always ``True`` for a removal that succeeds.

        Raises
        ------
        CleanupError
            When the target's removal is set to fail.
        """
        self.record.violations.extend(self._judge(path))
        fails = self.world.targets[path].fails
        self.record.calls.append((path, not fails))
        if fails:
            msg = "removal failed"
            raise CleanupError(msg)
        del self.world.targets[path]
        return True

    def _judge(self, path: Path) -> list[str]:
        """Say why this target may not be removed at this instant.

        Returns
        -------
        list[str]
            One line for each rule the removal breaks; empty when it may go.
        """
        facts, seen = self.world.targets[path], self.record.before[path]
        allowed = model.Facts(seen.mtime, inode=seen.inode, fails=facts.fails)
        wrong = [
            (self.script.dry_run, "a dry run removed it"),
            (path not in self.record.held, "removed without its lease"),
            (facts != allowed, f"removed while protected: {facts}"),
            *self._too_soon(model.owner(path), facts.mtime),
        ]
        return [f"{path}: {reason}" for broken, reason in wrong if broken]

    def _too_soon(self, number: int, mtime: float | None) -> list[tuple[bool, str]]:
        """Hold a removal to the cutoff and watermark its sweep's readings set.

        Returns
        -------
        list[tuple[bool, str]]
            Each rule with whether the removal breaks it.
        """
        config = self.world.config
        first = self.record.served[number][0]
        if first is None or mtime is None:
            return [(True, "removed with usage or activity unknown")]
        mode = drawn.latched_mode([*self.record.histories[number], first], config)
        recent = self.world.now - mtime <= drawn.stale_after(mode, config)
        policy = {Mode.PRESSURE: config.pressure, Mode.CRITICAL: config.critical}
        # A failed reading stops every mode; only a pressure mode can recover.
        done = any(
            reading is None or (mode in policy and reading < policy[mode].exit_percent)
            for reading in self.record.served[number]
        )
        return [
            (recent, "removed too recent"),
            (done, "removed after recovery or a failed reading"),
        ]
