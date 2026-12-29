"""Shared private admission fixtures for command tests without host tools."""

import typing as typ

import installed_support as support
import installed_wheel as wheel
from cuprum import Program, ProgramCatalogue, ProjectSettings

if typ.TYPE_CHECKING:
    from pathlib import Path

    import pytest


def private_stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Prepare a disposable tree with no native mount or usage requirements.

    Returns
    -------
    Path
        The temporary stage used only for host-free tests.
    """
    monkeypatch.setattr(wheel, "REPO", tmp_path)
    monkeypatch.setattr(support, "_space", lambda _: None)
    monkeypatch.setattr(support, "mount_reason", lambda _: None)
    monkeypatch.setattr(support, "mount_id", lambda _: 1)
    stage = tmp_path / "build/installed-acceptance.demo"
    stage.mkdir(parents=True, mode=0o700)
    return stage


def stub_launcher(monkeypatch: pytest.MonkeyPatch) -> Program:
    """Replace only the environment launcher.

    Returns
    -------
    Program
        CmdMox program that receives the complete command.
    """
    name = Program("fixture-env")
    settings = ProjectSettings("mock", (name,), (), ())
    monkeypatch.setattr(wheel, "ENV", name)
    monkeypatch.setattr(wheel, "CATALOGUE", ProgramCatalogue(projects=[settings]))
    return name


def change_field(values: dict, path: tuple, replacement: object) -> None:
    """Change a fixed synthetic contract field before an independent validator.

    For example, a path of ("jobs", "count") changes only that nested field.
    Callers own the data and provide a non-empty path; this is not a file port.
    """
    parent = values
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = replacement
