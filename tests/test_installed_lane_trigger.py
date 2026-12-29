"""Keep the installed workflow trigger aligned with committed build inputs.

The qualification lane exports the complete Git candidate, so its workflow
must not omit a changed input from path selection. These configuration checks
complement action validation and the actual hosted three-phase invocation.
"""

import fnmatch
from pathlib import Path

import pytest
import yaml


@pytest.mark.parametrize(
    "path",
    [
        "README.md",
        ".gitattributes",
        ".gitignore",
        ".python-version",
        "tests/cargo_witness_support.py",
        "tests/cargo_witness_profile.py",
        "tests/baseline_admission.py",
        "tests/isolation_support.py",
        "docs/design/cargo-lock-matrix.json",
        "scripts/uv_gate.py",
        "tests/phase_probe.py",
        "rust_cleanup/group_attempt.py",
        "pyproject.toml",
        "uv.lock",
        "Makefile",
    ],
)
def test_qualification_input_changes_trigger_the_native_lane(path: str) -> None:
    """Every named build, fixture, contract and harness input schedules the lane."""
    workflow = Path(__file__).parents[1] / ".github/workflows/installed-cargo.yml"
    data = yaml.safe_load(workflow.read_text())
    patterns = data.get("on", data.get(True))["pull_request"]["paths"]
    assert any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns), path
