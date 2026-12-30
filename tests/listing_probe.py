"""Print the directories one dry-run sweep lists while it plans, as JSON.

Run as a child process, because an audit hook cannot be removed once added. The
arguments are the scan root, a state directory, and ``default`` for the
production activity walk, ``constant`` for a source that reads nothing, or
``off`` for the walk with the artefact preview turned off.
"""

import collections
import contextlib
import dataclasses
import json
import sys
import typing as typ
from pathlib import Path
from unittest import mock

from conftest import RecordingSink
from sweep_events import place
from sweep_support import inert_sweep

from rust_cleanup import activity, artefact_preview
from rust_cleanup.artefact_contracts import ArtefactPolicy
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.observability import EventEmitter

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.activity import Collector
    from rust_cleanup.artefact_contracts import TargetInventory

_PLANNING_END = ("filesystem_decision", "start")


@contextlib.contextmanager
def _inventories(root: Path, source: str) -> cabc.Generator[collections.Counter[str]]:
    """Observe both inventory import sites without replacing their traversal.

    Yields
    ------
    collections.Counter[str]
        Calls by full target name relative to the private scan root.

    The ``extra`` negative control repeats the first target's walk once,
    without feeding its collector twice. Other targets remain unchanged.
    """
    calls: collections.Counter[str] = collections.Counter()
    original = activity.inventory_target
    repeated = False

    def walk(directory: Path, collect: Collector | None = None) -> TargetInventory:
        """Return the real inventory and attribute every actual call.

        Returns
        -------
        TargetInventory
            The production traversal's original result.
        """
        nonlocal repeated
        name = directory.relative_to(root).as_posix()
        calls[name] += 1
        answer = original(directory, collect)
        if source == "extra" and not repeated:
            repeated = True
            walk(directory)
        return answer

    with (
        mock.patch.object(activity, "inventory_target", walk),
        mock.patch.object(artefact_preview, "inventory_target", walk),
    ):
        yield calls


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

    getter = (lambda _path: 1.0) if source == "constant" else None
    policy = ArtefactPolicy(enabled=source != "off")
    config = dataclasses.replace(DEFAULT_CONFIG, artefacts=policy)
    sys.addaudithook(hook)
    with _inventories(Path(root), source) as inventories:
        outcome = inert_sweep(
            Path(root),
            Path(state),
            dry_run=True,
            activity_getter=getter,
            config=config,
            events=EventEmitter(sink=sink),
        )
    result = {
        "interpreter": sys.executable,
        "probe": str(Path(__file__).resolve()),
        "sweep": sys.modules["rust_cleanup.sweep"].__file__,
        "activity": activity.__file__,
        "artefact_preview": artefact_preview.__file__,
        "scanned": outcome.scanned,
        "listed": listed,
        "planning_finished": _PLANNING_END in sink.boundaries(),
        "inventories": inventories,
    }
    sys.stdout.write(json.dumps(result))


if __name__ == "__main__":
    main(*sys.argv[1:])
