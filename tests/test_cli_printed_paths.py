"""The installed command prints any directory name as one writable line.

``PYTHONIOENCODING`` makes its output strict without any installed locale.
"""

import io
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - it runs the command under test.
import sys
import time
from pathlib import Path

import pytest
from ext4_support import ext4_or_skip, requires_ext4
from removal_support import make_target, stop_after_two_moves

from rust_cleanup import CACHEDIR_TAG
from rust_cleanup.observability import configure_logging
from rust_cleanup.sweep_telemetry import log_warning

NAMES = [
    pytest.param(b"a\nb", r"a\nb", id="newline"),
    pytest.param(b"a\x1b[31mb", r"a\x1b[31mb", id="escape"),
    pytest.param(b"a\xffb", r"a\xffb", id="not-utf-8"),
    pytest.param("\u00e9t\u00e9".encode(), "\u00e9t\u00e9", id="letter"),
    pytest.param(rb"a\b c", r"a\b c", id="backslash"),
]
NOT_UTF8 = os.fsdecode(b"a\xffb")
# Watermarks that the host's disk does not reach, for a run whose status must
# not say how full it is.
_OUT_OF_REACH = (
    "[cleanup.pressure]\nenter_percent = 99\nexit_percent = 98\n"
    "[cleanup.critical]\nenter_percent = 100\nexit_percent = 99\n"
)


def _command(
    home: Path, *argv: str, encoding: str = "utf-8"
) -> subprocess.CompletedProcess[str]:
    """Run the console script with a private home and a strict output encoding.

    Returns
    -------
    subprocess.CompletedProcess[str]
        The finished process.
    """
    script = str(Path(sys.executable).parent / "rust-cleanup")
    environment = {"PATH": "/usr/bin:/bin", "HOME": str(home)}
    environment["PYTHONIOENCODING"] = f"{encoding}:strict"
    for kind in ("config", "state", "runtime"):
        if not (home / kind).exists():
            (home / kind).mkdir(mode=0o700, parents=True)
        variable = "RUNTIME_DIR" if kind == "runtime" else f"{kind.upper()}_HOME"
        environment[f"XDG_{variable}"] = str(home / kind)
    return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - the argument vector is the test's own.
        [script, *argv],
        env=environment,
        capture_output=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )


def _workspace(root: Path) -> None:
    """Make a workspace whose target is old enough to delete."""
    target = root / "target"
    target.mkdir(parents=True)
    (root / "Cargo.toml").write_text("[workspace]\n", encoding="utf-8")
    (target / "CACHEDIR.TAG").write_text(CACHEDIR_TAG, encoding="utf-8")
    (target / "artefact").write_text("built", encoding="utf-8")
    long_ago = time.time() - 30 * 24 * 60 * 60
    for entry in (*root.rglob("*"), root):
        os.utime(entry, (long_ago, long_ago))


@pytest.mark.parametrize(("name", "in_utf8"), NAMES)
@pytest.mark.parametrize("encoding", ["utf-8", "ascii"])
def test_a_dry_run_shows_every_line_and_the_summary(
    tmp_path: Path, encoding: str, name: bytes, in_utf8: str
) -> None:
    """The preview exits 0 and names the candidate on one line."""
    work = tmp_path / "work"
    _workspace(work / os.fsdecode(name))
    shown = in_utf8 if encoding == "utf-8" else in_utf8.replace("\u00e9", r"\xe9")

    done = _command(tmp_path / "home", "--dry-run", str(work), encoding=encoding)

    assert done.returncode == 0, done.stderr
    assert f": {work}/{shown}/target\n" in done.stdout, done.stdout
    assert "Would delete 1 of 1 target directories\n" in done.stdout, done.stdout


@pytest.mark.parametrize("kept", ["plain", "protected", "omitted"])
def test_a_real_run_still_reports_what_it_deleted(tmp_path: Path, kept: str) -> None:
    """Deleting then naming an unwritable path must not lose the summary."""
    work = tmp_path / "work"
    doomed = work / (NOT_UTF8 if kept == "plain" else "old")
    _workspace(doomed)
    if kept == "protected":
        _workspace(work / NOT_UTF8)
        os.utime(work / NOT_UTF8 / "target" / "artefact")
    if kept == "omitted":
        (work / NOT_UTF8 / "target").mkdir(parents=True)
    config = tmp_path / "home/config/rust-cleanup/config.toml"
    config.parent.mkdir(mode=0o700, parents=True)
    config.write_text(_OUT_OF_REACH, encoding="utf-8")

    done = _command(tmp_path / "home", "--verbose", str(work))

    assert not (doomed / "target").exists(), "the old target is deleted"
    assert done.returncode == 0, done.stderr
    assert "Deleted 1 of " in done.stdout, done.stdout
    assert (r"a\xffb/target" in done.stdout) is (kept != "plain"), done.stdout


@pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
def test_a_stopped_removal_is_named_and_so_is_its_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both the finished line and the error line show the holding directory."""
    work = tmp_path / "work"
    holding = stop_after_two_moves(make_target(work / NOT_UTF8 / "a\nb"), monkeypatch)
    shown = str(holding).replace(NOT_UTF8, r"a\xffb").replace("\n", r"\n")
    previewed = _command(tmp_path / "home", "--dry-run", str(work))
    (holding / "doc").chmod(0)
    try:
        failed = _command(tmp_path / "home", str(work))
    finally:
        (holding / "doc").chmod(0o700)

    assert f"Would finish a stopped removal: {shown}\n" in previewed.stdout, (
        previewed.stderr
    )
    assert f"Error deleting {shown}: " in failed.stderr, failed.stderr


@requires_ext4
def test_trust_output_names_what_it_recorded_and_refused(tmp_path: Path) -> None:
    """Both of ``--trust-output``'s lines stay writable."""
    output, home = tmp_path / NOT_UTF8, tmp_path / "home"
    output.mkdir()
    ext4_or_skip(output)

    recorded = _command(home, "--trust-output", str(output))
    (home / "state").rename(home / "gone")
    (home / "state").touch()
    refused = _command(home, "--trust-output", str(output))

    line = f"verified output: {tmp_path}/a\\xffb\n"
    assert recorded.stdout == f"Recorded {line}", recorded.stderr
    assert f"Error: cannot record {line}" in refused.stderr, refused.stderr


@pytest.mark.parametrize(
    ("config", "starts"),
    [
        pytest.param(None, "Error: Path does not exist: ", id="scan-path"),
        pytest.param("[", "Error: invalid rust-cleanup", id="config"),
        pytest.param('[scan]\nroots=["HERE/a\\nb/x"]', "rust-cleanup: skip", id="skip"),
    ],
)
def test_a_message_on_stderr_keeps_a_path_on_one_line(
    tmp_path: Path, config: str | None, starts: str
) -> None:
    """A newline in a path does not split the message."""
    named = tmp_path / "a\nb"
    if config:
        named.write_text(config.replace("HERE", str(tmp_path)), encoding="utf-8")
    option = ["--config"] if config else []

    done = _command(tmp_path / "home", "--dry-run", *option, str(named))

    found = [line for line in done.stderr.splitlines() if line.startswith(starts)]
    assert len(found) == 1, done.stderr
    assert r"a\nb" in found[0], found[0]


def test_a_log_message_keeps_a_path_on_one_line() -> None:
    """Warnings and filesystem decisions reach standard error through logging."""
    stream = io.StringIO()
    configure_logging(stream)

    log_warning("Warning: no room to hold /a\nb")

    assert stream.getvalue() == "Warning: no room to hold /a\\nb\n", "one line"
