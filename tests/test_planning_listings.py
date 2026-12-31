"""Planning lists each directory of an accepted target once for activity.

``INV-listings``: a dry run with the production activity walk, less one whose
activity source reads nothing, leaves exactly the walk's listings. The second
run's own listings are discovery's, among them the fallback survey of a
partially cleaned target, which is admission and not planning (design §11.4).
"""

import collections
import json
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs the probe.
import sys
from pathlib import Path

from ext4_support import requires_git
from fallback_support import partial_target
from git_repo_support import init_repository
from removal_support import make_target

from rust_cleanup.holding import HOLDING_PREFIX, MARKER_NAME, marker_text

_PROBE = Path(__file__).with_name("listing_probe.py")
# What admission lists in a partial target today, with no activity walk.
_ADMISSION = {
    "": 3,
    "/debug": 2,
    "/debug/.fingerprint": 2,
    "/debug/.fingerprint/demo-0123456789abcdef": 2,
    "/debug/deps": 2,
    "/debug/incremental": 1,
}


def _directories(target: Path, root: Path) -> set[str]:
    """Name the directories the activity walk enters, relative to ``root``.

    Returns
    -------
    set[str]
        The target and each directory below it outside a holding directory.
    """
    found = {target, *(path for path in target.rglob("*") if path.is_dir())}
    return {
        path.relative_to(root).as_posix()
        for path in found
        if not path.is_symlink() and HOLDING_PREFIX not in path.as_posix()
    }


def _listed(root: Path, state: Path, source: str) -> collections.Counter[str]:
    """Count one dry run's planning listings in a child process.

    Returns
    -------
    collections.Counter[str]
        Listings of each directory, relative to ``root``.
    """
    done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv.
        [sys.executable, str(_PROBE), str(root), str(state), source],
        capture_output=True,
        check=True,
        text=True,
        timeout=25,
    )
    seen = json.loads(done.stdout)
    assert seen["planning_finished"], "the probe observed the planning boundary"
    assert seen["scanned"] == 2, "both targets are accepted"
    assert "unplaced" not in seen["listed"], "every listing is placed"
    return collections.Counter(seen["listed"])


@requires_git
def test_planning_lists_each_target_directory_once(tmp_path: Path) -> None:
    """Activity adds one listing of each directory it enters, and no other."""
    root = tmp_path / "root"
    marked = make_target(root / "marked")
    holding = marked / f"{HOLDING_PREFIX}0123456789abcdef"
    (holding / "debug").mkdir(parents=True)
    (holding / MARKER_NAME).write_bytes(marker_text(holding))
    (tmp_path / "elsewhere" / "deeper").mkdir(parents=True)
    (marked / "linked").symlink_to(tmp_path / "elsewhere")
    partial = partial_target(init_repository(root / "repository"))
    expected = _directories(marked, root) | _directories(partial, root)

    walked = _listed(root, tmp_path, "default")
    discovered = _listed(root, tmp_path, "constant")

    assert walked - discovered == collections.Counter(expected), "once each"
    assert not discovered - walked, "no activity source hides a listing"
    name = partial.relative_to(root).as_posix()
    admitted = {tail: discovered[f"{name}{tail}"] for tail in _ADMISSION}
    assert admitted == _ADMISSION, "admission of a partial target is as it was"
