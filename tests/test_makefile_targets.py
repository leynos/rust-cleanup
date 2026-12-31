"""Contract checks on what the Makefile's targets run.

The ``build-release`` target ran ``python -m build``, which the dev dependency
group never installed, so it failed on a clean checkout. The project owner
removed it rather than repair it
(https://github.com/leynos/rust-cleanup/issues/49), and the first check stops it
returning unnoticed. The second covers the helpers that targets run as files,
where only ``tests/`` is put on the path.
"""

import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - drives make's dry run.
import sys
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


@pytest.mark.parametrize(
    "script", ["workload_baseline.py", "upstream_corpus_support.py"]
)
def test_a_helper_make_runs_as_a_file_can_import(script: str) -> None:
    """Its imports must resolve without the repository root on the path."""
    # ``-P`` keeps the working directory off the path; ``runpy`` skips the main
    # block, which for these sweeps or downloads.
    load = "import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2])"
    tests = REPOSITORY_ROOT / "tests"
    ended = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - ours.
        [sys.executable, "-P", "-c", load, str(tests), str(tests / script)],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert ended.returncode == 0, ended.stderr
