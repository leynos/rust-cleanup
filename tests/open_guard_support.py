"""Note every file opened below a directory, and whether its time was spared.

A read renews a file's access time unless it is opened with ``O_NOATIME``. The
guard wraps ``os.open``, ``io.open`` and ``builtins.open``, so that a reader
cannot slip past it by the way it opens.

It watches this process only. What a child process opens, such as Git, is not
seen.
"""

import builtins
import io
import os
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import pytest


def _named(file: object, dir_fd: object) -> Path | None:
    """Return the path an open asks for, or ``None`` for a descriptor.

    A name relative to ``dir_fd`` is put below the directory it is open on.

    Returns
    -------
    Path | None
        The path asked for.
    """
    if not isinstance(file, str | bytes | Path):
        return None
    path = Path(os.fsdecode(file))
    if isinstance(dir_fd, int):
        path = Path(f"/proc/self/fd/{dir_fd}").readlink() / path
    # The file really opened: ``..`` and linked directories are followed.
    return path.resolve()


def _note(seen: dict[str, bool], below: Path, path: Path, *, unrenewed: bool) -> None:
    """Record one open of ``path``, if it lies below ``below``."""
    if path.is_relative_to(below):
        name = str(path.relative_to(below))
        seen[name] = seen.get(name, True) and unrenewed


def _noting(
    below: Path, opened: cabc.Callable[..., typ.Any], seen: dict[str, bool]
) -> cabc.Callable[..., typ.Any]:
    """Wrap one way of opening.

    Returns
    -------
    collections.abc.Callable[..., typ.Any]
        It records, by relative path, whether every open asked for
        ``O_NOATIME``; only ``os.open`` can.
    """

    def noting(file: object, *rest: typ.Any, **named: typ.Any) -> typ.Any:  # ruff: ignore[any-type] - passed through to the wrapped open.
        """Note the request, then open as asked.

        Returns
        -------
        typing.Any
            What the wrapped call returns.
        """
        path = _named(file, named.get("dir_fd"))
        if path is not None and path.is_file():
            flags = rest[0] if rest and isinstance(rest[0], int) else 0
            _note(seen, below, path, unrenewed=bool(flags & os.O_NOATIME))
        return opened(file, *rest, **named)

    return noting


def note_opens(monkeypatch: pytest.MonkeyPatch, below: Path) -> dict[str, bool]:
    """Watch every open of a file below ``below`` from here on.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Undoes the wrapping with the test.
    below : Path
        Resolved directory whose files are watched.

    Returns
    -------
    dict[str, bool]
        Filled as files are opened: by relative path, whether every open of the
        file asked to leave its access time alone.
    """
    seen: dict[str, bool] = {}
    for module, name in ((os, "open"), (io, "open"), (builtins, "open")):
        monkeypatch.setattr(module, name, _noting(below, getattr(module, name), seen))
    return seen
