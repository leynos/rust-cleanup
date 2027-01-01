"""What a scan leaves on disk, and what it makes of metadata lost under it."""

import contextlib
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


def _remove_once_listed_twice(
    monkeypatch: pytest.MonkeyPatch, listed: Path, doomed: Path
) -> None:
    """Remove ``doomed`` after the second listing of ``listed``.

    The judgement lists a directory below a candidate once for its artefacts
    and once more for the profiles nested in it.
    """
    real = os.scandir
    listings = []

    def scanning(asked: str) -> object:
        """List, and remove the file once the second listing is taken.

        Returns
        -------
        object
            The entries, as ``os.scandir`` would give them.
        """
        with real(asked) as entries:
            found = list(entries)
        if Path(asked) == listed:
            listings.append(asked)
            if len(listings) == 2:
                doomed.unlink()
        return contextlib.nullcontext(found)

    monkeypatch.setattr(os, "scandir", scanning)


@pytest.mark.parametrize("below", ["candidate", "profile"])
def test_a_file_lost_before_its_profile_check_is_not_a_vanished_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, below: str
) -> None:
    """Only directories vanish; a file the listing showed is not asked about."""
    root = tmp_path / "root"
    target = root / "target"
    profile = target / "debug"
    profile.mkdir(parents=True)
    (target / CARGO_INFO).write_text("{}", encoding="utf-8")
    lost = (target if below == "candidate" else profile) / "notes"
    lost.write_text("x", encoding="utf-8")
    if below == "candidate":
        _once_listed(monkeypatch, profile, lost.unlink)
    else:
        _remove_once_listed_twice(monkeypatch, profile, lost)

    scan = scan_target_dirs(root)

    assert not lost.exists(), "the file must have gone during the scan"
    assert (scan.complete, scan.vanished) == (True, 0), "no directory was lost"
    assert not scan.targets, "a lost file is never grounds to accept"
    assert [omission.reason for omission in scan.omissions] == ["lookalike"], (
        "the candidate must be judged as usual"
    )


def _record_listings(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Record the real directory behind every listing, by path or descriptor.

    Returns
    -------
    list[pathlib.Path]
        The directories, filled in as they are listed.
    """
    real = os.scandir
    listed: list[Path] = []

    def scanning(asked: str | int) -> object:
        """Note which directory is asked for, then list it.

        Returns
        -------
        object
            The real listing.
        """
        name = f"/proc/self/fd/{asked}" if isinstance(asked, int) else asked
        listed.append(Path(name).resolve())
        return real(asked)

    monkeypatch.setattr(os, "scandir", scanning)
    return listed


def test_a_candidate_swapped_for_a_link_is_not_listed_through_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The second listing of a candidate never leads outside the root."""
    root, outside = tmp_path / "root", tmp_path / "outside"
    target = make_target(root, "project", 1.0)
    make_target(outside, "nested", 1.0)

    def swapping(judged: Path) -> None:
        """Replace the candidate with a link and report a path lost inside it.

        Raises
        ------
        FileNotFoundError
            The first time the candidate is judged.
        """
        if judged == target and not judged.is_symlink():
            judged.rename(tmp_path / "away")
            judged.symlink_to(outside)
            raise FileNotFoundError(2, "gone", str(judged / "lost"))

    listed = _record_listings(monkeypatch)

    scan = scan_target_dirs(root, mount_check=swapping)

    assert target.is_symlink(), "the candidate must have been swapped"
    assert not scan.targets, "nothing reached through the link may be offered"
    assert scan.causes == {"other": 1}, "the swap must make the scan incomplete"
    assert not [path for path in listed if path.is_relative_to(outside.resolve())], (
        "the link's destination must never be listed"
    )
