"""A mounted directory is never reported free because a table read was torn.

The mount table is read several times, with different read sizes, and the
passes are merged, because only absence from a pass is unreliable.
"""

import types
import typing as typ

import pytest
from kernel_table_support import ShrinkingTable, Table
from mount_support import mount_line

from rust_cleanup import mount_probe

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

PASSES = len(mount_probe._READ_SIZES)


def _script(monkeypatch: pytest.MonkeyPatch, opened: cabc.Callable[[], object]) -> None:
    """Make each opening of the mount table return what ``opened`` gives."""
    table = types.SimpleNamespace(open=lambda *_args, **_options: opened())
    monkeypatch.setattr(mount_probe, "MOUNT_TABLE", table)


@pytest.mark.parametrize("size", mount_probe._READ_SIZES)
def test_a_mount_one_read_size_skips_is_found_by_the_others(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, size: int
) -> None:
    """Every pass loses one entry, and each size loses a different one."""
    points = [tmp_path / f"mount-{number:03}" for number in range(100)]
    for point in points:
        point.mkdir()
    entries = [mount_line(point) for point in points]
    _script(monkeypatch, lambda: ShrinkingTable(entries))
    with monkeypatch.context() as single:
        single.setattr(mount_probe, "_READ_SIZES", (size,))
        lost = [point for point in points if mount_probe.mount_reason(point) is None]

    assert len(lost) == 1, "the fake table did not hide one mount"
    assert mount_probe.mount_reason(lost[0]) == "mount-point", (
        "a mount that one read size skips was missed"
    )


def test_every_pass_reads_with_its_own_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each pass asks for its own size throughout, and no two sizes match."""
    tables = [ShrinkingTable([mount_line("/")] * 2) for _ in range(PASSES)]
    unopened = iter(tables)
    _script(monkeypatch, lambda: next(unopened))

    mount_probe.mount_reason(tmp_path)

    assert [set(table.sizes) for table in tables] == [
        {size} for size in mount_probe._READ_SIZES
    ], "a pass did not read with its own size"
    assert len(set(mount_probe._READ_SIZES)) == PASSES, "two passes share a size"


@pytest.mark.parametrize("failing", range(PASSES))
@pytest.mark.parametrize(
    "damage",
    [None, b"not a mount table\n", mount_line("/") + b"\0\n"],
    ids=["io", "torn", "nul"],
)
def test_one_unusable_pass_leaves_the_question_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing: int, damage: bytes | None
) -> None:
    """The passes that worked do not outvote the one that did not."""
    remaining = iter(range(PASSES))

    def opened() -> Table:
        """Open the next pass, failing or damaging the chosen one.

        Returns
        -------
        Table
            The pass's table.

        Raises
        ------
        PermissionError
            If the chosen pass cannot be opened.
        """
        if next(remaining) != failing:
            return Table([mount_line("/")])
        if damage is None:
            raise PermissionError
        return Table([damage])

    _script(monkeypatch, opened)

    assert mount_probe.mount_reason(tmp_path) == "mount-unknown", (
        "an answer was given although a pass was unusable"
    )


def test_a_path_that_cannot_be_resolved_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The table names canonical paths, so an unresolvable one has no answer."""
    _script(monkeypatch, lambda: Table([mount_line("/")]))

    assert mount_probe.mount_reason(tmp_path) is None, "the table was not usable"
    assert mount_probe.mount_reason(tmp_path / "gone") == "mount-unknown", (
        "a path that does not resolve was given an answer"
    )
