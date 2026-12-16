"""Inert sweep arrangements shared by the fallback and provenance suites.

Both suites need the same thing: a real cleanup sweep in which every safeguard
other than the one under test is scripted open. Process ownership is free,
activity is stale, usage is measurable, and the filesystem identity is
synthetic, so the only decision that varies is the one each suite is about.

Keeping one builder here means a later change to the arrangement cannot drift
between suites that are meant to be comparing the same sweep.
"""

import typing as typ
from pathlib import Path

from conftest import InactiveBuilds, RunOptions, build_run, synthetic_identity

from rust_cleanup import CleanupOutcome, cleanup_scan_roots
from rust_cleanup.state import StateStore


def inert_sweep(
    root: Path | tuple[Path, ...],
    tmp_path: Path,
    *,
    dry_run: bool = False,
    **overrides: object,
) -> CleanupOutcome:
    """Run one sweep over ``root`` with every safeguard scripted open.

    Parameters
    ----------
    root : Path | tuple[Path, ...]
        Root, or effective roots, to sweep.
    tmp_path : Path
        Test directory holding the sweep's state document.
    dry_run : bool, default=False
        Whether the sweep only plans its deletions.
    **overrides : object
        Additional ``CleanupRun`` options layered over the inert defaults,
        such as a scripted detector, lock probe, or activity reader.

    Returns
    -------
    CleanupOutcome
        The completed sweep outcome.
    """
    options: RunOptions = {
        "state_store": StateStore(tmp_path / "state.json"),
        "active_build_detector": InactiveBuilds(),
        "usage_getter": lambda _path: 1.0,
        "identity_getter": lambda _path: synthetic_identity(tmp_path),
        "activity_getter": lambda _path: 1.0,
        "now": 10000,
        "dry_run": dry_run,
    }
    options.update(typ.cast("RunOptions", overrides))
    roots = (root,) if isinstance(root, Path) else root
    return cleanup_scan_roots(roots, build_run(**options))
