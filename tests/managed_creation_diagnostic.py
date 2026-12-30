"""Observe only a compiler-free creation command's discarded-output path.

This qualification-only diagnostic reuses Cuprum's pinned event API, the
existing deadline and the existing pidfd poll. It grants no account ownership.
No callback reads files, walks processes, starts commands or retains output.
"""

import asyncio
import copy
import dataclasses
import functools
import importlib.metadata
import os
import typing as typ

from checked_run import run_without_output
from cuprum import before, current_context, observe
from installed_capture import require_bounded_observers
from installed_contract import require
from managed_capability_fixture import _poll

if typ.TYPE_CHECKING:
    from cuprum import CommandResult, ExecEvent, ExecutionContext, SafeCmd


_PHASES = ("plan", "start", "exit")
_FAILURE_LIMIT = 4
_FAILURE_NAME_LIMIT = 64


@dataclasses.dataclass(slots=True)
class CreationObservation:
    """Hold at most three fixed events and one identity-checked direct-child pidfd."""

    argv: tuple[str, ...]
    events: list[dict] = dataclasses.field(default_factory=list)
    failures: list[str] = dataclasses.field(default_factory=list)
    descriptor: int | None = None
    binding: str = "unknown"
    close_status: str = "not-opened"
    deadline: dict | None = None
    active: bool = True

    def fail(self, reason: str) -> None:
        """Retain only a bounded, non-secret failure category."""
        if len(self.failures) < _FAILURE_LIMIT:
            self.failures.append(reason[:_FAILURE_NAME_LIMIT])

    def event(self, event: ExecEvent) -> None:
        """Record fixed scalar events without ever escaping from the start hook."""
        if not self.active:
            return
        try:
            self._observe(event)
        except BaseException as error:  # ruff: ignore[catch-exception-or-base-exception] - start precedes cleanup.
            # Permanent spawn-safety boundary, reviewed here:
            # https://github.com/leynos/rust-cleanup/pull/142#issuecomment-8176100910
            # Cuprum emits start before entering its process wait. Escaping
            # here could leave the child outside its cancellation cleanup.
            self.fail(type(error).__name__)

    def _observe(self, event: ExecEvent) -> None:
        """Join a fixed no-output event to its order and original process."""
        require(
            event.argv == self.argv
            and event.tags["capture"] is False
            and event.tags["echo"] is False,
            "unexpected creation diagnostic command",
        )
        self._order(event)
        self.events.append({
            "phase": event.phase,
            "pid": event.pid,
            "exit_code": event.exit_code,
        })
        if event.phase == "start":
            self._bind(event.pid)

    def _order(self, event: ExecEvent) -> None:
        """Refuse missing, duplicate, reordered or substituted exit events."""
        require(len(self.events) < len(_PHASES), "creation event overflow")
        require(event.phase == _PHASES[len(self.events)], "unexpected creation phase")
        if event.phase == "exit":
            require(
                event.pid == self.events[1]["pid"] and type(event.exit_code) is int,
                "different creation exit identity",
            )

    def _bind(self, pid: int | None) -> None:
        """Bind only an unreaped direct child, preserving unknown races."""
        require(type(pid) is int and pid > 0, "missing direct-child PID")
        require(self.descriptor is None, "duplicate creation start")
        self.descriptor = os.pidfd_open(typ.cast("int", pid))
        self.close_status = "open"
        original = os.waitid(
            os.P_PIDFD,
            self.descriptor,
            os.WEXITED | os.WNOHANG | os.WNOWAIT,
        )
        require(
            original is None or original.si_pid == pid,
            "substituted creation PID",
        )
        self.binding = "unreaped-direct-child"

    def sample(self) -> None:
        """Poll only the held original descriptor, without waiting or reading files."""
        if not self.active:
            return
        self.deadline = {"original": "unknown"}
        try:
            if self.binding == "unreaped-direct-child" and self.descriptor is not None:
                ended = _poll(self.descriptor, evidence=self.deadline)
                self.deadline["original"] = "exited" if ended else "not-exited"
        except (OSError, ValueError) as error:
            self.fail(type(error).__name__)

    def close(self) -> None:
        """Detach first, then close the owned handle without masking command failure."""
        self.active = False
        descriptor, self.descriptor = self.descriptor, None
        if descriptor is not None:
            try:
                os.close(descriptor)
                self.close_status = "closed"
            except OSError as error:
                self.close_status = "unknown"
                self.fail(type(error).__name__)

    def record(self) -> dict:
        """Copy bounded failed evidence, with no descriptor or inherited environment.

        Returns
        -------
        dict
            Diagnostic facts only; for example, not-exited describes the direct
            process rather than useradd descendants or account-creation success.
        """
        return copy.deepcopy({
            "version": 1,
            "cuprum": "0.1.0",
            "events": self.events,
            "binding": self.binding,
            "deadline": self.deadline,
            "close_status": self.close_status,
            "failures": self.failures,
        })


def _pidfd_watcher(_: SafeCmd, *, observation: dict) -> None:
    """Refuse an uncertified actual event loop before its command can spawn."""
    loop = asyncio.get_running_loop()
    kinds = [
        f"{type(item).__module__}.{type(item).__qualname__}"
        for item in (loop, vars(loop).get("_watcher"))
    ]
    require(
        kinds
        == [
            "asyncio.unix_events._UnixSelectorEventLoop",
            "asyncio.unix_events._PidfdChildWatcher",
        ],
        "uncertified creation child watcher",
    )
    observation["preconditions"] = {"version": 1, "loop": kinds[0], "watcher": kinds[1]}


def _run_creation(
    collector: CreationObservation,
    command: SafeCmd,
    context: ExecutionContext,
    observation: dict,
) -> CommandResult:
    """Own the internal hook and original descriptor until the bounded call ends.

    Returns
    -------
    CommandResult
        Actual direct-command status after observer detachment and handle close.
    """
    failed = False
    try:
        with (
            before(functools.partial(_pidfd_watcher, observation=observation)),
            observe(collector.event),
        ):
            return run_without_output(
                command, context=context, timeout=20, before_timeout=collector.sample
            )
    except BaseException:
        failed = True
        raise
    finally:
        collector.close()
        if failed:
            observation["diagnostic"] = collector.record()


def _completed(
    collector: CreationObservation,
    result: CommandResult,
    observation: dict,
) -> None:
    """Record failed diagnostics after cleanup, before ownership could be granted."""
    observation["status"] = result.exit_code
    if len(collector.events) != len(_PHASES) or collector.binding == "unknown":
        collector.fail("incomplete-observation")
    if collector.failures or result.exit_code != 0:
        observation["diagnostic"] = collector.record()
    require(not collector.failures, "creation diagnostic failed")


def creation(
    command: SafeCmd, context: ExecutionContext, observation: dict
) -> CommandResult:
    """Run only the initial exit-only call, retaining diagnostics on failure.

    Returns
    -------
    CommandResult
        Actual direct-command status. For example, an observation error after
        exit zero still refuses ownership before account lookup can run.
    """
    require_bounded_observers()
    require(
        importlib.metadata.version("cuprum") == "0.1.0", "unknown diagnostic runtime"
    )
    require(
        not current_context().before_hooks and not current_context().after_hooks,
        "inherited creation execution hooks",
    )
    collector = CreationObservation(command.argv_with_program)
    result = _run_creation(collector, command, context, observation)
    _completed(collector, result, observation)
    return result
