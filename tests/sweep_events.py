"""Watch one sweep from inside, through audit events and the deletion pass.

Every directory listing and removal is placed by the absolute path it acted on,
however it was named: through a descriptor, as text or bytes, or relative to
the descriptor of its directory. One that cannot be placed is kept as such,
and the measurement fails rather than count it.
"""

import dataclasses
import os
import time
import typing as typ
from pathlib import Path

from rust_cleanup import active_build, reclamation

_LISTINGS = {"os.scandir", "os.listdir"}
_REMOVALS = {"os.remove", "os.rmdir", "shutil.rmtree"}


def place(argument: object, directory: object = -1) -> str | None:
    """Say which absolute path an audit event's argument names.

    Returns
    -------
    str | None
        The path, or ``None`` when it cannot be told where the event happened.
    """
    try:
        match argument:
            case int():
                path = str(Path(f"/proc/self/fd/{argument}").readlink())
            case str() | bytes() | os.PathLike():
                path = os.fsdecode(typ.cast("str | bytes | os.PathLike[str]", argument))
                if not path.startswith("/") and isinstance(directory, int):
                    parent = Path(f"/proc/self/fd/{directory}").readlink()
                    path = f"{parent}/{path}"
            case _:
                return None
    except OSError:
        return None
    return path if path.startswith("/") else None


@dataclasses.dataclass(slots=True)
class Tally:
    """What one sweep of ``tree`` was seen to do.

    Planning scans are listings in the tree before the deletion pass begins,
    which re-checks each target before it removes it. A process snapshot lists
    ``/proc`` itself, at any stage.
    """

    tree: Path
    started: float = dataclasses.field(default_factory=time.monotonic)
    planning_scans: int = 0
    process_scans: int = 0
    deleting: bool = False
    uncertain_snapshots: dict[str, int] = dataclasses.field(
        default_factory=lambda: {"planning": 0, "deletion": 0}
    )
    first_removal: float | None = None
    unplaced: list[str] = dataclasses.field(default_factory=list)

    def hook(self, event: str, arguments: tuple) -> None:
        """Count one audit event, if it is a listing or a removal."""
        listing = event in _LISTINGS
        if not listing and event not in _REMOVALS:
            return
        path = place(*arguments[:2])
        if path is None:
            self.unplaced.append(f"{event}{arguments!r}")
        elif listing and path == "/proc":
            self.process_scans += 1
        elif Path(path).is_relative_to(self.tree):
            if listing:
                self.planning_scans += not self.deleting
            elif self.first_removal is None:
                self.first_removal = time.monotonic() - self.started

    def watch_snapshots(self) -> None:
        """Count, by pass, the process snapshots that could not rule a build out.

        Telemetry reports only the planning snapshot, so this wraps the detector
        both passes take theirs from.
        """
        taken = active_build.ProcActiveBuildDetector.snapshot

        def snapshot(
            *args: object,
            **kwargs: object,
        ) -> active_build.ProcActiveBuildDetector:
            """Take one snapshot and note whether it was complete.

            Returns
            -------
            rust_cleanup.active_build.ProcActiveBuildDetector
                The detector, unchanged.
            """
            detector = typ.cast("typ.Any", taken)(*args, **kwargs)
            stage = "deletion" if self.deleting else "planning"
            self.uncertain_snapshots[stage] += detector.uncertain
            return detector

        active_build.ProcActiveBuildDetector.snapshot = snapshot  # ty: ignore[invalid-assignment] - same signature.

    def watch_deletion_pass(self) -> None:
        """Mark where planning ends: when the sweep starts to carry it out."""
        reclaimed = reclamation.Reclaimer.reclaim

        def reclaim(
            reclaimer: reclamation.Reclaimer, plan: reclamation.FilesystemPlan
        ) -> None:
            """Mark the boundary, then carry the plan out."""
            self.deleting = True
            reclaimed(reclaimer, plan)

        reclamation.Reclaimer.reclaim = reclaim  # ty: ignore[invalid-assignment] - same signature.
