"""Run ``rust-cleanup-lease`` as a gate does, with a stub ``cargo`` on ``PATH``.

The stub reports, while it holds whatever the launcher gave it, which trees an
exclusive holder can still take.
"""

import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs the installed launcher without a shell.
import sys
import typing as typ
from pathlib import Path

from cargo_resolution_support import cargo_environment, make_workspace

from rust_cleanup.lease_sidecar import digest

if typ.TYPE_CHECKING:
    import collections.abc as cabc

LAUNCHER = Path(sys.executable).with_name("rust-cleanup-lease")
_STUB = """#!{python}
import json, os, sys
from pathlib import Path
from rust_cleanup.lease_registry import LeaseRegistry

directory = Path({registry!r})
# Before the probe below, which publishes sidecars of its own.
sidecars = {{
    path.name: [path.stat().st_ino, path.stat().st_mtime_ns, path.read_text()]
    for path in directory.glob("*.unit")
    if path.is_file()
}}
registry = LeaseRegistry(directory)
seen = {{
    "sidecars": sidecars,
    "arguments": sys.argv[1:],
    "descriptors": os.environ.get("RUST_CLEANUP_LEASE_FDS", ""),
    "trees": {{t: registry.try_exclusive(Path(t))[0].name for t in {trees!r}}},
}}
Path({seen!r}).write_text(json.dumps(seen))
"""


class _Started(typ.NamedTuple):
    """What one launch did."""

    status: int
    seen: dict[str, typ.Any]
    journal: Path
    errors: str


def _launch(
    tmp_path: Path, cwd: Path, words: cabc.Sequence[str], trees: cabc.Sequence[Path]
) -> _Started:
    """Start the stub under the launcher from ``cwd``.

    Returns
    -------
    _Started
        The exit status, what the stub saw, and the refusal journal's path.
    """
    assert LAUNCHER.is_file(), f"{LAUNCHER} is not installed"
    registry = tmp_path / "state" / "rust-cleanup" / "leases"
    seen, journal = tmp_path / "report.json", tmp_path / "journal"
    stub = tmp_path / "bin" / "cargo"
    stub.parent.mkdir(exist_ok=True)
    stub.write_text(
        _STUB.format(
            python=sys.executable,
            registry=str(registry),
            trees=[str(tree) for tree in trees],
            seen=str(seen),
        ),
        encoding="utf-8",
    )
    stub.chmod(0o700)
    environment = cargo_environment(
        tmp_path,
        PATH=os.pathsep.join((str(stub.parent), os.environ["PATH"])),
        XDG_STATE_HOME=str(tmp_path / "state"),
    )
    seen.unlink(missing_ok=True)  # An earlier start's report is not this one's.
    done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - the launcher and fixed words.
        [str(LAUNCHER), "--unleased-on-refusal", str(journal), "--", "cargo", *words],
        check=False,
        cwd=cwd,
        env=environment,
        timeout=60,
        stderr=subprocess.PIPE,
        text=True,
    )
    held = json.loads(seen.read_text("utf-8"))
    return _Started(done.returncode, held, journal, done.stderr)


def test_a_version_query_outside_a_workspace_starts_unleased_and_unlogged(
    tmp_path: Path,
) -> None:
    """There is no tree to lease, and nothing was refused."""
    outside = tmp_path / "outside"
    outside.mkdir()

    started = _launch(tmp_path, outside, ("--version",), ())

    assert started.status == 0, "the workload did not succeed"
    assert started.seen["arguments"] == ["--version"], "other words reached it"
    assert not started.seen["descriptors"], "a lease was handed over"
    assert not (tmp_path / "state" / "rust-cleanup").exists(), "a lease was taken"
    assert not started.journal.exists(), "a journal line was written"


def test_a_package_cluster_is_not_read_as_a_directory_change(tmp_path: Path) -> None:
    """``-pCore`` names a package: ``-C ore`` would lease another workspace."""
    workspace = make_workspace(tmp_path / "ws")
    other = make_workspace(workspace / "ore")
    trees = (workspace / "target", other / "target")

    started = _launch(tmp_path, workspace, ("build", "-pCore"), trees)

    assert started.status == 0, "the workload did not succeed"
    assert started.seen["arguments"] == ["build", "-pCore"], "other words"
    held, spared = (started.seen["trees"][str(tree)] for tree in trees)
    assert held == "BUSY", "the workspace tree was not leased"
    assert spared == "ACQUIRED", "the other workspace's tree was leased"
    assert not started.journal.exists(), "the launch was logged as refused"


class _Recorded(typ.NamedTuple):
    """One workspace's tree, its sidecar, and a way to build in it."""

    tree: Path
    sidecar: Path
    start: cabc.Callable[[], _Started]


def _recorded(tmp_path: Path) -> _Recorded:
    """Make a workspace whose builds lease its ``target``.

    Returns
    -------
    _Recorded
        The tree, where the launcher records it, and a build to start.
    """
    workspace = make_workspace(tmp_path / "ws")
    tree = (workspace / "target").resolve()
    registry = tmp_path / "state" / "rust-cleanup" / "leases"
    return _Recorded(
        tree,
        registry / f"{digest(tree)}.unit",
        lambda: _launch(tmp_path, workspace, ("build",), (tree,)),
    )


def test_a_second_start_leaves_the_sidecar_and_a_later_one_repairs_it(
    tmp_path: Path,
) -> None:
    """Through the launcher: written once, kept, and mended when damaged."""
    tree, sidecar, start = _recorded(tmp_path)

    def found() -> list[object]:
        """Start a build and return what it finds the launcher has recorded.

        Returns
        -------
        list[object]
            The sidecar's inode, ``mtime`` and content, or nothing.
        """
        started = start()
        assert started.status == 0, "the workload did not succeed"
        return started.seen["sidecars"].get(sidecar.name, [])

    first = found()
    second = found()
    sidecar.write_text(str(tree)[:4], encoding="utf-8")
    mended = found()

    assert first[2:] == [f"{tree}\n"], "it was not written before the build began"
    assert second == first, "the second start replaced the sidecar"
    assert mended[2:] == [f"{tree}\n"], "it was not repaired"


def test_a_sidecar_that_cannot_be_written_disturbs_no_build(tmp_path: Path) -> None:
    """The launcher starts the workload, holds the lease and says nothing."""
    tree, sidecar, start = _recorded(tmp_path)
    # One start first, so that the registry is made as private as it must be.
    start()
    sidecar.unlink()
    sidecar.mkdir()

    started = start()

    assert started.status == 0, "the workload did not succeed"
    assert started.seen["trees"][str(tree)] == "BUSY", "the tree was not leased"
    assert not started.errors, f"the build's output was disturbed: {started.errors}"
