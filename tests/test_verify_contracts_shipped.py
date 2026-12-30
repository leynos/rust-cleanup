"""What ships for symbolic verification must agree with itself.

The runner's manifest, its script block, the harness directory, the workflow
and the verification inventory each restate something; these checks keep them
equal. They also start the runner as a process, with its own CrossHair double,
and check what ``make verify-contracts`` passes to it. The spread script is
started as a process the same way.
"""

import ast
import json
import os
import re
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - drives the script.
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

from scripts import contract_report as report_reader
from scripts import contract_source as contracts
from scripts import verify_contracts as runner

ROOT = Path(__file__).resolve().parents[1]


def test_both_negative_controls_are_required() -> None:
    """The search must expose both false claims and unreachable claims."""
    expected = {
        e for h in runner.MANIFEST for target in h.targets for e in target.expect
    }
    assert {contracts.Expect.REFUTED, contracts.Expect.UNMET} <= expected, (
        "a control was dropped"
    )


def test_every_shipped_claim_is_declared() -> None:
    """The manifest and the harness sources name the same postconditions."""
    harnesses = runner.MANIFEST

    on_disk = {path.name for path in runner.HARNESSES.rglob("*.py")}
    assert {harness.path.name for harness in harnesses} == on_disk, "unlisted harness"
    for harness in harnesses:
        found = contracts.read_harness(harness).post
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
            # A pytest-bdd Given step supplies a fixture, never generated data.
            (name := ast.unparse(mark).partition("(")[0]).endswith("given")
            and name != "pytest_bdd.given"
            for mark in node.decorator_list
        )
    ]

    assert sorted(listed) == sorted(found), set(listed) ^ set(found)
    assert f"There are {len(found)} `@given` functions" in text, "stale property count"


@pytest.mark.parametrize(
    "case",
    [
        (0, (), "verified"),
        (1, (), "REFUTED"),
        (2, (), "NOT VERIFIED"),
        (
            0,
            ("--module", "control_contracts"),
            "verified (partial run: searched only control_contracts)",
        ),
    ],
    ids=["verified", "refuted", "unverified", "partial"],
)
def test_the_command_takes_no_option_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: tuple[int, tuple[str, ...], str],
) -> None:
    """An inherited variable must not narrow a run or move it to another tree."""
    status, arguments, last = case
    inherited = {"INPUT_MODULE": "control_contracts", "INPUT_SOURCE": "/elsewhere"}
    for name, value in inherited.items():
        monkeypatch.setitem(os.environ, name, value)
    searched: list[tuple[list[str], Path]] = []

    def verify(
        harnesses: tuple[contracts.Harness, ...],
        _limits: runner.Limits,
        source: Path,
    ) -> runner.Outcome:
        """Note what would be searched.

        Returns
        -------
        runner.Outcome
            The status under test.
        """
        searched.append(([harness.path.stem for harness in harnesses], source))
        return runner.Outcome(status, ())

    monkeypatch.setattr(runner, "verify", verify)

    with pytest.raises(SystemExit) as ended:
        runner.app(arguments)

    wanted = list(arguments[1:]) or [harness.path.stem for harness in runner.MANIFEST]
    assert searched == [(wanted, ROOT)], searched
    assert ended.value.code == status, ended.value.code
    assert capsys.readouterr().out.splitlines()[-1] == last, "wrong last line"


def test_only_the_interpreters_own_crosshair_is_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Another on ``PATH`` would not be the version the run says it used."""
    impostor = tmp_path / "crosshair"
    impostor.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    impostor.chmod(0o755)
    monkeypatch.setitem(
        os.environ, "PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}"
    )
    monkeypatch.setattr(runner.crosshair_process, "SCRIPTS", str(tmp_path / "none"))

    outcome = runner.verify(runner.MANIFEST[:1], runner.Limits())

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines
    assert any("could not start" in line for line in outcome.lines), outcome.lines


def _double(
    directory: Path, told: str, change: dict[str, object] | None = None
) -> None:
    """Write a ``crosshair`` for the manifest; its first real claim says ``told``."""
    answers, spoilt = {}, runner.MANIFEST[1].targets[0].function
    for harness in runner.MANIFEST:
        parsed = contracts.read_harness(harness)
        listed: list[dict[str, object]] = [
            {"name": t.function, "checked": True} for t in harness.targets
        ]
        listed[0].update(change or {})
        answers[harness.path.stem] = (json.dumps({"targets": listed}), 0)
        for target in harness.targets:
            said, claims = "info: Confirmed over all paths.", parsed.post
            if contracts.Expect.REFUTED in target.expect:
                said = "error: false when calling it"
            elif contracts.Expect.UNMET in target.expect:
                said, claims = "info: Unable to meet precondition.", parsed.pre
            said = told if target.function == spoilt else said
            lines = claims[target.function]
            printed = "".join(f"{harness.path}:{n}: {said}\n" for n in lines)
            name = f"{harness.path.stem}.{target.function}"
            answers[name] = (printed, int(said.startswith("error")))
    (directory / "crosshair").write_text(
        f"#!{sys.executable}\nimport sys\nout, status = {answers!r}[sys.argv[-1]]\n"
        "sys.stdout.write(out)\nsys.exit(status)\n",
        encoding="utf-8",
    )
    (directory / "crosshair").chmod(0o755)


def _start(
    double: Path, script: str, *options: str
) -> subprocess.CompletedProcess[str]:
    """Run a script as ``__main__`` in a process that finds ``double``'s CrossHair.

    Returns
    -------
    subprocess.CompletedProcess[str]
        How the process ended.
    """
    launcher = (
        f"import runpy,sys,sysconfig;sysconfig.get_path=lambda _:{str(double)!r};"
        "sys.argv.pop(0);runpy.run_path(sys.argv[0],run_name='__main__')"
    )
    path = str(ROOT / f"scripts/{script}.py")
    return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - ours.
        [sys.executable, "-c", launcher, path, *options],
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )


@pytest.mark.parametrize(
    "case",
    [
        ("info: Confirmed over all paths.", 0, "verified"),
        ("error: false when calling it", 1, "REFUTED"),
        ("info: Not confirmed.", 2, "NOT VERIFIED"),
        ("--module=no", 2, "Unknown harness in ['no']"),
    ],
)
def test_the_script_exits_with_its_verdict(
    tmp_path: Path, case: tuple[str, int, str]
) -> None:
    """A process gives the status and last line, the double beside its interpreter.

    The launcher redirects ``sysconfig`` and runs the script as ``__main__``;
    the shebang and the real lookup of CrossHair are left out.
    """
    told, status, last = case
    _double(tmp_path, told)
    options = [told] * ("--" in told)
    ended = _start(tmp_path, "verify_contracts", *options)

    said = ended.stderr if options else ended.stdout
    assert (ended.returncode, said.splitlines()[-1]) == (status, last), said


@pytest.mark.parametrize(
    "case",
    [
        ("info: Confirmed over all paths.", 0, "qualified"),
        ("error: false when calling it", 1, "REFUTED"),
    ],
)
def test_the_spread_exits_with_its_verdict(
    tmp_path: Path, case: tuple[str, int, str]
) -> None:
    """The spread's process gives its status and last line, for one claim."""
    told, status, word = case
    _double(tmp_path, told)
    spoilt = runner.MANIFEST[1]
    claim = f"{spoilt.path.stem}.{spoilt.targets[0].function}"

    ended = _start(tmp_path, "spread_contracts", "--claim", claim)

    last = ended.stdout.splitlines()[-1]
    assert (ended.returncode, last.split(" (")[0]) == (status, word), ended.stderr
    assert "partial run: 1 of " in last, last


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
def test_make_passes_the_script_nothing_from_the_environment() -> None:
    """An exported variable must not reach the script's command line."""
    ours = ("MAKEFLAGS", "VERIFY_PYTHON", "UV_GATE")
    env = {name: value for name, value in os.environ.items() if name not in ours}
    env |= {"MODULE": "control_contracts", "SOURCE": "/elsewhere", "CLAIM": "a.b"}
    planned = subprocess.run(
        ["make", "-n", "--no-print-directory", "verify-contracts"],  # ruff: ignore[start-process-with-partial-path] - make comes from PATH.
        cwd=ROOT,
        check=True,
        capture_output=True,
        env=env,
        text=True,
    ).stdout

    run = "scripts/uv_gate.py run --python 3.14 -- python scripts/verify_contracts.py\n"
    assert planned.endswith(run), planned


@pytest.mark.parametrize("content", [None, b"def broken(", b"\xff"])
def test_unreadable_harness_exits_two(tmp_path: Path, content: bytes | None) -> None:
    """A broken harness must not escape the process as a refutation."""
    _double(tmp_path, "info: Confirmed over all paths.")
    path = tmp_path / runner.MANIFEST[0].path.name
    if content is not None:
        path.write_bytes(content)
    launcher = (
        "import dataclasses; from scripts import verify_contracts as runner;"
        f"runner.crosshair_process.SCRIPTS = {str(tmp_path)!r};"
        "runner.MANIFEST = (dataclasses.replace(runner.MANIFEST[0],"
        f"path=runner.Path({str(path)!r})),); runner.app()"
    )
    ended = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - ours.
        [sys.executable, "-c", launcher],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )

    assert ended.returncode == 2, ended.stderr
    assert "not verified: control_contracts: " in ended.stdout, ended.stdout
    assert ended.stdout.splitlines()[-1] == "NOT VERIFIED", ended.stdout


@pytest.mark.parametrize(
    "change",
    [
        {"name": None},
        {"name": 1},
        {"name": ""},
        {"name": "  ", "checked": False},
        {"name": None, "checked": False},
        {"checked": "false"},
        {"checked": 1},
        {"checked": None},
    ],
)
def test_malformed_listing_exits_two(tmp_path: Path, change: dict[str, object]) -> None:
    """A successful tool process cannot qualify a malformed listing."""
    _double(tmp_path, "info: Confirmed over all paths.", change)

    ended = _start(tmp_path, "verify_contracts")

    assert ended.returncode == 2, (ended.stdout, ended.stderr)
    assert "unreadable target list" in ended.stdout, ended.stdout
    assert ended.stdout.splitlines()[-1] == "NOT VERIFIED", ended.stdout


@pytest.mark.parametrize(
    "listing", ["{", "[]", "{}", '{"targets":{}}', '{"targets":[null]}']
)
def test_a_broken_target_list_is_unverified(listing: str) -> None:
    """Even an empty object cannot stand in for an array of targets."""
    harness = contracts.read_harness(runner.MANIFEST[0])

    with pytest.raises(contracts.UnverifiedError, match="unreadable target list"):
        contracts.check_targets(harness, listing)
