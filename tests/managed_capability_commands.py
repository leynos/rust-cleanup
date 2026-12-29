"""Fixed, bounded commands for one new disposable capability account.

This qualification-only composition reuses installed_capture and its env
catalogue. It accepts no programme, shell fragment or inherited environment
from the CLI. Its account and unit names derive from bounded run identity.
"""

import dataclasses
import hashlib
import re
import typing as typ

from cuprum import ExecutionContext, sh
from installed_capture import CATALOGUE, ENV, captured
from installed_contract import require
from installed_wheel import SYSTEM

if typ.TYPE_CHECKING:
    from pathlib import Path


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

    def _call(self, *words: str, allowed: tuple[int, ...] = (0,)) -> str:
        """Capture a fixed command under a clean environment and deadline.

        Returns
        -------
        str
            Its bounded actual output. A failure is recorded before refusal.
        """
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
        observation = {"argv": list(command.argv_with_program), "status": "unknown"}
        self.observations.append(observation)
        result = captured(
            command, ExecutionContext(cwd=self.root, errors="strict"), seconds=20
        )
        out, error = result.stdout or "", result.stderr or ""
        require(
            len(out.encode()) <= STDOUT_LIMIT and len(error.encode()) <= STDERR_LIMIT,
            "capability command evidence overflow",
        )
        observation.update(status=result.exit_code, stdout=out, stderr=error)
        require(result.exit_code in allowed, "capability command failed")
        return out

    def create(self) -> None:
        """Create a fresh private account; uncertain creation never grants ownership."""
        self._call(
            "--",
            "/usr/sbin/useradd",
            "--create-home",
            "--user-group",
            "--shell",
            "/usr/sbin/nologin",
            self.name,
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
            "--", "/usr/bin/systemctl", action, *args, f"user@{self.uid}.service"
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
        return self._call(*prefix, *args)
