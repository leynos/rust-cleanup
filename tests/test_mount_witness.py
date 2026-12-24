"""Witness access times on mounted ext4, XFS and btrfs images.

Skipped everywhere but the ``mount-witness`` job; see ``mount_images``. Each
mount is classed as design §11.7 says, then Cargo runs on it and what it does
to fingerprint times is compared with the record.
"""

import typing as typ

import atime_support as atime
import cargo_witness_support as support
import mount_images
import pytest

if typ.TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.timeout(600)
CLASSES = {"strictatime": "strict", "relatime": "coalesced", "noatime": "disabled"}
OPTIONS = pytest.mark.parametrize("option", mount_images.OPTIONS)


def _witness(point: Path, option: str) -> None:
    """Class the mount and run the scenarios on it."""
    found, _ = atime.classify(point)
    assert found == CLASSES[option], f"{point.name}: classed {found}"
    for version in atime.RECORD["toolchains"]:
        atime.check_records(point, support.require(version), found)


@OPTIONS
@pytest.mark.parametrize("filesystem", mount_images.FILESYSTEMS)
def test_image(filesystem: str, option: str) -> None:
    """Each filesystem and option behaves as recorded for its class."""
    with mount_images.image(filesystem, option) as point:
        _witness(point, option)


@OPTIONS
def test_bind_mount_has_its_own_class(option: str) -> None:
    """A bind mount's options decide, not those of the filesystem under it."""
    with (
        mount_images.image("ext4", "relatime") as source,
        mount_images.bind(source, option) as point,
    ):
        _witness(point, option)


@OPTIONS
def test_btrfs_subvolume(option: str) -> None:
    """A subvolume's anonymous device does not hide its mount."""
    with mount_images.image("btrfs", option) as point:
        subvolume = mount_images.subvolume(point)
        assert subvolume.stat().st_dev != point.stat().st_dev, "same device"
        _witness(subvolume, option)
