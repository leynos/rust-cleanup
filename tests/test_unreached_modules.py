"""No console entry point reaches a module that is not yet connected.

The import graph is read from the source, so a path that no test runs counts
too: imports inside functions, and strings that name a module.
"""

import ast
import shutil
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
PACKAGE = "rust_cleanup"
# Modules built ahead of their first caller. Name each as it arrives.
UNCONNECTED = tuple(
    f"{PACKAGE}.{name}"
    for name in (
        "anchored",
        "group_attempt",
        "group_removal",
        "group_relisting",
        "profile_guard",
        "running_programs",
    )
)
ENTRY_POINTS = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"][
    "scripts"
]


def _source(root: Path, module: str) -> Path | None:
    """Find a module's source below ``root``.

    Returns
    -------
    pathlib.Path | None
        The file, or ``None`` when there is no such module.
    """
    base = root.joinpath(*module.split("."))
    for path in (base.with_suffix(".py"), base / "__init__.py"):
        if path.is_file():
            return path
    return None


def _named(root: Path, module: str) -> set[str]:
    """List every name a module's source may import.

    Returns
    -------
    set[str]
        Dotted names; some are attributes and have no source.
    """
    path = _source(root, module)
    assert path is not None, module
    package = module if path.name == "__init__.py" else module.rpartition(".")[0]
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        match node:
            case ast.Import(names=aliases):
                names.update(alias.name for alias in aliases)
            case ast.ImportFrom(module=source, names=aliases, level=level):
                if level:
                    above = package.split(".")[: len(package.split(".")) - level + 1]
                    source = ".".join([*above, *([source] if source else [])])
                names.add(source or "")
                names.update(f"{source}.{alias.name}" for alias in aliases)
            case ast.Constant(value=str() as text) if text.startswith(f"{PACKAGE}."):
                names.add(text.partition(":")[0])
    return names


def _reached(root: Path, start: str) -> set[str]:
    """Return every module of the package that ``start`` can import.

    Returns
    -------
    set[str]
        Dotted names, ``start`` and each parent package among them.
    """
    seen: set[str] = set()
    pending = [start]
    while pending:
        name = pending.pop()
        parts = name.split(".")
        for length in range(1, len(parts) + 1):
            module = ".".join(parts[:length])
            if parts[0] != PACKAGE or module in seen:
                continue
            if _source(root, module) is not None:
                seen.add(module)
                pending.extend(_named(root, module))
    return seen


def _complaints(root: Path, entry: str, unconnected: tuple[str, ...]) -> list[str]:
    """Say what is wrong with the claim that an entry point reaches none of these.

    Returns
    -------
    list[str]
        Empty when every listed module exists and none is reached.
    """
    reached = _reached(root, entry.partition(":")[0])
    missing = [f"no module {m}" for m in unconnected if _source(root, m) is None]
    return missing + [f"reaches {m}" for m in unconnected if m in reached]


@pytest.mark.parametrize("script", ENTRY_POINTS)
def test_no_console_entry_point_reaches_an_unconnected_module(script: str) -> None:
    """Each entry of ``[project.scripts]`` is followed."""
    assert not _complaints(ROOT, ENTRY_POINTS[script], UNCONNECTED), "connected early"


@pytest.mark.parametrize(
    ("script", "module"),
    [("rust-cleanup", "sweep"), ("rust-cleanup-lease", "lease_launcher")],
)
@pytest.mark.parametrize(
    "planted",
    [
        "\n\ndef _later():\n    from rust_cleanup import running_programs\n",
        "\n\ndef _later():\n    import rust_cleanup.running_programs\n",
        "\nfrom .running_programs import runs_within\n",
        '\nLATER = "rust_cleanup.running_programs:runs_within"\n',
    ],
    ids=["from-package", "import", "relative", "string"],
)
def test_a_planted_import_is_found(
    tmp_path: Path, script: str, module: str, planted: str
) -> None:
    """The control: the same check on a copy that does import it."""
    shutil.copytree(ROOT / PACKAGE, tmp_path / PACKAGE)
    with (tmp_path / PACKAGE / f"{module}.py").open("a", encoding="utf-8") as source:
        source.write(planted)

    found = _complaints(tmp_path, ENTRY_POINTS[script], UNCONNECTED)

    assert found == [f"reaches {PACKAGE}.running_programs"], "the plant was missed"


def test_a_listed_module_that_does_not_exist_is_reported() -> None:
    """A misspelt or removed name must not pass by being unreachable."""
    name = f"{PACKAGE}.no_such_module"

    found = _complaints(ROOT, ENTRY_POINTS["rust-cleanup"], (name,))

    assert found == [f"no module {name}"], "absence passed"


def test_every_entry_point_is_controlled() -> None:
    """A new script needs its own planted import above."""
    assert set(ENTRY_POINTS) == {"rust-cleanup", "rust-cleanup-lease"}, (
        "an entry point has no control"
    )
