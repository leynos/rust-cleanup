"""Contract check that the Makefile no longer offers ``build-release``.

The target ran ``python -m build``, which the dev dependency group never
installed, so it failed on a clean checkout. The project owner removed it
rather than repair it (https://github.com/leynos/rust-cleanup/issues/49); this
check stops it returning unnoticed.
"""

import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - drives make's dry run.
from pathlib import Path

import pytest

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
def test_build_release_target_is_absent() -> None:
    """Asking make for the removed target must fail with no rule."""
    result = subprocess.run(
        ["make", "-n", "build-release"],  # ruff: ignore[start-process-with-partial-path] - make comes from PATH.
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        # make translates its diagnostics; the assertion below needs the C text.
        env={**os.environ, "LC_ALL": "C"},
        text=True,
    )
    assert result.returncode != 0, "build-release must not be a Makefile target"
    assert "No rule to make target" in result.stderr, (
        "make must reject build-release as an unknown target"
    )
