"""Check the production mount classifier of design §11.7.

Crafted ``mountinfo`` and ``fdinfo`` files stand for mounts that a test cannot
make; ``test_mount_witness`` classes real ones.
"""

import os
import typing as typ

import pytest

from rust_cleanup import atime_mounts
from rust_cleanup.artefact_vocabulary import AtimeClass, PreservationReason

if typ.TYPE_CHECKING:
    from pathlib import Path

# A noatime bind of a filesystem mounted relatime: field 6 is per mount, the
# trailing options belong to the superblock.
TABLE = (
    "36 1 8:1 / /srv rw,relatime shared:1 - ext4 /dev/sda1 rw\n"
    "90 36 8:1 /x /mnt rw,noatime - ext4 /dev/sda1 rw,relatime\n"
    "91 36 8:2 / /strict rw - xfs /dev/sdb rw\n"
)
UNREADABLE = (AtimeClass.UNAVAILABLE, PreservationReason.ATIME_UNREADABLE)


@pytest.mark.parametrize(
    ("mount_id", "flags", "expected"),
    [
        (36, os.ST_RELATIME, (AtimeClass.COALESCED, None)),
        (
            90,
            os.ST_NOATIME,
            (AtimeClass.DISABLED, PreservationReason.ATIME_DISABLED),
        ),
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
        ("36 1 8:1 /\n", UNREADABLE),
        (
            TABLE + TABLE,
            (AtimeClass.UNAVAILABLE, PreservationReason.ATIME_MOUNT_UNMATCHED),
        ),
    ],
    ids=["short-entry", "two-entries"],
)
def test_an_entry_that_cannot_be_used(
    table: str, expected: tuple[object, object]
) -> None:
    """A truncated entry, or two with one ID, class nothing."""
    assert atime_mounts.classify_sources(36, table, 0) == expected, "class"


@pytest.mark.parametrize("mount_class", list(AtimeClass))
def test_only_a_working_class_leaves_candidates(mount_class: AtimeClass) -> None:
    """``disabled`` and ``unavailable`` preserve; the other two do not."""
    working = mount_class in {AtimeClass.STRICT, AtimeClass.COALESCED}

    assert atime_mounts.preserves(mount_class) is not working, mount_class


def test_a_real_directory_is_classed_from_both_sources(tmp_path: Path) -> None:
    """Whatever this mount is, its class is the one its flags give."""
    flags = os.statvfs(tmp_path).f_flag
    expected = AtimeClass.STRICT
    if flags & os.ST_RELATIME:
        expected = AtimeClass.COALESCED
    if flags & os.ST_NOATIME:
        expected = AtimeClass.DISABLED

    found = atime_mounts.MountClassifier().classify(tmp_path)

    assert found.atime_class == expected, f"classed {found}"


def _open_descriptors() -> int:
    """Count this process's open descriptors.

    Returns
    -------
    int
        How many there are, the listing's own among them.
    """
    return len(os.listdir("/proc/self/fd"))  # ruff: ignore[os-listdir] - the count includes the listing's own descriptor both times.


def _replace_source(
    patch: pytest.MonkeyPatch, path: Path, source: str, content: bytes | None
) -> None:
    """Point the classifier at a crafted source, or at none.

    ``fdinfo`` is a directory, so it answers for whatever descriptor is opened.
    """
    crafted = path / "source"
    if content is not None and source == "FDINFO":
        crafted.mkdir()
        for descriptor in range(1024):
            (crafted / str(descriptor)).write_bytes(content)
    elif content is not None:
        crafted.write_bytes(content)
    patch.setattr(atime_mounts, source, crafted)


def _assert_unreadable_and_closed(directory: Path) -> None:
    """Require the class of an unreadable source, with nothing left open."""
    before = _open_descriptors()

    found = atime_mounts.MountClassifier().classify(directory)

    assert found == UNREADABLE, f"classed {found}"
    assert _open_descriptors() == before, "a descriptor was left open"


@pytest.mark.parametrize(
    ("source", "content"),
    [
        ("FDINFO", None),
        ("FDINFO", b"pos:\t0\n"),
        ("FDINFO", b"mnt_id:\tmany\n"),
        ("MOUNTINFO", None),
        ("MOUNTINFO", b"\xff\n"),
    ],
    ids=["no-fdinfo", "no-mount-id", "wordy-id", "no-mountinfo", "not-utf-8"],
)
def test_a_source_that_cannot_be_read_is_unavailable(
    source: str,
    content: bytes | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No failure escapes, and the descriptor is closed."""
    directory = tmp_path / "fingerprint"
    directory.mkdir()
    _replace_source(monkeypatch, tmp_path, source, content)

    _assert_unreadable_and_closed(directory)


def test_a_refused_statvfs_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The flags are a source like the other two."""

    def refuse(descriptor: int) -> typ.NoReturn:
        """Fail as the call would.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(descriptor)

    monkeypatch.setattr(os, "fstatvfs", refuse)

    _assert_unreadable_and_closed(tmp_path)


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


def test_a_mount_is_looked_up_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second directory on the same mount reads neither source again."""
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
    classifier = atime_mounts.MountClassifier()
    first = classifier.classify(tmp_path / "one")
    monkeypatch.setattr(atime_mounts, "MOUNTINFO", tmp_path / "absent")

    assert classifier.classify(tmp_path / "two") == first, "looked up again"
    assert atime_mounts.MountClassifier().classify(tmp_path / "two") == UNREADABLE, (
        "an answer outlived its classifier"
    )
