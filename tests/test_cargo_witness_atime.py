"""A dry run renews no file's access time in a fallback-admitted target.

Real Cargo builds a crate, the root metadata is removed, and Git ignores the
directory, so only the partial-output fallback can admit it. Directory access
times are outside the claim: listing renews them, and no rule reads them. The
witness therefore also requires that some directory's time did move and that no
group's last use changed with it (roadmap 1.2.3).
"""

import os
import stat
import time
import typing as typ

import artefact_trees as trees
import cargo_witness_support as support
import pytest
from cargo_witness_profile import layout_of
from fallback_support import previewed_groups
from git_repo_support import init_repository

from rust_cleanup import fallback

if typ.TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(300)]
DAY = 86400
# One instant, so that aging twice gives the same times.
NOW = time.time()


def _age(entries: list[Path]) -> None:
    """Make every entry one a plain read on a ``relatime`` mount would renew."""
    for path in entries:
        os.utime(path, (NOW - 40 * DAY, NOW - 35 * DAY), follow_symlinks=False)


def _times(entries: list[Path], *, directories: bool) -> dict[Path, tuple[int, int]]:
    """Read times by ``lstat`` alone: listing or reading would move them.

    Returns
    -------
    dict[Path, tuple[int, int]]
        Access and modification times of the directories, or of the rest.
    """
    found = {path: path.lstat() for path in entries}
    return {
        path: (seen.st_atime_ns, seen.st_mtime_ns)
        for path, seen in found.items()
        if stat.S_ISDIR(seen.st_mode) is directories
    }


def _require_moving_times(beside: Path) -> None:
    """Require independent file and directory times to move on this mount."""
    probe = beside / "atime-control"
    probe.write_bytes(b"x")
    directory = beside / "directory-atime-control"
    directory.mkdir()
    _age([probe, directory])
    before = {path: path.lstat().st_atime_ns for path in (probe, directory)}
    probe.read_bytes()
    tuple(directory.iterdir())
    for path, kind in ((probe, "file"), (directory, "directory")):
        if path.lstat().st_atime_ns <= before[path]:
            reason = f"a plain read on this mount did not move {kind} access time"
            if os.environ.get(support.MODE_VARIABLE) == "required":
                pytest.fail(reason)
            pytest.skip(reason)


def _partially_cleaned(crate: support.Crate) -> Path:
    """Build, then leave a target only the fallback could admit.

    Returns
    -------
    Path
        The target, without root metadata, in a repository that ignores it.
    """
    crate.cargo("build")
    target = crate.path / "target"
    (target / ".rustc_info.json").unlink(missing_ok=True)
    (target / "CACHEDIR.TAG").unlink()
    init_repository(crate.path)
    return target


def _last_uses(target: Path) -> dict[str, float]:
    """Date every group as the production inventory does.

    Returns
    -------
    dict[str, float]
        By hash; never empty.
    """
    found = {group.hash: group.last_used for group in trees.ten_days_on(target).groups}
    assert found, "there is no group to date"
    return found


def _twice_leaving_times(
    crate: Path, entries: list[Path], state: Path
) -> tuple[set[str], set[str]]:
    """Preview twice, and require every file's times to stay.

    Returns
    -------
    tuple[set[str], set[str]]
        What each run would remove.
    """
    files = _times(entries, directories=False)
    directories = _times(entries, directories=True)

    first = set(previewed_groups(crate, state / "first.json"))
    second = set(previewed_groups(crate, state / "second.json"))

    after = _times(entries, directories=False)
    moved = sorted(str(path) for path in files if after[path] != files[path])
    assert not moved, f"a dry run moved file times: {moved}"
    assert _times(entries, directories=True) != directories, "nothing was listed"
    return first, second


@support.ROWS
def test_a_dry_run_renews_no_file_of_a_fallback_target(
    row: dict, tmp_path: Path
) -> None:
    """Twice over: no file moves, and no group's last use changes."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        _require_moving_times(crate.path)
        target = _partially_cleaned(crate)
        fresh = target / "fresh"
        fresh.write_bytes(b"x")
        # Listed once: a directory's time moves when it is listed again.
        entries = [target, *target.rglob("*")]
        _age(entries)
        dated = _last_uses(target)
        _age(entries)
        # Recent activity, so that the target is previewed and not taken whole;
        # read long ago, so that a read of it would show.
        os.utime(fresh, (NOW - 40 * DAY, NOW))
        _age([target])

        first, second = _twice_leaving_times(crate.path, entries, tmp_path)

        assert _last_uses(target) == dated, "a group's last use changed"
        unread = _times([fresh], directories=False)
        fresh.read_bytes()
        assert _times([fresh], directories=False) != unread, "a read would not show"
        if layout_of(target / "debug") == "legacy":
            assert first, "nothing was planned"
            assert second == first, "the second run planned something else"
        else:
            # The per-unit layout is not recognized partially cleaned, so kept.
            declined = fallback.fallback_check(target)
            assert declined == fallback.OMIT_FALLBACK_FAMILIES, declined
            assert not first | second, "a declined target was previewed"
