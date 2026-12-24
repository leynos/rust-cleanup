"""Real bind mounts inside a private, unprivileged mount namespace.

The namespace case creates a user namespace, which some hosts and policies
forbid, so it runs only when ``RUST_CLEANUP_MOUNT_ACCEPTANCE=1``. It also
skips where the namespace cannot be made. Nothing is ever mounted outside the
namespace.
"""

import json
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs unshare and this repository's harness.
import sys
from pathlib import Path

import pytest
from mount_namespace_harness import exercise
from mount_support import write_table

from rust_cleanup import mount_probe

_TESTS = Path(__file__).resolve().parent
_EXPECTED = {
    "omissions": ["mount-point"],
    "protected": {"mount-point": 1},
    "kept": True,
}
_UNSHARE = ("--user", "--map-root-user", "--mount")


def test_the_arrangement_keeps_both_targets_with_a_scripted_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The harness is exercised on every host, without mounting."""
    table = write_table(tmp_path / "mountinfo")
    monkeypatch.setattr(mount_probe, "MOUNT_TABLE", table)
    points: list[Path] = []

    def record(_source: Path, target: Path) -> None:
        """Add ``target`` to the scripted table."""
        points.append(target.resolve())
        write_table(table, *points)

    work = tmp_path / "work"
    work.mkdir()

    assert exercise(work, record) == _EXPECTED, "the arrangement misbehaved"


def test_real_bind_mounts_keep_both_targets(tmp_path: Path) -> None:
    """A bind mount from the same file system keeps a target at both places."""
    if os.environ.get("RUST_CLEANUP_MOUNT_ACCEPTANCE") != "1":
        pytest.skip("set RUST_CLEANUP_MOUNT_ACCEPTANCE=1 to mount in a namespace")
    unshare = shutil.which("unshare")
    if (
        unshare is None
        or subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed arguments.
            (unshare, *_UNSHARE, "true"), capture_output=True, check=False, timeout=30
        ).returncode
    ):
        pytest.skip("unprivileged mount namespaces are unavailable")
    search = os.pathsep.join((str(_TESTS), str(_TESTS.parent)))

    result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed arguments.
        (
            unshare,
            *_UNSHARE,
            sys.executable,
            str(_TESTS / "mount_namespace_harness.py"),
            str(Path("/proc/self/ns/mnt").readlink()),
            str(tmp_path),
        ),
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
        env={**os.environ, "PYTHONPATH": search},
    )

    assert result.returncode == 0, f"the harness failed: {result.stderr}"
    assert json.loads(result.stdout) == _EXPECTED, f"got {result.stdout!r}"
