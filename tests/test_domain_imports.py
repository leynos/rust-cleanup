"""Contracts for the domain core's import boundary.

The domain policy modules must not reach the process-inspection adapter, even
transitively. This test follows local ``rust_cleanup`` imports from the source
tree rather than importing the package, because importing any submodule runs
the package facade, which legitimately composes every adapter.
"""

import ast
from pathlib import Path

# Modules whose policy must stay independent of the process-table adapter.
DOMAIN_MODULES = ("planning", "plans", "pressure", "reclaim", "reclamation")


def _local_imports(module: str) -> set[str]:
    """Return the local ``rust_cleanup`` modules imported by ``module``.

    Returns
    -------
    set[str]
        Direct child-module names imported at module level or in a function.
    """
    path = Path("rust_cleanup") / f"{module}.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        match node:
            case ast.ImportFrom(module="rust_cleanup", names=aliases):
                names.update(alias.name for alias in aliases)
            case ast.ImportFrom(module=module_name, names=aliases) if (
                module_name is not None and module_name.startswith("rust_cleanup.")
            ):
                names.add(module_name.split(".")[1])
            case ast.Import(names=aliases):
                names.update(
                    alias.name.split(".")[1]
                    for alias in aliases
                    if alias.name.startswith("rust_cleanup.")
                )
    return names


def _reachable(start: str) -> set[str]:
    """Return every local module reachable from ``start`` through imports.

    Returns
    -------
    set[str]
        Reachable child-module names, including ``start``.
    """
    seen: set[str] = set()
    pending = [start]
    while pending:
        module = pending.pop()
        if module in seen:
            continue
        seen.add(module)
        if (Path("rust_cleanup") / f"{module}.py").is_file():
            pending.extend(_local_imports(module) - seen)
    return seen


def test_domain_modules_do_not_reach_process_inspection() -> None:
    """The domain core imports no process-inspection adapter, transitively."""
    reachable: set[str] = set()
    for module in DOMAIN_MODULES:
        reachable |= _reachable(module)

    assert "proc_inspection" not in reachable, (
        f"the domain core reaches the process adapter: {sorted(reachable)}"
    )
