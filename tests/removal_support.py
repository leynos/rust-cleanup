"""Build a two-profile target and stop its removal at a chosen step."""

import contextlib
import dataclasses
import os
import shutil
import stat
import typing as typ
from os import open as _real_open
from pathlib import Path

from rust_cleanup import CleanupError
from rust_cleanup.bounded_reads import unheeded
from rust_cleanup.filesystem import path_identity
from rust_cleanup.holding import HOLDING_PREFIX, MARKER_NAME, is_holding
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.leftovers import LeftoverRequest
from rust_cleanup.removal import delete_directory, delete_leftover

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import pytest

    from rust_cleanup.reclaim import MountCheck

IDENTITY_FILES = ("CACHEDIR.TAG", ".rustc_info.json")
TOP_LEVEL = ("debug", "doc", "release", "x86_64-unknown-linux-gnu")
_FILES = (
    "debug/.fingerprint/a-1/lib-a",
    "debug/build/a-1/out/gen.rs",
    "debug/build/pkg/2/fingerprint/run",
    "doc/index.html",
    "release/deps/liba.rlib",
    "debug/incremental/a-1/session.bin",
    "debug/build/deps/1/out/gen.rs",
    "x86_64-unknown-linux-gnu/debug/incremental/a-1/session.bin",
    "x86_64-unknown-linux-gnu/debug/deps/liba.rlib",
    "x86_64-unknown-linux-gnu/debug/.fingerprint/a-1/lib-a",
    *IDENTITY_FILES,
)
_STEPS = ("mkdir", "open", "rename", "fsync", "unlink", "rmdir")


class Killed(BaseException):
    """The process stopped here; nothing after it runs."""


def make_target(root: Path) -> Path:
    """Create a target with host, release, documentation and triple output.

    Returns
    -------
    Path
        The target directory.
    """
    target = root / "project" / "target"
    for name in _FILES:
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, encoding="utf-8")
    return target


def contents(directory: Path) -> set[str]:
    """Return every file below ``directory``, relative to it.

    Returns
    -------
    set[str]
        Relative POSIX paths.
    """
    return {
        path.relative_to(directory).as_posix()
        for path in directory.rglob("*")
        if path.is_file()
    }


def held(target: Path) -> list[Path]:
    """Return the entries of ``target`` carrying the reserved prefix.

    Returns
    -------
    list[Path]
        The entries.
    """
    return sorted(target.glob(f"{HOLDING_PREFIX}*"))


def unrecognized_holdings(target: Path) -> list[Path]:
    """Return the holding directories with content that nothing would recognize.

    A stop while one is being made or removed can leave it without a complete
    marker, but then it holds nothing else.

    Returns
    -------
    list[pathlib.Path]
        Those with content and no complete marker.
    """
    return [
        holding
        for holding in held(target)
        if not is_holding(holding, unheeded)
        and {path.name for path in holding.iterdir()} - {MARKER_NAME}
    ]


def assert_whole_or_absent(target: Path, before: set[str]) -> None:
    """Fail when a visible entry is partial or unidentified output remains.

    Raises
    ------
    AssertionError
        If either is found.
    """
    if not target.exists():
        return
    visible = [name for name in TOP_LEVEL if (target / name).exists()]
    now = contents(target)
    for name in visible:
        wanted = {path for path in before if path.startswith(f"{name}/")}
        if not wanted <= now:
            message = f"{name} is visible but partial"
            raise AssertionError(message)
    if visible and not set(IDENTITY_FILES) <= now:
        message = "output remains without its identity"
        raise AssertionError(message)


@dataclasses.dataclass(slots=True)
class Fault:
    """Count filesystem mutations and raise at chosen ones.

    Attributes
    ----------
    error : BaseException
        Raised at each chosen call.
    at : frozenset[int]
        One-based numbers of the chosen calls.
    steps : tuple[str, ...]
        ``os`` functions that are counted.
    calls : int
        Calls counted so far.
    """

    error: BaseException
    at: frozenset[int] = frozenset()
    steps: tuple[str, ...] = _STEPS
    calls: int = 0

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Wrap each counted ``os`` function."""
        for name in self.steps:
            monkeypatch.setattr(os, name, self._wrap(getattr(os, name)))

    def _wrap(self, real: cabc.Callable[..., object]) -> cabc.Callable[..., object]:
        """Return ``real`` counted.

        Returns
        -------
        cabc.Callable[..., object]
            The wrapper.
        """

        def call(*args: object, **kwargs: object) -> object:
            # Only an ``open`` that creates needs space on a full disk.
            """Count one call and raise when it is a chosen one.

            Returns
            -------
            object
                Whatever ``real`` returns.
            """
            if real is _real_open and not typ.cast("int", args[1]) & os.O_CREAT:
                return real(*args, **kwargs)
            self.calls += 1
            if self.calls in self.at:
                raise self.error
            return real(*args, **kwargs)

        return call


def stop_at(target: Path, monkeypatch: pytest.MonkeyPatch, fault: Fault) -> None:
    """Remove ``target`` until ``fault`` stops it.

    Raises
    ------
    AssertionError
        If the removal never reached the requested stop.
    """
    with monkeypatch.context() as patch:
        fault.install(patch)
        with contextlib.suppress(Killed, CleanupError):
            delete_directory(target)
    if fault.calls < max(fault.at):
        message = f"the stop was never reached: {fault.calls} calls"
        raise AssertionError(message)


def opened(descriptor: int) -> Path:
    """Name what a descriptor is open on.

    Returns
    -------
    Path
        Its path.
    """
    return Path(f"/proc/self/fd/{descriptor}").readlink()


def record_order(
    target: Path, monkeypatch: pytest.MonkeyPatch
) -> list[tuple[str, Path]]:
    """Log the moves, directory syncs, unlinks and removals inside ``target``.

    A sweep also writes its own state elsewhere, which differs between
    machines, so nothing outside the target is logged. A move is logged with
    its destination.

    Returns
    -------
    list[tuple[str, Path]]
        ``(step, path)`` in the order they happen.
    """
    log: list[tuple[str, Path]] = []
    rename, fsync, unlink, rmtree = os.rename, os.fsync, os.unlink, shutil.rmtree

    def note(step: str, path: Path) -> None:
        """Log one step when it is inside the target."""
        if path.is_relative_to(target):
            log.append((step, path))

    def move(source: Path, destination: Path) -> None:
        """Log a rename."""
        rename(source, destination)
        note("move", Path(destination))

    def sync(descriptor: int) -> None:
        """Log a directory sync."""
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            note("sync", opened(descriptor))
        fsync(descriptor)

    def remove(path: str, *, dir_fd: int | None = None) -> None:
        """Log an unlink."""
        note("delete", Path(path) if dir_fd is None else opened(dir_fd) / path)
        unlink(path, dir_fd=dir_fd)

    def remove_tree(path: Path) -> None:
        """Log a recursive removal."""
        note("delete", path)
        rmtree(path)

    monkeypatch.setattr(os, "rename", move)
    monkeypatch.setattr(os, "fsync", sync)
    monkeypatch.setattr(os, "unlink", remove)
    monkeypatch.setattr(shutil, "rmtree", remove_tree)
    return log


def stop_after_two_moves(target: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Leave a holding directory as a killed removal would.

    Returns
    -------
    Path
        The holding directory.
    """
    stop_at(target, monkeypatch, Fault(Killed(), frozenset({3}), steps=("rename",)))
    (holding,) = held(target)
    return holding


def leftover_request(
    root: Path, holding: Path, mount_check: MountCheck = lambda _path: None
) -> LeftoverRequest:
    """Ask for one holding directory with every other safeguard open.

    Returns
    -------
    LeftoverRequest
        The request.
    """
    return LeftoverRequest(
        holdings=(holding,),
        roots=(root,),
        dry_run=False,
        lease_guard=LeaseRegistry(),
        path_identity=path_identity,
        mount_check=mount_check,
        receipts=None,
        sweep_id="test",
        delete=delete_leftover,
    )
