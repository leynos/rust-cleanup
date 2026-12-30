"""Order one compiler-free fixture's live observations, stop and recovery.

The observation helpers hold the original kernel handles. This composition
never treats a command deadline as retirement and never adopts an account
after uncertain creation. It owns no native admission or production service.
"""

import asyncio
import contextlib
import dataclasses
import sys
import typing as typ
from pathlib import Path

import managed_capability_fixture as fixture
from installed_contract import require
from installed_lane_results import small
from managed_capability_budget import observe

if typ.TYPE_CHECKING:
    from managed_capability_commands import Commands


@dataclasses.dataclass(frozen=True, slots=True)
class Held:
    """Original task handles and service/slice/manager scopes for this fixture."""

    manager: int
    service: int
    scopes: list[tuple[int, dict]]


def _start(commands: Commands, receipt: dict, stack: contextlib.ExitStack) -> Held:
    """Observe the actual live manager and fixed harmless service.

    Returns
    -------
    Held
        Original handles, with descriptors owned by the caller's exit stack.
    """
    prefix = f"/user.slice/user-{commands.uid}.slice/user@{commands.uid}.service"
    commands.linger(enabled=True)
    commands.manager("start")
    manager = fixture.properties(commands.manager("show"))
    require(manager["ControlGroup"] == prefix, "unexpected manager cgroup")
    manager_pid, receipt["manager"] = fixture._process(
        stack, manager, typ.cast("int", commands.uid)
    )
    scopes = [fixture._scope(stack, prefix)]
    receipt["service_start_attempted"] = True
    commands.unit("start")
    service = fixture.properties(commands.unit("show"))
    slice_path = prefix + f"/{commands.name}.slice"
    require(
        service["ControlGroup"] == slice_path + f"/{commands.name}.service",
        "unexpected service cgroup",
    )
    service_pid, receipt["service"] = fixture._process(
        stack, service, typ.cast("int", commands.uid)
    )
    scopes.extend([
        fixture._scope(stack, service["ControlGroup"]),
        fixture._scope(stack, slice_path),
    ])
    scopes = [scopes[1], scopes[2], scopes[0]]
    receipt["scopes"] = [item[1] for item in scopes]
    return Held(manager_pid, service_pid, scopes)


def _retire(commands: Commands, receipt: dict, held: Held) -> None:
    """Require the original tasks and all held boundaries retired before success."""
    require(
        fixture.properties(commands.unit("show")) == receipt["service"]["unit"],
        "service changed before stop",
    )
    for scope in held.scopes:
        fixture._same_scope(scope[1])
    commands.unit("stop")
    commands.unit("stop-slice")
    require(
        fixture._poll(held.service, 1000, evidence=receipt["service"]),
        "original fixture process not retired",
    )
    fixture._empty(held.scopes[:2])
    commands.manager("stop")
    commands.linger(enabled=False)
    stopped = fixture.properties(commands.manager("show"))
    require(
        stopped["ActiveState"] == "inactive" and stopped["MainPID"] == "0",
        "private manager remains active",
    )
    require(
        fixture._poll(held.manager, 1000, evidence=receipt["manager"]),
        "original manager process not retired",
    )
    fixture._linger_absent(commands.name)
    fixture._empty(held.scopes)
    receipt["retirement"] = {
        "service": True,
        "slice": True,
        "manager": True,
        "linger_absent": True,
        "rechecked": True,
    }


def _recover(
    commands: Commands, receipt: dict, *, original: BaseException | None = None
) -> None:
    """Attempt every owned stop, deferring unexpected errors and interruptions.

    For example, a broken adapter still permits the remaining owned stops.
    An interruption already in flight retains priority over recovery errors.
    """
    actions = (
        [lambda: commands.unit("stop"), lambda: commands.unit("stop-slice")]
        if receipt.get("service_start_attempted")
        else []
    )
    actions += [
        lambda: commands.manager("stop"),
        lambda: commands.linger(enabled=False),
    ]
    receipt["recovery"] = []
    errors: list[BaseException] = []
    for action in actions:
        try:
            action()
            receipt["recovery"].append("command-returned")
        except (Exception, KeyboardInterrupt, asyncio.CancelledError) as error:  # ruff: ignore[catch-exception-or-base-exception] - deferred.
            receipt["recovery"].append(type(error).__name__)
            errors.append(error)
    _recovery_failure(errors, original)


def _recovery_failure(
    errors: list[BaseException], original: BaseException | None
) -> None:
    """Preserve the first interruption, otherwise the first unexpected failure.

    For example, an in-flight cancellation outranks a later adapter TypeError.
    Known stop failures remain receipt evidence for the original failed attempt.
    """
    interrupted = next(
        (
            error
            for error in (original, *errors)
            if isinstance(error, (KeyboardInterrupt, asyncio.CancelledError))
        ),
        None,
    )
    if interrupted is not None:
        raise interrupted
    unexpected = next(
        (
            error
            for error in errors
            if not isinstance(error, (OSError, ValueError, RuntimeError))
        ),
        None,
    )
    if unexpected is not None:
        raise unexpected


def execute(commands: Commands, receipt: dict) -> None:
    """Prove one fresh account's fixed fixture live, then prove its retirement.

    For example, a populated original slice raises and records recovery even
    if every command returned zero. Unknown creation never reaches this stop
    sequence because the new identity must be bound first.
    """
    receipt["account"] = fixture._account(commands)
    receipt.setdefault("resources", {})["home"] = observe(
        Path(receipt["account"]["home"])
    )
    controller = small(Path("/proc/self/cgroup"), 65536).decode("ascii")
    require(
        f"/user-{commands.uid}.slice/" not in controller,
        "controller shares fixture boundary",
    )
    completed = False
    try:
        with contextlib.ExitStack() as stack:
            held = _start(commands, receipt, stack)
            _retire(commands, receipt, held)
            completed = True
    finally:
        if not completed:
            _recover(commands, receipt, original=sys.exception())
