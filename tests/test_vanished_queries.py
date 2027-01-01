"""What a scan leaves on disk, and what it makes of metadata lost under it."""

import os
import stat
from pathlib import Path

import pytest
from git_repo_support import init_repository

from rust_cleanup.cargo_layout import CARGO_INFO
from rust_cleanup.discovery import fallback_check, scan_target_dirs
from tests.conftest import make_target
from tests.fallback_support import build_candidate, partial_target
from tests.test_vanished_faults import _once_listed, _refuse_listing

type Snapshot = dict[Path, tuple[int, int, bytes, int]]


def _snapshot(root: Path) -> Snapshot:
    """Record every entry at and below ``root``, listing with ``os.listdir``.

    That call is not the one the walk uses, so a refused listing does not hide
    anything from the record.

    Returns
    -------
    Snapshot
        Each path's kind, size, contents and modification time.
    """
    found: Snapshot = {}
    pending = [root]
    while pending:
        path = pending.pop()
        status = path.lstat()
        kind = stat.S_IFMT(status.st_mode)
        content = path.read_bytes() if stat.S_ISREG(status.st_mode) else b""
        found[path] = (kind, status.st_size, content, status.st_mtime_ns)
        if stat.S_ISDIR(status.st_mode):
            names = os.listdir(path)  # ruff: ignore[os-listdir] - iterdir is patched.
            pending.extend(path / name for name in names)
    return found


def test_a_scan_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The tree changes only as the test itself changes it.

    One directory is removed and one replaced by a file once the root has been
    listed, and a third refuses its listing.
    """
    root = tmp_path / "root"
    brief, swapped, locked = root / "brief", root / "swapped", root / "locked"
    for directory in (brief, swapped, locked):
        directory.mkdir(parents=True)
        (directory / "kept").write_text("keep", encoding="utf-8")
    target = make_target(root, "project", 1.0)
    before = _snapshot(root)
    expected: Snapshot = {}

    def disturbing() -> None:
        """Change the tree, having checked that the scan has not."""
        assert _snapshot(root) == before, "the scan wrote before the change"
        for directory in (brief, swapped):
            (directory / "kept").unlink()
            directory.rmdir()
        swapped.write_text("now a file", encoding="utf-8")
        expected.update(_snapshot(root))

    _refuse_listing(monkeypatch, locked, PermissionError(13, "denied"))
    _once_listed(monkeypatch, brief, disturbing)

    scan = scan_target_dirs(root)

    assert (scan.targets, scan.vanished, dict(scan.causes)) == (
        (target,),
        1,
        {"denied": 1, "other": 1},
    ), "the scan must have met all three paths"
    assert _snapshot(root) == expected, "a scan must not write"


@pytest.mark.parametrize("evidence", [True, False], ids=["evidence", "no-evidence"])
def test_metadata_lost_after_its_listing_leaves_the_fallback_to_decide(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    evidence: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - parametrized
) -> None:
    """The base rule declines; independent evidence may still accept.

    The lost file is not a vanished directory, so nothing is counted.
    """
    repository = init_repository(tmp_path / "repo")
    target = (partial_target if evidence else build_candidate)(repository)
    metadata = target / CARGO_INFO
    metadata.write_text("{}", encoding="utf-8")
    _once_listed(monkeypatch, target / "debug", metadata.unlink)

    scan = scan_target_dirs(repository, fallback_check)

    assert not metadata.exists(), "the metadata must have gone during the scan"
    assert (scan.complete, scan.vanished) == (True, 0), "nothing failed or vanished"
    assert scan.targets == ((target,) if evidence else ()), "wrong verdict"
    assert not scan.base_accepted, "the base rule must not have accepted it"
    assert [omission.reason for omission in scan.omissions] == (
        [] if evidence else ["fallback-insufficient-evidence"]
    ), "the fallback must have judged it"
