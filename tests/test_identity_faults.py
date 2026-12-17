"""Contracts for the identity adapter's fail-closed branches.

``directory_identity`` must never invent an identity. A missing libc, a libc
without the binding, an unusable filesystem query, and an unreadable path all
return ``None`` rather than a value the provenance store could trust. These
contracts script the binding and the filesystem probe, so the fail-closed
behaviour is pinned without depending on a particular kernel or filesystem.
"""

import typing as typ

from rust_cleanup import provenance_identity
from rust_cleanup.provenance_identity import EXT4_SUPER_MAGIC, directory_identity

if typ.TYPE_CHECKING:
    from pathlib import Path

    import pytest


def _directory(tmp_path: Path) -> Path:
    """Create and return one directory the adapter will inspect.

    Returns
    -------
    Path
        The created directory.
    """
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    return candidate


def test_an_absent_library_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A platform without libc supplies no identity."""
    monkeypatch.setattr(provenance_identity, "_CACHE", [None])

    assert directory_identity(_directory(tmp_path)) is None, (
        "an absent library supplied an identity"
    )


def test_a_missing_symbol_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    """A libc without the binding is treated as an absent platform."""
    monkeypatch.setattr(
        provenance_identity.ctypes.util, "find_library", lambda _name: "libc.so.6"
    )

    class Missing:
        """A library object missing the required symbols."""

        def __getattr__(self, name: str) -> object:
            """Report any attribute as absent.

            Raises
            ------
            AttributeError
                Always.
            """
            raise AttributeError(name)

    monkeypatch.setattr(
        provenance_identity.ctypes, "CDLL", lambda *_args, **_kwargs: Missing()
    )

    assert provenance_identity._load() is None, (
        "a libc without the binding resolved as usable"
    )


def test_a_refused_statfs_supplies_no_filesystem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A statfs that raises leaves the filesystem unknown."""
    monkeypatch.setattr(provenance_identity, "_filesystem_type", lambda _path: None)

    assert directory_identity(_directory(tmp_path)) is None, (
        "an unreadable filesystem type supplied an identity"
    )


def test_an_unreadable_directory_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A path that cannot be stat-ed supplies no identity."""
    monkeypatch.setattr(
        provenance_identity, "_filesystem_type", lambda _path: EXT4_SUPER_MAGIC
    )

    assert directory_identity(tmp_path / "absent") is None, (
        "an unreadable directory supplied an identity"
    )


def test_a_non_ext_family_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A filesystem that is not the ext family supplies no identity."""
    monkeypatch.setattr(provenance_identity, "_filesystem_type", lambda _path: 0x1234)

    assert directory_identity(_directory(tmp_path)) is None, (
        "a non-ext filesystem supplied an ext identity"
    )


def test_the_ext_magic_is_the_documented_value() -> None:
    """The accepted filesystem magic is ext2, ext3, and ext4's shared value."""
    assert EXT4_SUPER_MAGIC == 0xEF53, "the ext magic changed"
