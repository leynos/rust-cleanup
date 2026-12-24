"""A target with anything mounted at or below it is kept.

Deleting a tree descends into whatever is mounted inside it, so both places that
judge a target, discovery and the check just before deletion, consult the mount
table. The tables here are scripted; nothing is mounted.
"""

import dataclasses
import os
import typing as typ

import pytest
from mount_support import write_table
from receipts_support import decode_receipts
from sweep_support import inert_sweep

from rust_cleanup import mount_probe, sweep_discovery
from rust_cleanup.active_build import BuildStatus
from rust_cleanup.receipts import LocalReceipts

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def _target(root: Path, name: str = "target") -> Path:
    """Create an accepted target holding a directory that could be mounted on.

    Returns
    -------
    pathlib.Path
        The target.
    """
    target = root / "crate" / name
    (target / "data").mkdir(parents=True)
    (target / "CACHEDIR.TAG").touch()
    (target / "data" / "keep").touch()
    return target


def _use_table(
    monkeypatch: pytest.MonkeyPatch, table: Path, *points: Path | str
) -> None:
    """Point the mount adapter at a scripted table."""
    monkeypatch.setattr(mount_probe, "MOUNT_TABLE", write_table(table, *points))


@pytest.mark.parametrize("below", ["", "data", "data/deep"])
@pytest.mark.parametrize("dry_run", [False, True], ids=["real", "dry-run"])
def test_a_target_with_a_mount_at_or_below_it_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, below: str, dry_run: bool
) -> None:
    """Discovery declines it with its own reason."""
    target = _target(tmp_path / "root")
    _use_table(monkeypatch, tmp_path / "mountinfo", target / below)

    outcome = inert_sweep(tmp_path / "root", tmp_path, dry_run=dry_run)

    assert (target / "data" / "keep").exists(), "the mounted tree was deleted"
    assert outcome.deleted == 0, "a mounted target was offered for deletion"
    assert [(item.path, item.reason) for item in outcome.omissions] == [
        (target, "mount-point")
    ], f"unexpected omissions: {outcome.omissions!r}"


def test_a_sibling_sharing_the_name_prefix_does_not_keep_a_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A mount below ``target-old`` is not below ``target``."""
    target = _target(tmp_path / "root")
    sibling = target.parent / "target-old"
    sibling.mkdir()
    _use_table(monkeypatch, tmp_path / "mountinfo", sibling, target.parent)

    outcome = inert_sweep(tmp_path / "root", tmp_path)

    assert outcome.deleted == 1, f"kept: {outcome.omissions!r}"
    assert not target.exists(), "the unmounted target survived"


@pytest.mark.parametrize(
    ("name", "linked"),
    [("real", True), (os.fsdecode(b"\xff\xfe build"), False)],
    ids=["through-a-linked-root", "not-utf8"],
)
def test_the_target_is_compared_as_the_table_names_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, name: str, linked: bool
) -> None:
    """A walked name is resolved, and both meet as the bytes the kernel holds."""
    target = _target(tmp_path / name)
    root = tmp_path / name
    if linked:
        root = tmp_path / "linked"
        root.symlink_to(tmp_path / name, target_is_directory=True)
    _use_table(monkeypatch, tmp_path / "mountinfo", target / "data")

    outcome = inert_sweep(root, tmp_path)

    assert (target / "data" / "keep").exists(), "the mounted tree was deleted"
    assert [item.reason for item in outcome.omissions] == ["mount-point"], (
        f"unexpected omissions: {outcome.omissions!r}"
    )


def test_a_kept_target_is_not_searched_for_nested_targets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing inside a mounted target is offered for deletion on its own."""
    target = _target(tmp_path / "root")
    nested = _target(target / "data")
    _use_table(monkeypatch, tmp_path / "mountinfo", target / "data")

    outcome = inert_sweep(tmp_path / "root", tmp_path)

    assert nested.exists(), "a target inside the mount was deleted"
    assert outcome.deleted == 0, "something inside a kept target was offered"


@pytest.mark.parametrize(
    "content",
    [None, b"", b"not a mount table\n", b"36 35 8:1 / / rw - ext4 /dev/sda1 rw"],
    ids=["absent", "empty", "garbage", "cut-short"],
)
def test_an_unusable_table_keeps_every_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: bytes | None
) -> None:
    """Without a trustworthy table nothing can be ruled out."""
    target = _target(tmp_path / "root")
    table = tmp_path / "mountinfo"
    if content is not None:
        table.write_bytes(content)
    monkeypatch.setattr(mount_probe, "MOUNT_TABLE", table)

    outcome = inert_sweep(tmp_path / "root", tmp_path)

    assert target.exists(), "a target was deleted without a readable table"
    assert [item.reason for item in outcome.omissions] == ["mount-unknown"], (
        f"unexpected omissions: {outcome.omissions!r}"
    )


@pytest.mark.parametrize(
    ("after", "reason"),
    [("mount", "mount-point"), ("damage", "mount-unknown")],
)
def test_the_table_is_read_again_before_deletion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, after: str, reason: str
) -> None:
    """A mount made, or a table lost, after discovery still keeps the target."""
    target = _target(tmp_path / "root")
    table = tmp_path / "mountinfo"
    _use_table(monkeypatch, table)

    class ChangesAfterDiscovery:
        """Change the table when the build check runs, after planning."""

        def detect(self, _target_path: Path) -> BuildStatus:
            """Change the table and report the target free.

            Returns
            -------
            BuildStatus
                Always free.
            """
            if after == "mount":
                write_table(table, target / "data")
            else:
                table.write_bytes(b"torn")
            return BuildStatus.FREE

    outcome = inert_sweep(
        tmp_path / "root", tmp_path, detector_factory=ChangesAfterDiscovery
    )

    assert (target / "data" / "keep").exists(), "the mounted tree was deleted"
    assert outcome.protection_reasons == {reason: 1}, (
        f"unexpected reasons: {outcome.protection_reasons!r}"
    )


class _Recorder:
    """Keep every decision offered to the receipt port, unfiltered."""

    def __init__(self) -> None:
        """Start with nothing recorded."""
        self.offered: list[tuple[str, str, Path]] = []

    def record(self, *, sweep_id: str, mode: str, decision: str, path: Path) -> None:
        """Keep one decision."""
        assert sweep_id, "the receipt names no sweep"
        self.offered.append((decision, mode, path))


def _fail_an_inspection(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every scan report one failed inspection, so the sweep stops."""
    scan_roots = sweep_discovery.scan_roots
    monkeypatch.setattr(
        sweep_discovery,
        "scan_roots",
        lambda *args, **options: dataclasses.replace(
            scan_roots(*args, **options), failures=1
        ),
    )


@pytest.mark.parametrize("dry_run", [False, True], ids=["real", "dry-run"])
@pytest.mark.parametrize("complete", [True, False], ids=["complete", "abandoned"])
def test_a_mount_found_by_discovery_is_receipted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, dry_run: bool, complete: bool
) -> None:
    """A target kept before planning is on record, even in an abandoned sweep.

    A directory that was never an accepted target gets no receipt.
    """
    root = tmp_path / "root"
    reasons = {
        _target(root / "seen"): "mount-point",
        _target(root / "unsure"): "mount-unknown",
    }
    (root / "other" / "target").mkdir(parents=True)
    if not complete:
        _fail_an_inspection(monkeypatch)
    receipts = _Recorder()

    outcome = inert_sweep(
        root,
        tmp_path,
        dry_run=dry_run,
        mount_check=reasons.__getitem__,
        receipts=receipts,
    )

    assert outcome.discovery_failed is not complete, "the scan was not as arranged"
    assert len(outcome.omissions) == 3, f"unexpected omissions: {outcome.omissions!r}"
    assert sorted(receipts.offered) == sorted(
        (reason, "unknown", target) for target, reason in reasons.items()
    ), "unexpected receipts"


@pytest.mark.parametrize("complete", [True, False], ids=["complete", "abandoned"])
def test_the_receipt_file_is_written_and_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, complete: bool
) -> None:
    """The sweep's own receipt reaches the disk and leaves no open descriptor."""
    target = _target(tmp_path / "root")
    if not complete:
        _fail_an_inspection(monkeypatch)
    closed: list[LocalReceipts] = []
    close = LocalReceipts.close

    def observed(receipts: LocalReceipts) -> None:
        """Note the sink, then close it."""
        closed.append(receipts)
        close(receipts)

    monkeypatch.setattr(LocalReceipts, "close", observed)

    inert_sweep(
        tmp_path / "root", tmp_path, mount_check=lambda _directory: "mount-point"
    )

    records = decode_receipts(tmp_path / "receipts")
    assert [(r["decision"], r["path"]) for r in records] == [
        ("mount-point", str(target))
    ], f"unexpected receipts: {records!r}"
    assert len(closed) == 1, "the sweep left its receipt file open"


def test_a_mount_found_before_deletion_is_receipted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The receipt carries the mount reason, so the decision is on record."""
    target = _target(tmp_path / "root")
    _use_table(monkeypatch, tmp_path / "mountinfo")

    outcome = inert_sweep(
        tmp_path / "root", tmp_path, mount_check=_mounted_after_discovery()
    )

    assert target.exists(), "the mounted tree was deleted"
    assert outcome.protection_reasons == {"mount-point": 1}, (
        f"unexpected reasons: {outcome.protection_reasons!r}"
    )
    receipts = "".join(
        path.read_text(encoding="utf-8")
        for path in (tmp_path / "receipts").glob("*.jsonl")
    )
    assert '"mount-point"' in receipts, f"no receipt for the mount: {receipts!r}"


@pytest.mark.parametrize(
    "damaged_as",
    [
        ("project name", "rw"),
        ("project rw,foo", "rw"),
        ("project rw foo", "rw"),
        ("project", "invalid"),
    ],
)
@pytest.mark.parametrize("when", ["discovery", "deletion"])
def test_a_damaged_mount_line_is_not_guessed_at(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    when: str,
    damaged_as: tuple[str, str],
) -> None:
    """A bare space would otherwise read as a mount well above the target."""
    parent, super_options = damaged_as
    target = _target(tmp_path / "root" / parent)
    table = tmp_path / "mountinfo"
    _use_table(monkeypatch, table)
    point = target / "data"
    damaged = f"36 35 8:1 / {point} rw - ext4 /dev/sda1 {super_options}\n".encode()

    def damage() -> None:
        """Add the damaged line to the table."""
        table.write_bytes(table.read_bytes() + damaged)

    class DamagesBeforeDeletion:
        """Add the line once the target has been planned."""

        def detect(self, _target_path: Path) -> BuildStatus:
            """Damage the table and report the target free.

            Returns
            -------
            BuildStatus
                Always free.
            """
            damage()
            return BuildStatus.FREE

    if when == "discovery":
        damage()
        outcome = inert_sweep(tmp_path / "root", tmp_path)
        reasons = {item.reason: 1 for item in outcome.omissions}
    else:
        outcome = inert_sweep(
            tmp_path / "root", tmp_path, detector_factory=DamagesBeforeDeletion
        )
        reasons = dict(outcome.protection_reasons)

    assert (target / "data" / "keep").exists(), "the mounted tree was deleted"
    assert reasons == {"mount-unknown": 1}, f"unexpected reasons: {reasons!r}"


def _mounted_after_discovery() -> cabc.Callable[[Path], str | None]:
    """Return a check that finds nothing once, then a mount.

    Returns
    -------
    collections.abc.Callable[[pathlib.Path], str | None]
        The scripted check.
    """
    answers = iter((None, "mount-point"))
    return lambda _directory: next(answers)
