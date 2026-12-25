"""Contract checks for the scheduled mutation-testing run.

mutmut 3.6.0 and 3.7.0 read the pytest-internal ``Node._nodeid`` slot, which
pytest 9.2 removed in favour of the ``nodeid`` property. The baseline run then
fails before any mutant is tested. mutmut 3.8.1 and later read ``nodeid``, so
the caller must override the shared workflow's 3.6.0 default until that default
moves on (https://github.com/leynos/rust-cleanup/issues/50).

mutmut also runs the suite from a copy of the tree under ``mutants/``, holding
only what it is told to copy. A test reading anything else passes here and fails
the scheduled baseline (https://github.com/leynos/rust-cleanup/issues/92).
"""

import ast
import posixpath
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/mutation-testing.yml"
# Copied by mutmut whatever the configuration says.
ALWAYS_COPIED = ("tests", "pyproject.toml", "uv.lock")
# Top-level entries a build or a tool makes, which tests may only name in passing.
NOT_THE_REPOSITORY = frozenset({
    ".git",
    ".hypothesis",
    ".pytest_cache",
    ".ruff_cache",
    ".tools",
    ".venv",
    "build",
    "dist",
    "mutants",
    "rust_cleanup.egg-info",
})
# Names the tests give to files in trees of their own. None reads the
# repository's file of that name.
FIXTURE_NAMES = frozenset({".gitignore"})
FIRST_MUTMUT_WITHOUT_NODEID = (3, 8, 1)


def _version_tuple(version: str) -> tuple[int, ...]:
    """Split a plain release version into its integer components.

    Returns
    -------
    tuple[int, ...]
        The dotted components, for example ``(3, 8, 1)`` for ``"3.8.1"``.
    """
    return tuple(int(part) for part in version.split("."))


def test_mutation_caller_pins_a_mutmut_that_reads_public_nodeid() -> None:
    """The caller must not inherit a mutmut that breaks on pytest 9.2."""
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    inputs = workflow["jobs"]["mutation"]["with"]
    pinned = inputs.get("mutmut-version")
    assert pinned is not None, "pass mutmut-version; the shared default is 3.6.0"
    assert _version_tuple(str(pinned)) >= FIRST_MUTMUT_WITHOUT_NODEID, (
        "mutmut before 3.8.1 reads pytest's removed Node._nodeid"
    )


def _named_repository_paths(root: Path) -> dict[str, str]:
    """Find every string in the tests that names something in the repository.

    A path built in pieces starts from such a string, so reading below a
    directory counts as reading all of it.

    Parameters
    ----------
    root : Path
        The repository, whose ``tests`` are read at any depth.

    Returns
    -------
    dict[str, str]
        Each path in its plainest spelling, with one test module that names it.
    """
    entries = {entry.name for entry in root.iterdir()}
    entries -= NOT_THE_REPOSITORY | FIXTURE_NAMES
    named: dict[str, str] = {}
    for module in sorted((root / "tests").rglob("*.py")):
        for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            text = posixpath.normpath(node.value)
            # Anything else is prose, which may be too long to look up.
            if text.split("/", 1)[0] not in entries or "\n" in text:
                continue
            if (root / text).exists():
                named.setdefault(text, module.name)
    return named


@pytest.mark.parametrize(
    ("module", "text"),
    [
        ("test_top.py", "examples/one.yml"),
        ("nested/deeper/test_low.py", "examples/one.yml"),
        ("test_top.py", "./examples/one.yml"),
        ("test_top.py", "docs/../examples//one.yml"),
    ],
    ids=["plain", "nested-module", "leading-dot", "roundabout"],
)
def test_a_named_path_is_found_however_it_is_written(
    tmp_path: Path, module: str, text: str
) -> None:
    """Neither the module's depth nor the spelling hides it."""
    for directory in ("docs", "examples"):
        (tmp_path / directory).mkdir()
    (tmp_path / "examples/one.yml").touch()
    reader = tmp_path / "tests" / module
    reader.parent.mkdir(parents=True)
    reader.write_text(f"PATH = {text!r}\n", encoding="utf-8")

    assert _named_repository_paths(tmp_path) == {"examples/one.yml": reader.name}, (
        "the path was missed"
    )


def test_the_mutated_copy_holds_every_repository_path_the_tests_name() -> None:
    """A missing one fails the scheduled baseline, after the change has merged."""
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    mutmut = settings["tool"]["mutmut"]
    copied = [
        Path(entry)
        for entry in (*mutmut["also_copy"], *mutmut["source_paths"], *ALWAYS_COPIED)
    ]

    missing = {
        path: module
        for path, module in _named_repository_paths(ROOT).items()
        if not any(Path(path).is_relative_to(entry) for entry in copied)
    }

    assert not missing, f"add to tool.mutmut.also_copy in pyproject.toml: {missing}"
