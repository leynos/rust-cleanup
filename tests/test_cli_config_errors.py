"""A configuration file that cannot be read ends the command, not the process."""

import typing as typ

import pytest

from rust_cleanup import cli

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    "setting",
    ["[cleanup.pressure]\nenter_percent", "[scan]\nroots", "[unheard_of]\nkey"],
    ids=["retention", "scan", "unknown"],
)
def test_an_integer_too_long_to_read_is_a_configuration_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], setting: str
) -> None:
    """Python refuses to read it, which exits 2 and names the file."""
    path = tmp_path / "config.toml"
    path.write_text(f"{setting} = {'9' * 4400}\n", encoding="utf-8")

    status = cli.main(["--config", str(path), str(tmp_path)])

    errors = capsys.readouterr().err
    assert status == 2, f"{setting!r} did not exit with the configuration status"
    assert f"failed to read configuration {path}: " in errors, "file not named"
    assert "Traceback" not in errors, "a traceback was printed"
