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

from conftest import RecordingSink
from sweep_events import place
from sweep_support import inert_sweep

from rust_cleanup.artefact_contracts import ArtefactPolicy
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.observability import EventEmitter

_PLANNING_END = ("filesystem_decision", "start")


def main(root: str, state: str, source: str) -> None:
    """Sweep ``root`` and print how often each directory below it was listed."""
    listed: collections.Counter[str] = collections.Counter()
    sink = RecordingSink()

    def hook(event: str, arguments: tuple) -> None:
        """Count one listing made before the deletion pass begins."""
        if (
            event not in {"os.scandir", "os.listdir"}
            or _PLANNING_END in sink.boundaries()
        ):
            return
        path = place(*arguments[:2])
        if path is None:
            listed["unplaced"] += 1
        elif Path(path).is_relative_to(root):
            listed[Path(path).relative_to(root).as_posix()] += 1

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
        events=EventEmitter(sink=sink),
    )
    result = {
        "scanned": outcome.scanned,
        "listed": listed,
        "planning_finished": _PLANNING_END in sink.boundaries(),
    }
    sys.stdout.write(json.dumps(result))


if __name__ == "__main__":
    main(*sys.argv[1:])
