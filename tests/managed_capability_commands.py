"""Fixed, bounded commands for one new disposable capability account.

This qualification-only composition reuses installed_capture and its env
catalogue. It accepts no programme, shell fragment or inherited environment
from the CLI. Its account and unit names derive from bounded run identity.
"""

import dataclasses
import hashlib
import re
import typing as typ

from checked_run import run_without_output
from cuprum import ExecutionContext, sh
from installed_capture import CATALOGUE, ENV, captured, require_bounded_observers
from installed_contract import require
from installed_wheel import SYSTEM
from managed_capability_precreation import SKELETON
from managed_creation_diagnostic import creation

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from cuprum import CommandResult, SafeCmd


COMMAND_LIMIT = 32
STDOUT_LIMIT = 16 * 1024
STDERR_LIMIT = 4 * 1024


@dataclasses.dataclass(slots=True)
class Commands:
    """Own fixed commands and finite observations for one selected attempt."""

    root: Path
    run: str
    attempt: str
    observations: list[dict] = dataclasses.field(default_factory=list)
    uid: int | None = None
    execution: (
        cabc.Callable[[SafeCmd, ExecutionContext, str, dict], CommandResult] | None
    ) = None
    source_binding: dict | None = None

    def __post_init__(self) -> None:
        """Refuse malformed identities before deriving any account argument."""
        require(
            all(
                re.fullmatch(r"[0-9]{1,20}", value) is not None
                and 0 < int(value) < 2**64
                for value in (self.run, self.attempt)
            ),
            "invalid capability command identity",
        )

    @property
    def name(self) -> str:
        """Name only this run attempt's fresh account and private units.

        Returns
        -------
        str
            A fixed ASCII prefix and sixteen hex digits, never caller text.
        """
        digest = hashlib.sha256((self.run + "/" + self.attempt).encode()).hexdigest()
        return "rccap" + digest[:16]

    def _call(self, *words: str, mode: str = "discard") -> str:
        """Run a fixed command under a clean environment and deadline.

        Returns
        -------
        str
            Bounded actual inspection output, otherwise empty with discarded
            streams explicitly recorded as unavailable, even on failure.

        Raises
        ------
        ValueError
            If no admitted or explicit fake execution port was supplied.
        """
        execution = self.execution
        if execution is None:
            message = "capability execution requires an admitted or explicit fake port"
            raise ValueError(message)
        require(mode in {"capture", "discard", "creation"}, "unknown capability mode")
        require(
            len(self.observations) < COMMAND_LIMIT,
            "capability command budget exhausted",
        )
        command = sh.make(ENV, catalogue=CATALOGUE)(
            "-i",
            *(f"{key}={value}" for key, value in sorted(SYSTEM.items())),
            "/usr/bin/sudo",
            "-n",
            *words,
        )
        require_bounded_observers()
        observation = {
            "argv": list(command.argv_with_program),
            "status": "unknown",
            "output": "captured" if mode == "capture" else "discarded",
            "stdout": None,
            "stderr": None,
        }
        self.observations.append(observation)
        context = ExecutionContext(cwd=self.root, errors="strict")
        result = execution(command, context, mode, observation)
        out = ""
        if mode == "capture":
            out, error = result.stdout or "", result.stderr or ""
            require(
                len(out.encode()) <= STDOUT_LIMIT
                and len(error.encode()) <= STDERR_LIMIT,
                "capability command evidence overflow",
            )
            observation.update(stdout=out, stderr=error)
        observation["status"] = result.exit_code
        require(result.exit_code == 0, "capability command failed")
        return out

    def create(self) -> None:
        """Create a fresh private account; uncertain creation never grants ownership."""
        self._call(
            "--",
            "/usr/sbin/useradd",
            "--create-home",
            "--skel",
            str(self.root / SKELETON),
            "--home-dir",
            f"/home/{self.name}",
            "--user-group",
            "--shell",
            "/usr/sbin/nologin",
            self.name,
            mode="creation",
        )

    def linger(self, *, enabled: bool) -> None:
        """Change only the freshly created account's persistent linger setting."""
        action = "enable-linger" if enabled else "disable-linger"
        self._call("--", "/usr/bin/loginctl", action, self.name)

    def manager(self, action: str) -> str:
        """Start, stop or inspect only the known new UID's manager.

        Returns
        -------
        str
            Actual systemctl output, with unknown actions refused locally.
        """
        require(
            action in {"start", "stop", "show"}
            and self.uid is not None
            and self.uid > 0,
            "unknown private manager",
        )
        args = (
            ("--property=MainPID,InvocationID,ControlGroup,ActiveState",)
            if action == "show"
            else ()
        )
        return self._call(
            "--",
            "/usr/bin/systemctl",
            action,
            *args,
            f"user@{self.uid}.service",
            mode="capture" if action == "show" else "discard",
        )

    def unit(self, action: str) -> str:
        """Operate only the fixed harmless unit in the new user's manager.

        Returns
        -------
        str
            Bounded actual service output. There is no Cargo or SDK route.
        """
        require(self.uid is not None and self.uid > 0, "unknown private user")
        prefix = (
            "-u",
            self.name,
            "--",
            "/usr/bin/env",
            "-i",
            "PATH=/usr/bin:/bin",
            "LANG=C.UTF-8",
            f"HOME=/home/{self.name}",
            f"XDG_RUNTIME_DIR=/run/user/{self.uid}",
            f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{self.uid}/bus",
        )
        if action == "start":
            args = (
                "/usr/bin/systemd-run",
                "--user",
                f"--unit={self.name}.service",
                f"--slice={self.name}.slice",
                "--property=Type=exec",
                "--property=RuntimeMaxSec=60",
                "--property=TimeoutStopSec=5",
                "/usr/bin/sleep",
                "45",
            )
        else:
            require(
                action in {"show", "stop", "stop-slice"},
                "unsupported capability unit action",
            )
            extra = (
                ("--property=MainPID,InvocationID,ControlGroup,ActiveState",)
                if action == "show"
                else ()
            )
            verb = "stop" if action == "stop-slice" else action
            unit = (
                f"{self.name}.slice"
                if action == "stop-slice"
                else f"{self.name}.service"
            )
            args = ("/usr/bin/systemctl", "--user", verb, *extra, unit)
        return self._call(
            *prefix, *args, mode="capture" if action == "show" else "discard"
        )


def bounded_execution(
    command: SafeCmd, context: ExecutionContext, mode: str, observation: dict
) -> CommandResult:
    """Execute an explicitly admitted capability command using the existing helpers.

    Returns
    -------
    CommandResult
        Actual status and selected output. For example, creation alone installs
        the bounded diagnostic; ordinary inspection retains bounded raw streams.

    Raises
    ------
    ValueError
        If the requested execution mode is unknown.
    """
    match mode:
        case "capture":
            return captured(command, context, seconds=20)
        case "discard":
            return run_without_output(command, context=context, timeout=20)
        case "creation":
            return creation(command, context, observation)
        case _:
            message = "unknown capability execution mode"
            raise ValueError(message)
