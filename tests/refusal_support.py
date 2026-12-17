"""Shared fixtures for the launcher's refusal-marker contracts.

The marker cases all need the same three things: an isolated Cargo workspace so
the launcher resolves a real unit, a pipe whose write end names refusals, and a
reader that collects everything written to it. They live here so the class
contracts and the channel contracts cannot fork the arrangement.
"""

import contextlib
import os
import typing as typ

import pytest
from cargo_resolution_support import cargo_environment, make_workspace

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.lease_refusal import RefusalClass

MARKER_LIMIT = 32
LAUNCHER_TIMEOUT = 20.0
WORKLOAD_EXIT_2 = "raise SystemExit(2)"

_ISOLATED_VARIABLES = (
    "CARGO_TARGET_DIR",
    "CARGO_BUILD_TARGET_DIR",
    "CARGO_BUILD_BUILD_DIR",
    "CARGO_ALIAS_BUILD",
)


class MarkerPipe(typ.NamedTuple):
    """A pipe whose write end names refusals and whose read end is observed.

    Attributes
    ----------
    read_end : int
        Descriptor the test reads the collected marker from.
    write_end : int
        Descriptor the launcher writes the marker to.
    """

    read_end: int
    write_end: int


def close_quietly(descriptor: int) -> None:
    """Close ``descriptor``, ignoring a descriptor a test already closed."""
    with contextlib.suppress(OSError):
        os.close(descriptor)


@pytest.fixture
def marker_pipe() -> cabc.Iterator[MarkerPipe]:
    """Open a pipe that carries refusal markers.

    Yields
    ------
    MarkerPipe
        The read and write ends; both are closed afterwards.
    """
    read_end, write_end = os.pipe()
    pipe = MarkerPipe(read_end, write_end)
    try:
        yield pipe
    finally:
        for descriptor in pipe:
            close_quietly(descriptor)


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create an isolated workspace and make it the launcher's cwd.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest's per-test directory the workspace is created under.
    monkeypatch : pytest.MonkeyPatch
        Fixture used to change the working directory and environment.

    Returns
    -------
    pathlib.Path
        The workspace root.
    """
    root = make_workspace(tmp_path / "ws")
    monkeypatch.chdir(root)
    for name, value in cargo_environment(tmp_path).items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    for variable in _ISOLATED_VARIABLES:
        monkeypatch.delenv(variable, raising=False)
    return root


def marker_text(refusal_class: RefusalClass) -> str:
    """Return the marker text naming ``refusal_class``.

    Parameters
    ----------
    refusal_class : rust_cleanup.lease_refusal.RefusalClass
        Class the launcher refuses in.

    Returns
    -------
    str
        The expected marker line.
    """
    return f"refusal={refusal_class.value}\n"


def observed(pipe: MarkerPipe, limit: int = MARKER_LIMIT) -> str:
    """Return everything written to the marker descriptor.

    The write end is closed first so a read to end-of-file cannot block, which
    also proves the launcher wrote nothing further.

    Parameters
    ----------
    pipe : MarkerPipe
        Pipe whose read end is drained.
    limit : int, default=MARKER_LIMIT
        Bytes requested per read; a real launcher's larger output needs more.

    Returns
    -------
    str
        The decoded marker text.
    """
    os.close(pipe.write_end)
    chunks: list[bytes] = []
    while chunk := os.read(pipe.read_end, limit):
        chunks.append(chunk)
    return b"".join(chunks).decode("ascii")
