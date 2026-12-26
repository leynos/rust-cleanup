"""What ships for symbolic verification must agree with itself.

The runner's manifest, its script block, the harness directory, the workflow
and the verification inventory each restate something; these checks keep them
equal.
"""

import ast
import re
import tomllib
from pathlib import Path

import yaml

from scripts import contract_report as report_reader
from scripts import verify_contracts as runner

ROOT = Path(__file__).resolve().parents[1]


def test_every_shipped_claim_is_declared() -> None:
    """The manifest and the harness sources name the same postconditions."""
    harnesses = runner.MANIFEST

    on_disk = {path.name for path in runner.HARNESSES.glob("*.py")}
    assert {harness.path.name for harness in harnesses} == on_disk, "unlisted harness"
    for harness in harnesses:
        found = report_reader.claim_lines(harness.path)
        declared = {target.function: len(target.expect) for target in harness.targets}
        assert {name: len(lines) for name, lines in found.items()} == declared, (
            harness.path.name
        )


def test_pytest_collects_no_harness() -> None:
    """A harness is a search target, not a test module."""
    collected = [
        path.name
        for pattern in ("test_*.py", "*_test.py", "conftest.py")
        for path in runner.HARNESSES.rglob(pattern)
    ]

    assert not collected, f"pytest would collect {collected}"


def test_the_script_block_pins_what_the_project_pins() -> None:
    """``uv run --script`` must search with the versions the lock holds."""
    source = (ROOT / "scripts/verify_contracts.py").read_text(encoding="utf-8")
    block = source.split("# /// script\n")[1].split("# ///\n")[0]
    script = tomllib.loads(
        "".join(
            line.removeprefix("#").lstrip(" ")
            for line in block.splitlines(keepends=True)
        )
    )
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pinned = {
        *project["project"]["dependencies"],
        *project["dependency-groups"]["dev"],
    }

    assert set(script["dependencies"]) <= pinned, "the script block drifted"


def test_the_workflow_runs_only_on_request_with_pinned_actions() -> None:
    """The search is slow and its verdicts depend on the runner's speed."""
    text = (ROOT / ".github/workflows/verify-contracts.yml").read_text(encoding="utf-8")
    workflow = yaml.safe_load(text)
    steps = workflow["jobs"]["verify"]["steps"]

    # PyYAML reads the bare key ``on`` as a boolean.
    assert list(workflow[True]) == ["workflow_dispatch"], "extra triggers"
    assert all(
        len(step["uses"].rsplit("@")[-1]) == 40 for step in steps if "uses" in step
    ), "an action is not pinned by commit"
    assert steps[-1]["run"] == "make verify-contracts", "the target is not run"


def test_the_inventory_lists_every_generated_property() -> None:
    """A property added, renamed or removed must change its inventory row."""
    text = (ROOT / "docs/verification-inventory.md").read_text(encoding="utf-8")
    listed = re.findall(r"^\| `(\w+)`: `(\w+)` +\|", text, re.MULTILINE)
    found = [
        (path.stem.removeprefix("test_"), node.name.removeprefix("test_"))
        for path in sorted((ROOT / "tests").rglob("test_*.py"))
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and any(
            ast.unparse(mark).partition("(")[0].endswith("given")
            for mark in node.decorator_list
        )
    ]

    assert sorted(listed) == sorted(found), set(listed) ^ set(found)
