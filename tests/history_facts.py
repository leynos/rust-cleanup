"""The facts of a generated sweep history, and what one sweep records.

A target's facts are everything a port can be asked about it. A script is what
one sweep is told, and a record is what the ports saw it do. All of it is plain
data: nothing here calls production code.
"""

import dataclasses
import typing as typ
from pathlib import Path

from planner_doubles import NOW

from rust_cleanup.pressure import FilesystemIdentity
from rust_cleanup.reclaim import BuildStatus, LeaseStatus, ScopeStatus

if typ.TYPE_CHECKING:
    from rust_cleanup.diagnostics import FilesystemDiagnostics
    from rust_cleanup.pressure import Mode

FILESYSTEMS = (
    FilesystemIdentity(Path("/one"), 1),
    FilesystemIdentity(Path("/two"), 2),
)


@dataclasses.dataclass(frozen=True, slots=True)
class Facts:
    """Everything a port can be asked about one target.

    ``mtime`` is ``None`` when activity cannot be established, ``inode`` changes
    when the path is replaced, and ``fails`` makes its removal raise.
    """

    mtime: float | None
    build: BuildStatus = BuildStatus.FREE
    lock: bool | None = False
    lease: LeaseStatus = LeaseStatus.ACQUIRED
    inode: int = 1
    evidence: str | None = None
    scope: ScopeStatus = ScopeStatus.IN_SCOPE
    mount: str | None = None
    fails: bool = False

    def __repr__(self) -> str:
        """Show how long the target has been idle and only its unusual facts.

        Returns
        -------
        str
            A short form for a failing history.
        """
        idle = None if self.mtime is None else NOW - self.mtime
        odd = [
            f"{item.name}={getattr(value, 'name', value)}"
            for item in dataclasses.fields(self)[1:]
            if (value := getattr(self, item.name)) != item.default
        ]
        return f"Facts({', '.join([f'idle={idle}', *odd])})"


# Each change sets one fact. Those with no value here depend on the facts.
CHANGES: dict[str, dict[str, object]] = {
    "build": {"build": BuildStatus.ACTIVE},
    "build-uncertain": {"build": BuildStatus.UNCERTAIN},
    "lock": {"lock": True},
    "lock-unknown": {"lock": None},
    "lease": {"lease": LeaseStatus.BUSY},
    "lease-unknown": {"lease": LeaseStatus.UNKNOWN},
    "written": {},
    "touched": {},
    "unreadable": {"mtime": None},
    "replaced": {},
    "evidence": {"evidence": "no-evidence"},
    "link": {"scope": ScopeStatus.LINK},
    "outside": {"scope": ScopeStatus.OUTSIDE_ROOTS},
    "mount": {"mount": "mount-point"},
    "mount-unknown": {"mount": "mount-unknown"},
    "fails": {"fails": True},
}


def changed(facts: Facts, change: str, now: float) -> Facts:
    """Apply one named change to a target's facts.

    Returns
    -------
    Facts
        The facts after the change. ``touched`` moves a known time one second
        earlier, so the target stays old but no longer matches its snapshot.
    """
    if change == "written":
        return dataclasses.replace(facts, mtime=now)
    if change == "touched":
        older = now if facts.mtime is None else facts.mtime - 1
        return dataclasses.replace(facts, mtime=older)
    if change == "replaced":
        return dataclasses.replace(facts, inode=facts.inode + 1)
    return dataclasses.replace(facts, **CHANGES[change])


def owner(path: Path) -> int:
    """Name the filesystem a target lies on.

    Returns
    -------
    int
        The index of its mount point in ``FILESYSTEMS``.
    """
    return [item.mount_point for item in FILESYSTEMS].index(path.parents[1])


def target(filesystem: int, number: int) -> Path:
    """Name one target.

    Returns
    -------
    pathlib.Path
        The path ``<mount>/<number>/target``.
    """
    return FILESYSTEMS[filesystem].mount_point / f"p{number}" / "target"


class Interruption(typ.NamedTuple):
    """One change that lands while a filesystem's plan is being carried out."""

    filesystem: int
    position: int
    change: str


@dataclasses.dataclass(frozen=True, slots=True)
class Script:
    """What one sweep is told: its readings, interruptions and mode.

    Each filesystem has a list of readings, the first taken while planning and
    one more for each reread. ``None`` is a reading that fails.
    """

    readings: tuple[list[float | None], ...]
    interruptions: tuple[Interruption, ...] = ()
    dry_run: bool = False


@dataclasses.dataclass(slots=True)
class Record:
    """What happened in one sweep, as the ports saw it."""

    script: Script
    before: dict[Path, Facts]
    now: float
    histories: tuple[list[float], ...]
    served: tuple[list[float | None], ...] = dataclasses.field(
        default_factory=lambda: ([], [])
    )
    offered: list[Path] = dataclasses.field(default_factory=list)
    held: set[Path] = dataclasses.field(default_factory=set)
    # Every removal attempted, with whether it succeeded.
    calls: list[tuple[Path, bool]] = dataclasses.field(default_factory=list)
    diagnostics: dict[int, FilesystemDiagnostics] = dataclasses.field(
        default_factory=dict
    )
    saved: dict[int, Mode | None] = dataclasses.field(default_factory=dict)
    # What the first judge found wrong, for the test to assert on.
    violations: list[str] = dataclasses.field(default_factory=list)
