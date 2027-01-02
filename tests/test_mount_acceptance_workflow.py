"""Contract check: hosted CI runs the real mount cases and cannot skip them.

``test_mount_namespace`` is opt-in because some hosts forbid user namespaces.
The ``mount-acceptance`` job of the ``mount-witness`` workflow is where it runs,
so these checks keep that job triggered, required and counted. Nothing here
creates a namespace.
"""

import ast
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs the workflow's own report check.
import sys
import typing as typ
from pathlib import Path, PurePosixPath

import pytest
import test_mount_namespace
import yaml

if typ.TYPE_CHECKING:
    import collections.abc as cabc

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = yaml.safe_load(
    (ROOT / ".github/workflows/mount-witness.yml").read_text(encoding="utf-8")
)
JOB = WORKFLOW["jobs"]["mount-acceptance"]
_ENTRY_POINTS = (
    "tests/test_mount_namespace.py",
    "tests/mount_namespace_harness.py",
)
_HEREDOC_END = "\nPYTHON\n"


def _local_module(name: str) -> Path | None:
    """Return the repository file that provides ``name``, if one does.

    Returns
    -------
    Path | None
        A module or package initialiser below the root or ``tests``.
    """
    for base in (ROOT, ROOT / "tests"):
        path = base.joinpath(*name.split("."))
        for candidate in (path.with_suffix(".py"), path / "__init__.py"):
            if candidate.is_file():
                return candidate
    return None


def _imported_names(path: Path) -> cabc.Generator[str]:
    """Yield every module name ``path`` may load, with its parent packages.

    Yields
    ------
    str
        A dotted name.
    """
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        match node:
            case ast.Import(names=aliases):
                names = [alias.name for alias in aliases]
            case ast.ImportFrom(module=str(module), names=aliases, level=0):
                names = [f"{module}.{alias.name}" for alias in aliases]
            case _:
                continue
        for name in names:
            parts = name.split(".")
            yield from (".".join(parts[: end + 1]) for end in range(len(parts)))


def _import_closure() -> set[str]:
    """Return every repository file the mount cases load.

    Returns
    -------
    set[str]
        Paths relative to the root.
    """
    seen: set[Path] = set()
    waiting = [ROOT / entry for entry in _ENTRY_POINTS]
    waiting.append(ROOT / "tests/conftest.py")
    while waiting:
        path = waiting.pop()
        if path not in seen:
            seen.add(path)
            waiting.extend(filter(None, map(_local_module, _imported_names(path))))
    return {path.relative_to(ROOT).as_posix() for path in seen}


def test_a_change_to_anything_the_cases_load_runs_the_workflow() -> None:
    """A path filter that misses a module would leave its change unwitnessed."""
    # YAML reads a bare ``on`` key as ``True``.
    triggers = WORKFLOW.get("on") or WORKFLOW[True]
    patterns = triggers["pull_request"]["paths"]
    loaded = _import_closure()

    assert {
        "rust_cleanup/removal.py",
        "rust_cleanup/discovery.py",
        "rust_cleanup/mount_probe.py",
        "rust_cleanup/mount_table.py",
        "rust_cleanup/sweep.py",
    } <= loaded, "the search must reach the modules deletion depends on"
    missed = sorted(
        path
        for path in loaded
        if not any(PurePosixPath(path).full_match(pattern) for pattern in patterns)
    )
    assert not missed, f"changes to these would not run the cases: {missed}"


def test_the_job_requires_the_cases() -> None:
    """The job runs the Make target in the mode where a skip is a failure."""
    (run,) = [
        step for step in JOB["steps"] if step.get("run") == "make mount-acceptance"
    ]
    assert run["env"] == {"RUST_CLEANUP_MOUNT_ACCEPTANCE": "required"}, (
        "an optional run could pass with the mount case skipped"
    )


def _check_report(directory: Path, **counts: int) -> int:
    """Run the job's report check over a report holding ``counts``.

    Returns
    -------
    int
        The check's exit status.
    """
    (step,) = [
        step for step in JOB["steps"] if "<<'PYTHON'" in str(step.get("run", ""))
    ]
    script = step["run"].split("<<'PYTHON'\n", 1)[1].split(_HEREDOC_END, 1)[0]
    report = {"tests": 2, "skipped": 0, "failures": 0, "errors": 0} | counts
    attributes = " ".join(f'{name}="{value}"' for name, value in report.items())
    (directory / "build").mkdir()
    (directory / "build/mount-acceptance.xml").write_text(
        f"<testsuites><testsuite {attributes}/></testsuites>", encoding="utf-8"
    )
    return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - this interpreter and the repository's own script.
        (sys.executable, "-I", "-"),
        input=script,
        text=True,
        cwd=directory,
        check=False,
        capture_output=True,
        timeout=20,
    ).returncode


@pytest.mark.parametrize(
    ("counts", "passes"),
    [
        pytest.param({}, True, id="both-ran"),
        pytest.param({"skipped": 1}, False, id="one-skipped"),
        pytest.param({"tests": 1}, False, id="one-missing"),
        pytest.param({"tests": 0}, False, id="none-collected"),
        pytest.param({"failures": 1}, False, id="one-failed"),
        pytest.param({"errors": 1}, False, id="one-errored"),
    ],
)
def test_the_job_counts_the_cases_that_ran(
    tmp_path: Path, counts: dict[str, int], *, passes: bool
) -> None:
    """Only a report of two cases, both run and passed, is accepted."""
    assert (_check_report(tmp_path, **counts) == 0) is passes, counts


@pytest.mark.parametrize(
    ("mode", "outcome"),
    [
        pytest.param(None, pytest.skip.Exception, id="unset"),
        pytest.param("1", pytest.skip.Exception, id="optional"),
        pytest.param("required", pytest.fail.Exception, id="required"),
    ],
)
def test_a_missing_namespace_fails_only_when_required(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str | None,
    outcome: type[BaseException],
) -> None:
    """A required run must not pass because the host refused the namespace."""
    variable = "RUST_CLEANUP_MOUNT_ACCEPTANCE"
    monkeypatch.delitem(os.environ, variable, raising=False)
    if mode is not None:
        monkeypatch.setenv(variable, mode)
    monkeypatch.setattr(test_mount_namespace.shutil, "which", lambda _name: None)

    with pytest.raises(outcome):
        test_mount_namespace.test_real_bind_mounts_keep_both_targets(tmp_path)
