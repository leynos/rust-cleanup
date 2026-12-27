"""What the collector keeps from a walk, and when it says it saw too little."""

import os
from pathlib import Path

import pytest

from rust_cleanup.activity import inventory_target
from rust_cleanup.artefact_collect import ArtefactCollector
from rust_cleanup.artefact_layout import find_groups
from rust_cleanup.artefact_vocabulary import FileType, PreservationReason
from rust_cleanup.holding import MARKER_NAME, marker_text

HASH = "0" * 16


def test_the_collector_drops_the_trees_no_group_reaches(tmp_path: Path) -> None:
    """``incremental`` and its like are not kept, at any profile position."""
    dropped = [
        "doc/probe/index.html",
        "debug/incremental/p/s",
        "debug/examples/demo",
        "tri/release/incremental/p/s",
    ]
    kept = [f"debug/build/examples/{HASH}/fingerprint/lib-p", "debug/deps/x"]
    for name in (*dropped, *kept):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).touch()
    collector = ArtefactCollector(tmp_path)

    inventory_target(tmp_path, collector)

    paths = {member.relative_path for member in collector.members}
    assert set(kept) <= paths, sorted(paths)
    assert not set(dropped) & paths, sorted(paths)


def test_the_collector_is_offered_marks_that_give_no_activity(
    tmp_path: Path,
) -> None:
    """All but the target's own marker, and a holding directory alone."""
    unit = tmp_path / f"debug/build/p-{HASH}"
    held = unit / ".rust-cleanup-removing-1"
    held.mkdir(parents=True)
    (held / MARKER_NAME).write_bytes(marker_text(held))
    for path in (held / "gone", unit / "CACHEDIR.TAG", tmp_path / "CACHEDIR.TAG"):
        path.touch()
    newest = inventory_target(tmp_path).newest_mtime
    for path in (unit / "CACHEDIR.TAG", held / "gone", held):
        os.utime(path, (2e9, 2e9))
    collector = ArtefactCollector(tmp_path)

    walked = inventory_target(tmp_path, collector).newest_mtime

    paths = {m.relative_path for m in collector.members}
    within = unit.relative_to(tmp_path).as_posix()
    expected = {f"{within}/CACHEDIR.TAG", f"{within}/{held.name}"}
    assert {p for p in paths if p.startswith(f"{within}/")} == expected, paths
    assert "CACHEDIR.TAG" not in paths, sorted(paths)
    assert walked == newest, "a mark counted as activity"


def test_a_link_or_a_pipe_on_disk_keeps_its_group(tmp_path: Path) -> None:
    """A link is typed as a link, not as what it leads to."""
    target = tmp_path / "target"
    fingerprint = target / f"debug/.fingerprint/p-{HASH}"
    for name in (fingerprint / "lib-p", tmp_path / "elsewhere/file"):
        name.parent.mkdir(parents=True, exist_ok=True)
        name.touch()
    replaced = {
        f"debug/deps/libp-{HASH}.rlib": FileType.LINK,
        f"debug/native/p-{HASH}": FileType.LINK,
        f"debug/p-{HASH}.d": FileType.OTHER,
    }
    to_file, to_directory, pipe = (target / path for path in replaced)
    for path in (to_file, to_directory):
        path.parent.mkdir(parents=True, exist_ok=True)
    to_file.symlink_to(tmp_path / "elsewhere/file")
    to_directory.symlink_to(tmp_path / "elsewhere")
    os.mkfifo(pipe)
    collector = ArtefactCollector(target)

    inventory_target(target, collector)

    typed = {m.relative_path: m.file_type for m in collector.members}
    assert {path: typed[path] for path in replaced} == replaced, typed
    layout = find_groups(collector.device, collector.members, partial=collector.partial)
    assert not layout.listings, layout
    kept = {str(entry.relative_path): entry.reason for entry in layout.preserved}
    assert set(kept.values()) == {PreservationReason.MEMBER_LINK}, kept
    assert set(replaced) <= set(kept), kept


@pytest.mark.parametrize(
    "depth", ["debug", "debug/.fingerprint", f"debug/.fingerprint/p-{HASH}"]
)
def test_one_unread_entry_makes_the_walk_partial(
    depth: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``INV-partial``: a call without status, at any depth."""
    unit = tmp_path / f"debug/.fingerprint/p-{HASH}"
    unit.mkdir(parents=True)
    (unit / "lib-p").touch()
    refused = str(tmp_path / depth)
    real = Path.lstat

    def refusing(path: Path) -> object:
        """Fail for the one entry.

        Returns
        -------
        object
            The real status of any other.

        Raises
        ------
        PermissionError
            For that entry.
        """
        if str(path) == refused:
            raise PermissionError(refused)
        return real(path)

    monkeypatch.setattr(Path, "lstat", refusing)
    collector = ArtefactCollector(tmp_path)

    inventory_target(tmp_path, collector)

    assert collector.partial, "a partial walk looked whole"
