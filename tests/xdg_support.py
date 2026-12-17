"""The XDG isolation every command-line suite shares.

The command line resolves its configuration, its hysteresis state, and its
advisory lock through the XDG directories. A suite that does not redirect those
lookups reads the host configuration, overwrites the host state document, and
contends for the host runtime lock. The fixture is registered as a pytest plugin
from ``conftest.py`` so every suite can request it without restating the rule.
"""

import typing as typ

import pytest

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def isolate_xdg(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Point every XDG lookup at ``tmp_path`` for the duration of one test.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture that sets the three XDG environment variables.
    tmp_path : Path
        Test root under which the config, state, and runtime directories are
        created.
    """
    for variable, name in (
        ("XDG_CONFIG_HOME", "config"),
        ("XDG_STATE_HOME", "state"),
        ("XDG_RUNTIME_DIR", "runtime"),
    ):
        directory = tmp_path / name
        directory.mkdir()
        monkeypatch.setenv(variable, str(directory))
