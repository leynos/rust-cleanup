"""Verify console headers against real interpreter execution and unsafe variants."""

import os
import shlex
import sys
from pathlib import Path

import installed_wheel as wheel
import pytest
from hypothesis import given
from hypothesis import strategies as st


def _fixture(root: Path, *, spaced: bool = False) -> tuple[Path, Path]:
    """Build a private harmless entry point around this test's interpreter.

    Returns
    -------
    tuple[Path, Path]
        The binary directory and executable that only prints its interpreter.
    """
    folder = root / ("long interpreter path" if spaced else "bin")
    folder.mkdir()
    python = folder / "python"
    python.symlink_to(sys.executable)
    (folder / "launcher_probe.py").write_text(
        "import sys\ndef main():\n    print(sys.executable)\n    return 0\n",
        encoding="utf-8",
    )
    return folder, folder / "probe"


def _write(script: Path, header: str) -> None:
    """Keep the harmless body identical while varying only the launch header."""
    script.write_text(
        header + "\nimport sys\nfrom launcher_probe import main\nsys.exit(main())\n",
        encoding="utf-8",
    )
    script.chmod(0o700)


@pytest.mark.parametrize("kind", ["direct", "unquoted", "quoted", "spaced"])
def test_generated_console_headers_use_the_private_interpreter(
    tmp_path: Path, kind: str
) -> None:
    """A passing header check must also execute through the intended interpreter."""
    folder, script = _fixture(tmp_path, spaced=kind == "spaced")
    python = folder / "python"
    if kind == "direct":
        header = f"#!{python}"
    else:
        program = str(python) if kind == "unquoted" else f"'{python}'"
        header = f"#!/bin/sh\n'''exec' {program} \"$0\" \"$@\"\n' '''"
    _write(script, header)
    hashes = wheel._scripts(folder, {"probe": "launcher_probe:main"})
    assert len(hashes) == 2, hashes
    result = wheel.checked(tmp_path, wheel.SYSTEM, str(script))
    assert (result.stdout or "").strip() == str(python), result.stdout


@pytest.mark.parametrize(
    "exec_line",
    [
        "'''exec' /usr/bin/python3 \"$0\" \"$@\"",
        "'''exec' '/usr/bin/python3' \"$0\" \"$@\"",
        "'''exec' '{python}' -I \"$0\" \"$@\"",
        "'''exec' '{python}' \"$0\" \"$@\"; true",
        '\'\'\'exec\' "$PYTHON" "$0" "$@"',
    ],
)
def test_other_interpreters_or_shell_commands_are_refused(
    tmp_path: Path, exec_line: str
) -> None:
    """A matching Python import cannot rescue an unqualified launch header."""
    folder, script = _fixture(tmp_path)
    _write(
        script, "#!/bin/sh\n" + exec_line.format(python=folder / "python") + "\n' '''"
    )
    with pytest.raises(ValueError, match="wrong interpreter"):
        wheel._scripts(folder, {"probe": "launcher_probe:main"})
    assert os.access(script, os.X_OK), script


@given(
    component=st.text(alphabet="ab09 -_.';[$]\"é\t", min_size=1, max_size=12),
    is_forced=st.booleans(),
)
def test_quoted_headers_preserve_interpreter_path(
    component: str, *, is_forced: bool
) -> None:
    """A token oracle keeps metacharacters inside one interpreter word."""
    python = Path("/private") / component / "python"
    word = shlex.quote(str(python))
    if is_forced and word == str(python):
        word = f"'{python}'"
    line = f"'''exec' {word} \"$0\" \"$@\""
    assert shlex.split(line) == ["exec", str(python), "$0", "$@"], line
    assert wheel._uses_interpreter(["#!/bin/sh", line, "' '''"], python), line
