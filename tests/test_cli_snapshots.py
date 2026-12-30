"""Snapshot the text an operator reads from ``rust-cleanup`` on a bad command line.

The grammar tests in :mod:`test_cli_arguments` assert statuses and key phrases.
These snapshots pin the whole of what is printed for ``--help`` and for two
usage errors, so a change in layout or wording is a visible, reviewed change
rather than an accident of a Cyclopts upgrade. The terminal width is fixed so
the help text wraps the same way on every machine.
"""

import typing as typ

import pytest

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from cli_support import Observed
    from syrupy.assertion import SnapshotAssertion

USAGE_ERROR = 2
TERMINAL_COLUMNS = "80"


def _fix_terminal_width(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fix the terminal width so the help text wraps the same way everywhere."""
    monkeypatch.setenv("COLUMNS", TERMINAL_COLUMNS)


def test_help_text_is_stable(
    invoke: cabc.Callable[..., Observed],
    snapshot: SnapshotAssertion,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``--help`` prints the whole interface on standard output with status 0."""
    _fix_terminal_width(monkeypatch)
    seen = invoke("--help")

    assert (seen.status, seen.stderr) == (0, ""), "help did not end cleanly"
    # Ignore terminal right padding while preserving wrapping and indentation.
    help_text = "\n".join(line.rstrip() for line in seen.stdout.split("\n"))
    assert "--artefacts" in help_text, help_text
    assert "all modes" in " ".join(help_text.split()), help_text
    assert help_text == snapshot, "the help text changed"


@pytest.mark.parametrize("argv", [("--bogus", "root"), ("-x",)], ids=["long", "short"])
def test_usage_errors_are_stable(
    invoke: cabc.Callable[..., Observed],
    snapshot: SnapshotAssertion,
    monkeypatch: pytest.MonkeyPatch,
    argv: tuple[str, ...],
) -> None:
    """An unknown long or short option prints one stable message."""
    _fix_terminal_width(monkeypatch)
    seen = invoke(*argv)

    assert (seen.status, seen.stdout) == (USAGE_ERROR, ""), "the error was misplaced"
    assert seen.stderr == snapshot, "the usage error changed"
