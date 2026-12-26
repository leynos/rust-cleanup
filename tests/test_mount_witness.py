"""Witness access times on mounted ext4, XFS and btrfs images.

Skipped everywhere but the ``mount-witness`` job; see ``mount_images``. Each
mount is classed as design §11.7 says, then Cargo runs on it and what it does
to fingerprint times is compared with the record.
"""

import os
import typing as typ

import atime_support as atime
import cargo_witness_support as support
import mount_images
import pytest
import workload_baseline as baseline

from rust_cleanup import atime_mounts

if typ.TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.timeout(600)
CLASSES = {"strictatime": "strict", "relatime": "coalesced", "noatime": "disabled"}
OPTIONS = pytest.mark.parametrize("option", mount_images.OPTIONS)


def _witness(point: Path, option: str) -> None:
    """Class the mount and run the scenarios on it."""
    found, _ = atime_mounts.MountClassifier().classify(point)
    assert found == CLASSES[option], f"{point.name}: classed {found}"
    assert atime.RECORD["toolchains"], "no toolchain to run"
    for version in atime.RECORD["toolchains"]:
        atime.check_records(point, _toolchain(version), found)


def _toolchain(version: str) -> support.Toolchain:
    """Resolve a toolchain; a required mount run must not skip for want of one.

    Returns
    -------
    cargo_witness_support.Toolchain
        The installed toolchain.
    """
    if os.environ.get(mount_images.MODE_VARIABLE) != "required":
        return support.require(version)
    found = support.installed(version)
    if found is None:
        pytest.fail(f"toolchain {version} is missing")
    return found


@OPTIONS
@pytest.mark.parametrize("filesystem", mount_images.FILESYSTEMS)
def test_image(filesystem: str, option: str) -> None:
    """Each filesystem and option behaves as recorded for its class."""
    with mount_images.image(filesystem, option) as point:
        _witness(point, option)


@OPTIONS
def test_bind_mount_has_its_own_class(option: str) -> None:
    """A bind mount's options decide, not those of the filesystem under it."""
    under = "strictatime" if option == "relatime" else "relatime"
    with (
        mount_images.image("ext4", under) as source,
        mount_images.bind(source, option) as point,
    ):
        found = atime_mounts.MountClassifier().classify(source).atime_class
        assert found == CLASSES[under] != CLASSES[option], f"under it: {found}"
        _witness(point, option)


@OPTIONS
def test_btrfs_subvolume(option: str) -> None:
    """A subvolume's anonymous device does not hide its mount."""
    with mount_images.image("btrfs", option) as point:
        subvolume = mount_images.subvolume(point)
        assert subvolume.stat().st_dev != point.stat().st_dev, "same device"
        _witness(subvolume, option)


def test_baseline_context_on_a_btrfs_subvolume() -> None:
    """The baseline names the filesystem of a subvolume, by its mount ID."""
    with mount_images.image("btrfs", "relatime") as point:
        subvolume = mount_images.subvolume(point)
        assert subvolume.stat().st_dev != point.stat().st_dev, "same device"
        assert baseline.context(subvolume)["filesystem"] == "btrfs", "not named"
