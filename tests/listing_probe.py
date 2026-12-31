"""Print the directories one dry-run sweep lists while it plans, as JSON.

Run as a child process, because an audit hook cannot be removed once added. The
arguments are the scan root, a state directory, and ``default`` for the
production activity walk or ``constant`` for a source that reads nothing.
"""

import collections
import json
import sys
from pathlib import Path

from conftest import RecordingSink
from sweep_events import place
from sweep_support import inert_sweep

from rust_cleanup.observability import EventEmitter

_PLANNING_END = ("filesystem_decision", "start")


def main(root: str, state: str, source: str) -> None:
    """Sweep ``root`` and print how often each directory below it was listed.

    Parameters
    ----------
    root : str
        Scan root to sweep, as a dry run.
    state : str
        Directory for the sweep's state file.
    source : str
        ``"default"`` to read activity with the production walk; any other
        value, ``"constant"`` in the tests, answers for every target without
        reading it.

    Notes
    -----
    Standard output gets one JSON object: ``scanned``, the number of targets
    accepted; ``listed``, listings during planning by path relative to
    ``root``, with ``unplaced`` counting those whose path is unknown; and
    ``planning_finished``, whether the end of planning was observed.
    """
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

    activity = None if source == "default" else lambda _path: 1.0
    sys.addaudithook(hook)
    outcome = inert_sweep(
        Path(root),
        Path(state),
        dry_run=True,
        activity_getter=activity,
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
