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

if typ.TYPE_CHECKING:
    import collections.abc as cabc

LAUNCHER = Path(sys.executable).with_name("rust-cleanup-lease")
_STUB = """#!{python}
import json, os, sys
from pathlib import Path
from rust_cleanup.lease_registry import LeaseRegistry

registry = LeaseRegistry(Path({registry!r}))
seen = {{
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
    stub.parent.mkdir()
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
    done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - the launcher and fixed words.
        [str(LAUNCHER), "--unleased-on-refusal", str(journal), "--", "cargo", *words],
        check=False,
        cwd=cwd,
        env=environment,
        timeout=60,
    )
    return _Started(done.returncode, json.loads(seen.read_text("utf-8")), journal)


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
