"""Contracts for the ext4 generation-bearing directory identity.

A provenance record must never authorize deleting a replacement directory, and
an inode number alone cannot distinguish a replacement because ext4 reuses
inode numbers. These contracts pin the adapter that supplies the missing fact:
the inode's generation, read through the kernel rather than guessed.

The whole suite is skipped where the platform cannot answer, because inventing
an identity would be the one thing the adapter must never do.
"""

import sys
from pathlib import Path
from unittest import mock

import pytest
from ext4_support import ext4_or_skip, requires_ext4

from rust_cleanup import provenance_identity
from rust_cleanup.provenance_identity import (
    EXT4_HANDLE_BYTES,
    EXT4_HANDLE_TYPE,
    EXT4_SUPER_MAGIC,
    DirectoryIdentity,
    directory_identity,
)


@requires_ext4
def test_a_directory_on_ext4_has_a_generation(tmp_path: Path) -> None:
    """A real directory yields an identity with the documented handle shape."""
    ext4_or_skip(tmp_path)
    (tmp_path / "candidate").mkdir()

    identity = directory_identity(tmp_path / "candidate")

    assert identity is not None, "an ext4 directory supplied no identity"
    assert isinstance(identity, DirectoryIdentity), "the identity has the wrong shape"
    assert identity.handle_type == EXT4_HANDLE_TYPE, (
        "an unsupported handle type was accepted"
    )
    assert identity.inode > 0, "the inode was not decoded"


@requires_ext4
def test_two_directories_have_distinct_identities(tmp_path: Path) -> None:
    """The identity distinguishes sibling directories."""
    ext4_or_skip(tmp_path)
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()

    first = directory_identity(tmp_path / "one")
    second = directory_identity(tmp_path / "two")

    assert first is not None, "one directory had no identity"
    assert second is not None, "the other directory had no identity"
    assert first.inode != second.inode, "two directories shared an inode"


@requires_ext4
def test_a_recreated_directory_gets_a_different_generation(tmp_path: Path) -> None:
    """Replacing a directory changes its generation, which is the whole point.

    The inode number can be reused, so comparing inodes alone would accept a
    replacement. The generation is the fact that catches it. If the filesystem
    happens not to reuse the inode, the inode number already differs, and the
    contract still holds; the test records which case occurred.
    """
    ext4_or_skip(tmp_path)
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    original = directory_identity(candidate)
    assert original is not None, "the fixture directory had no identity"

    candidate.rmdir()
    candidate.mkdir()
    replacement = directory_identity(candidate)

    assert replacement is not None, "the replacement had no identity"
    assert replacement != original, (
        "a recreated directory was reported as the original identity"
    )


@requires_ext4
def test_a_symlink_is_refused(tmp_path: Path) -> None:
    """A link would otherwise supply the identity of whatever it names."""
    ext4_or_skip(tmp_path)
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)

    assert directory_identity(link) is None, "a symbolic link supplied an identity"


@requires_ext4
def test_a_regular_file_is_refused(tmp_path: Path) -> None:
    """Only directories are recorded, so the directory check is exercised."""
    ext4_or_skip(tmp_path)
    regular = tmp_path / "file"
    regular.write_text("x", encoding="utf-8")

    assert directory_identity(regular) is None, "a regular file supplied an identity"


def test_a_missing_path_is_refused(tmp_path: Path) -> None:
    """An absent path supplies nothing."""
    assert directory_identity(tmp_path / "absent") is None, (
        "a missing directory supplied an identity"
    )


def _non_ext4_mount() -> Path | None:
    """Return a mounted directory whose filesystem is not ext4.

    The mount table is read rather than hard-coding a path, because no
    particular pseudo-filesystem is guaranteed to exist in every test sandbox.

    Returns
    -------
    Path | None
        The first accessible non-ext4 mount point, or ``None`` when the host
        has none.
    """
    try:
        lines = Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in lines:
        fields = line.split()
        if len(fields) < 5:
            continue
        candidate = Path(fields[4].replace("\\040", " "))
        if not candidate.is_dir():
            continue
        if provenance_identity._filesystem_type(candidate) != EXT4_SUPER_MAGIC:
            return candidate
    return None


def test_an_unsupported_filesystem_is_refused() -> None:
    """A non-ext4 filesystem is refused rather than read with ext4 semantics."""
    unsupported = _non_ext4_mount()
    if unsupported is None:
        pytest.skip("the host has no non-ext4 mount to test against")

    assert directory_identity(unsupported) is None, (
        f"a non-ext4 directory supplied an ext4 identity: {unsupported}"
    )


def test_the_handle_constants_match_ext4() -> None:
    """The accepted filesystem and handle shape are the documented ones."""
    assert EXT4_SUPER_MAGIC == 0xEF53, "the ext4 magic changed"
    assert EXT4_HANDLE_TYPE == 1, "the generation-bearing handle type changed"
    assert EXT4_HANDLE_BYTES == 8, "the ext4 handle size changed"


def test_the_handle_bytes_decode_to_the_recorded_inode_and_generation(
    tmp_path: Path,
) -> None:
    """The adapter decodes the handle's own bytes, not an unrelated number.

    The bytes are supplied directly, so the contract holds without depending on
    which inode the filesystem happens to allocate or on a particular
    generation. An adapter that always reported ``generation=0`` would fail
    here even though the real-filesystem recreation test could not see it.
    """
    candidate = tmp_path / "target"
    candidate.mkdir()
    inode = 0x11223344
    generation = 0xDEADBEEF
    raw = inode.to_bytes(4, sys.byteorder) + generation.to_bytes(4, sys.byteorder)
    with (
        mock.patch.object(
            provenance_identity, "_filesystem_type", return_value=EXT4_SUPER_MAGIC
        ),
        mock.patch.object(
            provenance_identity,
            "_handle_bytes",
            return_value=(EXT4_HANDLE_TYPE, 1, raw),
        ),
    ):
        identity = directory_identity(candidate)

    assert identity is not None, "the controlled handle was refused"
    assert identity.inode == inode, f"the inode decoded wrongly: {identity.inode}"
    assert identity.generation == generation, (
        f"the generation decoded wrongly: {identity.generation}"
    )
