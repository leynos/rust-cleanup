"""Check the production mount classifier of design §11.7.

Crafted ``mountinfo`` and ``fdinfo`` files stand for mounts that a test cannot
make; ``test_mount_witness`` classes real ones.
"""

import dataclasses
import functools
import itertools
import os
import typing as typ

import pytest

from rust_cleanup import atime_mounts
from rust_cleanup.artefact_vocabulary import AtimeClass, PreservationReason

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

# A noatime bind of a filesystem mounted relatime: field 6 is per mount, the
# trailing options belong to the superblock.
TABLE = (
    b"36 1 8:1 / /srv rw,relatime shared:1 - ext4 /dev/sda1 rw\n"
    b"90 36 8:1 /x /mnt rw,noatime - ext4 /dev/sda1 rw,relatime\n"
    b"91 36 8:2 / /strict rw - xfs /dev/sdb rw\n"
    b"93 36 8:1 /y /ro ro,relatime - ext4 /dev/sda1 rw\n"
    b"94 36 8:3 / /sealed rw,relatime - ext4 /dev/sdc ro\n"
    b"95 36 0:50 / /merged rw,relatime - overlay overlay rw,lowerdir=/l,upperdir=/u\n"
    b"96 36 0:51 /a,ro,b /data rw,relatime - btrfs /dev/sdd rw,subvol=/a,ro,b\n"
)
DISABLED = (AtimeClass.DISABLED, PreservationReason.ATIME_DISABLED)
READ_ONLY = os.ST_RDONLY | os.ST_RELATIME
UNREADABLE = (AtimeClass.UNAVAILABLE, PreservationReason.ATIME_UNREADABLE)


@pytest.mark.parametrize(
    ("mount_id", "flags", "expected"),
    [
        (36, os.ST_RELATIME, (AtimeClass.COALESCED, None)),
        (90, os.ST_NOATIME, DISABLED),
        (91, 0, (AtimeClass.STRICT, None)),
        (
            90,
            os.ST_RELATIME,
            (AtimeClass.UNAVAILABLE, PreservationReason.ATIME_SOURCES_DISAGREE),
        ),
        (
            92,
            0,
            (AtimeClass.UNAVAILABLE, PreservationReason.ATIME_MOUNT_UNMATCHED),
        ),
        (93, READ_ONLY, DISABLED),
        (94, READ_ONLY, DISABLED),
        (
            93,
            os.ST_RELATIME,
            (AtimeClass.UNAVAILABLE, PreservationReason.ATIME_SOURCES_DISAGREE),
        ),
        (95, os.ST_RELATIME, (AtimeClass.UNAVAILABLE, "atime-overlay")),
        (96, os.ST_RELATIME, (AtimeClass.COALESCED, None)),
        (96, READ_ONLY, (AtimeClass.UNAVAILABLE, "atime-sources-disagree")),
    ],
)
def test_a_mount_is_classed_from_its_own_entry(
    mount_id: int, flags: int, expected: tuple[object, object]
) -> None:
    """The per-mount options and ``statvfs`` must agree."""
    found = atime_mounts.classify_sources(mount_id, TABLE, flags)

    assert found == expected, "class"


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        (b"36 1 8:1 /\n", UNREADABLE),
        (b"36 1 8:1 / /srv rw -  overlay rw\n", UNREADABLE),
        (b"36 1 8:1 / /srv rw - over\x00lay overlay rw\n", UNREADABLE),
        (b"36 1 8:1 / /srv rw,\x00 - ext4 /dev/sda1 rw\n", UNREADABLE),
        (b"36 1 8:1 / /srv rw - ext4 /dev/sda1 rw,no\x00atime\n", UNREADABLE),
        (b"36 1 8:1 / /srv rw - over\\154ay overlay rw\n", UNREADABLE),
        (
            TABLE + TABLE,
            (AtimeClass.UNAVAILABLE, PreservationReason.ATIME_MOUNT_UNMATCHED),
        ),
    ],
    ids=[
        "short-entry",
        "no-type",
        "nul-type",
        "nul-options",
        "nul-super",
        "stray-escape",
        "two-entries",
    ],
)
def test_an_entry_that_cannot_be_used(
    table: bytes, expected: tuple[object, object]
) -> None:
    """A truncated entry, or two with one ID, class nothing."""
    assert atime_mounts.classify_sources(36, table, 0) == expected, "class"


@pytest.mark.parametrize("mount_class", list(AtimeClass))
def test_only_a_working_class_leaves_candidates(mount_class: AtimeClass) -> None:
    """``disabled`` and ``unavailable`` preserve; the other two do not."""
    working = mount_class in {AtimeClass.STRICT, AtimeClass.COALESCED}

    assert atime_mounts.preserves(mount_class) is not working, mount_class


def test_the_lookup_of_a_real_directory_succeeds(tmp_path: Path) -> None:
    """Only that: sources read, matched, and agreed. Witnesses check classes."""
    failed = {
        PreservationReason.ATIME_UNREADABLE,
        PreservationReason.ATIME_MOUNT_UNMATCHED,
        PreservationReason.ATIME_SOURCES_DISAGREE,
    }

    found = atime_mounts.MountClassifier().classify(tmp_path)

    assert found.reason not in failed, f"classed {found}"


def _open_descriptors() -> int:
    """Count this process's open descriptors.

    Returns
    -------
    int
        How many there are, the listing's own among them.
    """
    return len(os.listdir("/proc/self/fd"))  # ruff: ignore[os-listdir] - the count includes the listing's own descriptor both times.


def _sources(
    path: Path, source: str, content: bytes | None
) -> atime_mounts.MountSources:
    """Give live sources with one replaced by a crafted file, or by none.

    ``fdinfo`` is a directory, so it answers for whatever descriptor is opened.

    Returns
    -------
    atime_mounts.MountSources
        The sources to classify with.
    """
    crafted = path / "source"
    if source == "MOUNTINFO":
        if content is not None:
            crafted.write_bytes(content)
        return atime_mounts.MountSources(table=crafted.read_bytes)
    if content is not None:
        crafted.mkdir()
        for descriptor in range(1024):
            (crafted / str(descriptor)).write_bytes(content)
    return atime_mounts.MountSources(
        mount_id=functools.partial(atime_mounts.mount_id, fdinfo=crafted)
    )


def _assert_unreadable_and_closed(
    directory: Path, sources: atime_mounts.MountSources
) -> None:
    """Require the class of an unreadable source, with nothing left open."""
    before = _open_descriptors()

    found = atime_mounts.MountClassifier(sources).classify(directory)

    assert found == UNREADABLE, f"classed {found}"
    assert _open_descriptors() == before, "a descriptor was left open"


@pytest.mark.parametrize(
    ("source", "content"),
    [
        ("FDINFO", None),
        ("FDINFO", b"pos:\t0\n"),
        ("FDINFO", b"mnt_id:\tmany\n"),
        ("FDINFO", b"mnt_id:\t36\nmnt_id:\t37\n"),
        ("FDINFO", b"ino:\tmnt_id:\t36\n"),
        ("FDINFO", b"mnt_id:\t36 37\n"),
        ("MOUNTINFO", None),
        ("MOUNTINFO", b"\xff\n"),
    ],
    ids=[
        "no-fdinfo",
        "no-mount-id",
        "wordy-id",
        "two-ids",
        "id-within-a-line",
        "two-values",
        "no-mountinfo",
        "not-utf-8",
    ],
)
def test_a_source_that_cannot_be_read_is_unavailable(
    source: str,
    content: bytes | None,
    tmp_path: Path,
) -> None:
    """No failure escapes, and the descriptor is closed."""
    directory = tmp_path / "fingerprint"
    directory.mkdir()
    _assert_unreadable_and_closed(directory, _sources(tmp_path, source, content))


@pytest.mark.parametrize(
    ("source", "content"), [("FDINFO", b"mnt_id:\t36\n"), ("MOUNTINFO", TABLE)]
)
def test_a_crafted_source_that_can_be_read_is_not_unreadable(
    source: str, content: bytes, tmp_path: Path
) -> None:
    """The control for the cases above: only the content makes them fail."""
    sources = _sources(tmp_path, source, content)

    found = atime_mounts.MountClassifier(sources).classify(tmp_path)

    assert found.reason is not PreservationReason.ATIME_UNREADABLE, f"classed {found}"


def test_a_refused_statvfs_is_unavailable(tmp_path: Path) -> None:
    """The flags are a source like the other two."""

    def refuse(descriptor: int) -> typ.NoReturn:
        """Fail as the call would.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(descriptor)

    _assert_unreadable_and_closed(tmp_path, atime_mounts.MountSources(flags=refuse))


@pytest.mark.parametrize("kind", ["absent", "file", "link"])
def test_what_is_not_a_directory_is_unavailable(kind: str, tmp_path: Path) -> None:
    """A link is not followed."""
    path = tmp_path / "fingerprint"
    match kind:
        case "file":
            path.touch()
        case "link":
            path.symlink_to(tmp_path, target_is_directory=True)

    assert atime_mounts.MountClassifier().classify(path) == UNREADABLE, kind


def test_a_mount_is_looked_up_once(tmp_path: Path) -> None:
    """A second directory on the same mount does not read the table again."""
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
    reads: list[bytes] = []

    def table() -> bytes:
        """Read the live table once, then fail.

        Returns
        -------
        bytes
            The table, on the first call.

        Raises
        ------
        OSError
            On every later call.
        """
        if reads:
            raise OSError
        reads.append(atime_mounts.MOUNTINFO.read_bytes())
        return reads[0]

    sources = atime_mounts.MountSources(table=table)
    classifier = atime_mounts.MountClassifier(sources)
    first = classifier.classify(tmp_path / "one")

    assert classifier.classify(tmp_path / "two") == first, "looked up again"
    later = atime_mounts.MountClassifier(sources).classify(tmp_path / "two")
    assert later == UNREADABLE, "an answer outlived its classifier"


@dataclasses.dataclass(slots=True)
class _Mount:
    """A scripted mount with ID 36, which a test may change between lookups."""

    table: bytes
    flags: int = os.ST_RELATIME
    device: int = 1
    ids: cabc.Iterator[int] = dataclasses.field(
        default_factory=lambda: itertools.repeat(36)
    )

    def classifier(self) -> atime_mounts.MountClassifier:
        """Make a classifier that asks this mount.

        Returns
        -------
        atime_mounts.MountClassifier
            One with nothing looked up.
        """
        return atime_mounts.MountClassifier(
            atime_mounts.MountSources(
                table=lambda: self.table,
                mount_id=lambda _: next(self.ids),
                flags=lambda _: self.flags,
                device=lambda _: self.device,
            )
        )


def _line(number: int, point: bytes) -> bytes:
    """Write one ``relatime`` entry as the kernel would.

    Returns
    -------
    bytes
        The line, with its newline.
    """
    return b"%d 1 8:1 / %b rw,relatime - ext4 /dev/sda1 rw\n" % (number, point)


def test_two_mounts_alike_but_for_their_id_are_classed_apart(tmp_path: Path) -> None:
    """One device and one set of flags do not give two mounts one class."""
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
    merged = b"37 1 8:1 / /merged rw,relatime - overlay overlay rw\n"
    mount = _Mount(_line(36, b"/srv") + merged, ids=iter([36, 37]))
    classifier = mount.classifier()

    first = classifier.classify(tmp_path / "one")
    assert first == (AtimeClass.COALESCED, None), "the first mount's class"
    assert classifier.classify(tmp_path / "two") == (
        AtimeClass.UNAVAILABLE,
        "atime-overlay",
    ), "one mount was given another's class"


@pytest.mark.parametrize(
    "change",
    [
        (b"rw,noatime - ext4", os.ST_NOATIME, 1, DISABLED),
        (
            b"rw,relatime - overlay",
            os.ST_RELATIME,
            2,
            (AtimeClass.UNAVAILABLE, "atime-overlay"),
        ),
    ],
    ids=["remounted", "id-reused"],
)
def test_a_changed_mount_is_looked_up_again(
    change: tuple[bytes, int, int, tuple[object, object]],
    tmp_path: Path,
) -> None:
    """A remount changes the flags; an ID given to a new mount, the device."""
    mount = _Mount(_line(36, b"/srv"))
    classifier = mount.classifier()
    assert classifier.classify(tmp_path) == (AtimeClass.COALESCED, None), "before"
    options, flags, device, expected = change
    mount.table = b"36 1 8:1 / /srv %b /dev/sda1 rw\n" % options
    mount.flags, mount.device = flags, device

    assert classifier.classify(tmp_path) == expected, "a stale class"


@pytest.mark.parametrize(
    "table",
    [
        _line(36, "/srv/a\u00a0b".encode()),
        _line(36, "/srv/a\u2028b".encode()),
        _line(36, b"/srv") + _line(37, "/x\u202836".encode()),
        _line(36, b"/srv") + _line(37, b"/x\xff"),
    ],
    ids=["no-break-space", "line-separator", "forged-entry", "not-utf-8"],
)
def test_an_odd_mount_path_changes_no_class(table: bytes, tmp_path: Path) -> None:
    """The kernel escapes few bytes; the rest of a path is only its name."""
    found = _Mount(table).classifier().classify(tmp_path)

    assert found == (AtimeClass.COALESCED, None), f"classed {found}"


@pytest.mark.parametrize(
    "table",
    [b"", _line(36, b"/srv")[:-20], _line(36, b"/srv")[:-1]],
    ids=["empty", "cut-mid-line", "no-newline"],
)
def test_a_table_that_is_not_whole_is_unreadable(table: bytes, tmp_path: Path) -> None:
    """A torn read says nothing about any mount."""
    assert _Mount(table).classifier().classify(tmp_path) == UNREADABLE, "class"
