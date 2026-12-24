"""Witness access times on mounted ext4, XFS and btrfs images.

Skipped everywhere but the ``mount-witness`` job; see ``mount_images``.
"""

from pathlib import Path

import mount_images
import pytest

pytestmark = pytest.mark.timeout(600)


def _mount_options(point: Path) -> list[str]:
    """Read the per-mount options of a mount point.

    Returns
    -------
    list[str]
        Field 6 of its ``mountinfo`` entry.
    """
    entries = Path("/proc/self/mountinfo").read_text("utf-8").splitlines()
    fields = (line.split() for line in entries)
    return next(f[5] for f in fields if f[4] == str(point)).split(",")


@pytest.mark.parametrize("option", mount_images.OPTIONS)
@pytest.mark.parametrize("filesystem", mount_images.FILESYSTEMS)
def test_image_mounts_with_its_option(filesystem: str, option: str) -> None:
    """Each filesystem and option can be made, mounted and written."""
    with mount_images.image(filesystem, option) as point:
        (point / "written").write_text("x", "utf-8")

        options = _mount_options(point)

    assert ("noatime" in options) == (option == "noatime"), options
    assert ("relatime" in options) == (option == "relatime"), options
