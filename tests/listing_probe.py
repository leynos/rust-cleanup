"""Print the directories one dry-run sweep lists while it plans, as JSON.

Run as a child process, because an audit hook cannot be removed once added. The
arguments are the scan root, a state directory, and ``default`` for the
production activity walk, ``constant`` for a source that reads nothing, or
``off`` for the walk with the artefact preview turned off.
"""

import collections
import dataclasses
import json
import sys
from pathlib import Path

from sweep_events import place
from sweep_support import inert_sweep

from rust_cleanup import reclamation
from rust_cleanup.artefact_contracts import ArtefactPolicy
from rust_cleanup.config import DEFAULT_CONFIG


def main(root: str, state: str, source: str) -> None:
    """Sweep ``root`` and print how often each directory below it was listed."""
    listed: collections.Counter[str] = collections.Counter()
    planning = [True]
    reclaim = reclamation.Reclaimer.reclaim

    def hook(event: str, arguments: tuple) -> None:
        """Count one listing made before the deletion pass begins."""
        if planning[0] and event in {"os.scandir", "os.listdir"}:
            path = place(*arguments[:2])
            if path is None:
                listed["unplaced"] += 1
            elif Path(path).is_relative_to(root):
                listed[Path(path).relative_to(root).as_posix()] += 1

    def carry_out(
        reclaimer: reclamation.Reclaimer, plan: reclamation.FilesystemPlan
    ) -> None:
        """Mark that planning is over, then carry the plan out."""
        planning[0] = False
        reclaim(reclaimer, plan)

    reclamation.Reclaimer.reclaim = carry_out  # ty: ignore[invalid-assignment] - same signature.
    activity = (lambda _path: 1.0) if source == "constant" else None
    policy = ArtefactPolicy(enabled=source != "off")
    config = dataclasses.replace(DEFAULT_CONFIG, artefacts=policy)
    sys.addaudithook(hook)
    outcome = inert_sweep(
        Path(root),
        Path(state),
        dry_run=True,
        activity_getter=activity,
        config=config,
    )
    sys.stdout.write(json.dumps({"scanned": outcome.scanned, "listed": listed}))


if __name__ == "__main__":
    main(*sys.argv[1:])
