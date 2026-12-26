"""What the collector keeps from a walk, and when it says it saw too little."""

from pathlib import Path

import pytest

from rust_cleanup.activity import inventory_target
from rust_cleanup.artefact_collect import ArtefactCollector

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
