"""The command line reports what stopped removals left, and what became of it."""

import typing as typ

import pytest
from removal_support import make_target, stop_after_two_moves

from rust_cleanup import cli, sweep

if typ.TYPE_CHECKING:
    from pathlib import Path


def _stopped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Leave a stopped removal, with the command's own directories below it.

    The sweep is also told that the disk is half full, so that the outcome does
    not depend on the machine's.

    Returns
    -------
    tuple[Path, Path]
        The scan root and the holding directory.
    """
    for variable in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR"):
        directory = tmp_path / variable.lower()
        directory.mkdir(mode=0o700)
        monkeypatch.setenv(variable, str(directory))
    monkeypatch.setattr(sweep, "usage_percent", lambda _: 50.0)
    root = tmp_path / "work"
    return root, stop_after_two_moves(make_target(root), monkeypatch)


@pytest.mark.parametrize("dry_run", [False, True], ids=["sweep", "dry-run"])
def test_main_names_each_stopped_removal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    dry_run: bool,
) -> None:
    """A sweep finishes it; a dry run only says so."""
    root, holding = _stopped(tmp_path, monkeypatch)
    before = sorted(holding.rglob("*"))
    flags = ["--dry-run"] if dry_run else []
    verb = "Would finish" if dry_run else "Finished"

    status = cli.main([*flags, str(root)])

    assert status == 0, "the run succeeds"
    assert f"{verb} a stopped removal: {holding}\n" in capsys.readouterr().out, verb
    assert (sorted(holding.rglob("*")) == before) is dry_run, "only a sweep deletes"
    assert holding.exists() is dry_run, "only a sweep removes it"


def test_main_reports_a_leftover_it_cannot_delete(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The failure goes to standard error with its reason."""
    root, holding = _stopped(tmp_path, monkeypatch)
    stuck = holding / "doc"
    stuck.chmod(0)
    try:
        cli.main([str(root)])
    finally:
        stuck.chmod(0o700)

    errors = capsys.readouterr().err
    assert f"Error deleting {holding}: " in errors, errors
    assert "Permission denied" in errors, errors
