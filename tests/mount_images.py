"""Loop-mounted filesystem images for the mount witnesses.

Mounting needs root, so it happens only on a GitHub-hosted runner, only when
``RUST_CLEANUP_MOUNT_WITNESS`` is set, and only below ``build/``. Making an
image needs no privilege; ``sudo`` is used to mount, to unmount, and to hand the
mounted root to the runner user.
"""

import contextlib
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs mkfs, mount and umount without a shell.
import tempfile
import typing as typ
from pathlib import Path

import pytest

if typ.TYPE_CHECKING:
    import collections.abc as cabc

ROOT = Path(__file__).parents[1]
WORK = ROOT / "build/mount-witness"
MODE_VARIABLE = "RUST_CLEANUP_MOUNT_WITNESS"
FILESYSTEMS = ("ext4", "xfs", "btrfs")
OPTIONS = ("strictatime", "relatime", "noatime")
# Sparse, and above the smallest size mkfs.xfs accepts.
_IMAGE_BYTES = 512 * 1024 * 1024


def _run(*command: str) -> None:
    """Run one fixed command and fail with its output.

    Raises
    ------
    RuntimeError
        If the command fails.
    """
    done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed commands, no shell.
        list(command), capture_output=True, check=False, text=True, timeout=120
    )
    if done.returncode:
        msg = f"{command}: {done.stdout}{done.stderr}"
        raise RuntimeError(msg)


def require() -> None:
    """Skip unless this is a hosted runner that was asked to mount.

    With the variable set to ``required``, fail instead: a job must not pass
    with every case skipped.
    """
    mode = os.environ.get(MODE_VARIABLE)
    if not mode:
        pytest.skip(f"set {MODE_VARIABLE}=1 to mount images")
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        reason = "images are only mounted on a GitHub-hosted runner"
        if mode == "required":
            pytest.fail(reason)
        pytest.skip(reason)


@contextlib.contextmanager
def _mounted(*arguments: str, point: Path) -> cabc.Generator[Path]:
    """Mount on ``point``, hand it to this user, and always unmount.

    Yields
    ------
    Path
        The mount point.
    """
    point.mkdir()
    _run("sudo", "-n", "mount", *arguments, str(point))
    try:
        _run("sudo", "-n", "chown", f"{os.getuid()}:{os.getgid()}", str(point))
        yield point
    finally:
        _run("sudo", "-n", "umount", str(point))


@contextlib.contextmanager
def image(filesystem: str, option: str) -> cabc.Generator[Path]:
    """Lend a fresh filesystem mounted with ``option``.

    Yields
    ------
    Path
        The mount point; image and directory are removed when the case passes.
    """
    require()
    WORK.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix=f"{filesystem}-{option}-", dir=WORK))
    backing = directory / "image"
    with backing.open("wb") as stream:
        stream.truncate(_IMAGE_BYTES)
    _run(f"mkfs.{filesystem}", str(backing))
    arguments = ("-o", f"loop,{option}", str(backing))
    # A failing case keeps its image: deliberately no ``finally``.
    with _mounted(*arguments, point=directory / "mnt") as point:
        yield point
    shutil.rmtree(directory)


@contextlib.contextmanager
def bind(source: Path, option: str) -> cabc.Generator[Path]:
    """Lend a bind mount of ``source`` with its own access-time option.

    Yields
    ------
    Path
        The bind mount point, beside the source's.
    """
    point = source.with_name(f"bind-{option}")
    with _mounted("--bind", str(source), point=point):
        _run("sudo", "-n", "mount", "-o", f"remount,bind,{option}", str(point))
        yield point
    point.rmdir()


def subvolume(mount: Path) -> Path:
    """Create a btrfs subvolume, which has a device number of its own.

    Returns
    -------
    Path
        The subvolume's directory.
    """
    path = mount / "subvolume"
    _run("btrfs", "subvolume", "create", str(path))
    return path
