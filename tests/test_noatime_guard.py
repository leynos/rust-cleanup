"""Every file a sweep opens inside a target is left with its access time.

The survey's readers ask for ``O_NOATIME``. This guard watches every way of
opening, so that a later reader which forgets to ask is caught.
"""

import os
import time
from pathlib import Path

import pytest
from conftest import make_target
from ext4_support import requires_git
from fallback_support import OLD_UNIT, old_partial_target
from git_repo_support import init_repository
from open_guard_support import note_opens
from sweep_support import inert_sweep

from rust_cleanup import holding

DAY = 86400

# Opened to ``flock`` and never read, so no access time can move.
_NEVER_READ = frozenset({".cargo-lock", ".cargo-build-lock"})


def _trees_to_guard(repository: Path) -> Path:
    """Make two kept partial targets, one to delete, and a marked one.

    ``target`` also holds a leftover of a stopped removal. ``two/target`` has
    no ``.rmeta``, so that its dep-info is read.

    Returns
    -------
    Path
        The partial target that a real run deletes.
    """
    one = old_partial_target(repository, "target", "metadata", "incremental")
    old_partial_target(repository / "two", "target", "dep-info", "incremental")
    idle = old_partial_target(repository / "three", "target", "metadata")
    (idle / "fresh").unlink()
    then = time.time() - 40 * DAY
    os.utime(idle, (then, then + 5 * DAY))
    make_target(repository, "marked", time.time())
    left = one / f"{holding.HOLDING_PREFIX}left"
    left.mkdir()
    (left / holding.MARKER_NAME).write_bytes(holding.marker_text(left))
    return idle


def _expected_reads(repository: Path) -> set[str]:
    """Name one file of each kind that the survey must have opened.

    Returns
    -------
    set[str]
        Paths relative to the repository.
    """
    record = f"debug/.fingerprint/demo-{OLD_UNIT}/lib-demo.json"
    session = f"incremental/demo-{OLD_UNIT}/s-hp57kd7g8m-1n5isau-{OLD_UNIT}"
    return {
        f"target/{record}",
        f"target/debug/deps/libdemo-{OLD_UNIT}.rmeta",
        f"two/target/debug/deps/demo-{OLD_UNIT}.d",
        f"two/target/debug/{session}/dep-graph.bin",
        f"three/target/{record}",
        f"target/{holding.HOLDING_PREFIX}left/{holding.MARKER_NAME}",
    }


@requires_git
@pytest.mark.parametrize("dry_run", [True, False], ids=["dry", "real"])
def test_every_file_a_sweep_opens_in_a_target_is_left_unrenewed(
    dry_run: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - pytest
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A later reader that forgets the flag is caught here, on either path."""
    repository = init_repository(tmp_path / "repo").resolve()
    idle = _trees_to_guard(repository)
    seen = note_opens(monkeypatch, repository)

    now = time.time()
    outcome = inert_sweep(
        repository,
        tmp_path,
        dry_run=dry_run,
        now=now,
        activity_getter=lambda path: 1.0 if path == idle else now,
    )

    taken = [] if dry_run else outcome.filesystems[0].deleted_paths
    assert taken == ([] if dry_run else [idle]), "not the paths under guard"
    assert idle.exists() is dry_run, "a real run did not remove the idle target"
    missed = _expected_reads(repository) - seen.keys()
    assert not missed, f"the guard saw no open of {missed}: {sorted(seen)}"
    renewing = sorted(
        name
        for name, unrenewed in seen.items()
        if not unrenewed and Path(name).name not in _NEVER_READ
    )
    assert not renewing, f"opened without O_NOATIME: {renewing}"
