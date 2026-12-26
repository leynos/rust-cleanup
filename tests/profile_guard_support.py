"""Profiles to guard, and ways to disturb an acquisition."""

import contextlib
import os
import typing as typ
from pathlib import Path, PurePosixPath

from cargo_witness_holding import lock_state

from rust_cleanup import atime_mounts
from rust_cleanup.profile_guard import profile_guard

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import pytest

    from rust_cleanup.profile_guard import HeldProfile

DEBUG = PurePosixPath("debug")
REQUIRED = (".cargo-build-lock", ".cargo-lock")
CONDITIONAL = ".cargo-artifact-lock"
EVERY_LOCK = (*REQUIRED, CONDITIONAL)


def make_profile(target: Path, locks: cabc.Iterable[str] = EVERY_LOCK) -> Path:
    """Make ``target/debug`` with the given lock files.

    The files hold a byte, so that truncating one shows.

    Returns
    -------
    Path
        The profile directory.
    """
    profile = target / "debug"
    profile.mkdir(parents=True)
    for name in locks:
        (profile / name).write_bytes(b"x")
    return profile


def tree(root: Path) -> dict[str, tuple[int, int, int, int]]:
    """Record every entry below ``root``.

    Returns
    -------
    dict[str, tuple[int, int, int, int]]
        Path to mode, inode, size, and modification time.
    """
    seen = {}
    for path in root.rglob("*"):
        status = path.lstat()
        seen[str(path.relative_to(root))] = (
            status.st_mode,
            status.st_ino,
            status.st_size,
            status.st_mtime_ns,
        )
    return seen


def states(profile: Path) -> dict[str, str]:
    """Say how each regular lock file of a profile is held.

    Returns
    -------
    dict[str, str]
        By name: ``free``, ``shared``, or ``exclusive``.
    """
    return {
        path.name: lock_state(path)
        for path in profile.glob(".cargo*lock")
        if path.is_file() and not path.is_symlink()
    }


def before_call[**Given, Gave](
    monkeypatch: pytest.MonkeyPatch,
    where: tuple[object, str],
    act: cabc.Callable[[tuple[object, ...]], object],
) -> None:
    """Run ``act`` on the arguments of every call of one function, first."""
    owner, name = where
    real: cabc.Callable[Given, Gave] = getattr(owner, name)

    def disturbed(*args: Given.args, **named: Given.kwargs) -> Gave:
        """Act, then call the function that was asked for.

        Returns
        -------
        Gave
            What it returns.
        """
        act(args)
        return real(*args, **named)

    monkeypatch.setattr(owner, name, disturbed)


def mounted_as(
    monkeypatch: pytest.MonkeyPatch, profile: Path, filesystem_type: str
) -> None:
    """Give a mount table that calls the profile's file system ``type``."""
    descriptor = os.open(profile, os.O_DIRECTORY)
    mount = atime_mounts.mount_id(descriptor)
    os.close(descriptor)
    table = profile.parents[1] / "mountinfo"
    table.write_text(
        f"{mount} 1 8:1 / /mnt rw,relatime - {filesystem_type} /dev/sda1 rw\n",
        "utf-8",
    )
    monkeypatch.setattr(atime_mounts, "MOUNTINFO", table)


@contextlib.contextmanager
def held_guard(
    target: Path, profile: PurePosixPath = DEBUG
) -> cabc.Generator[HeldProfile]:
    """Hold the guard of one profile.

    Yields
    ------
    HeldProfile
        The held profile.

    Raises
    ------
    RuntimeError
        If the guard cannot be had.
    """
    with profile_guard(target, profile) as outcome:
        if outcome.held is None:
            raise RuntimeError(outcome.reason)
        yield outcome.held


def moved_away(profile: Path) -> None:
    """Move a profile elsewhere, locks and all."""
    profile.rename(profile.parent / "elsewhere")
