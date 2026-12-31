"""Check the lease launcher's standard streams in process and end to end.

Exercise ``write_units`` and ``write_diagnostic`` in ``rust_cleanup.lease_streams``,
``rust_cleanup.lease_workload``, and the installed ``rust-cleanup-lease`` command.
The ``--print-units`` output preserves the bytes of non-UTF-8 names. Missing or
closed standard error drops diagnostics, and a broken stream is closed.
A refusal keeps its status even when its single line cannot be written.
Unleased builds retain their locks and no lock file becomes a standard stream.
"""

import contextlib
import io
import itertools
import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs the installed launcher without a shell.
import sys
import typing as typ
from pathlib import Path

import cargo_resolution_support as cargo
import pytest
from hypothesis import given
from hypothesis import strategies as st

from rust_cleanup import lease_workload
from rust_cleanup.lease_streams import write_diagnostic, write_units

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# Every non-empty choice of the standard descriptors to start without.
_CLOSING = ("0<&-", "1>&-", "2>&-")
_SUBSETS = [s for n in (1, 2, 3) for s in itertools.combinations((0, 1, 2), n)]
# The bytes of a name that can stand on one line: any but NUL and newline.
_NAMES = st.lists(st.integers(1, 255).filter(lambda byte: byte != 10)).map(bytes)

# A workspace name that is not UTF-8, and its stub ``cargo``, which records
# whether a cleaner could take the tree while it runs.
NAME = os.fsdecode(b"a\xffb")
_STUB = """#!{python}
import json, os
from pathlib import Path

# Read before anything else is opened.
held = [f"/proc/self/fd/{{n}}" for n in range(3)]
held = [os.readlink(link) if os.path.lexists(link) else None for link in held]
Path({state!r}, "descriptors").write_text(json.dumps(held))
from rust_cleanup.lease_registry import LeaseRegistry

tried = LeaseRegistry(Path({state!r}, "rust-cleanup", "leases")).try_exclusive(
    Path({tree!r})
)
Path({state!r}, "seen").write_text(tried[0].name)
"""


# Reproduce an inheritable import-time open independently of the Python build.
# Keep the caller's actual streams as the expected values for every other slot.
_OCCUPY = """
import json, os, runpy, sys
from unittest import mock

missing = json.loads(sys.argv[1])
original = [
    None if n in missing else os.readlink(f"/proc/self/fd/{n}") for n in range(3)
]
source = os.open(sys.executable, os.O_RDONLY)
for number in missing:
    os.dup2(source, number)
    os.set_inheritable(number, True)
if source not in missing:
    os.close(source)
def check_slots():
    for number in missing:
        assert os.get_inheritable(number)
        assert os.path.samestat(os.fstat(number), os.stat(sys.executable))

check_slots()
from rust_cleanup import lease_workload
handover = lease_workload.keep_standard_descriptors_open
def checked_handover():
    check_slots()
    handover()
with open(sys.argv[2], "w", encoding="utf-8") as stream:
    json.dump(original, stream)
sys.argv = sys.argv[3:]
with mock.patch.object(
    lease_workload, "keep_standard_descriptors_open", checked_handover
):
    runpy.run_path(sys.argv[0], run_name="__main__")
"""


# Inspect the shell workload before starting the Python busy-lock witness.
_STREAM_PROBE = r"""#!/bin/sh
set -eu
for number in 0 1 2; do
    destination=$(/usr/bin/readlink "/proc/$$/fd/$number")
    printf '%s\n' "$destination" >> "$0.links"
done
IFS= read -r line || line=absent
printf '%s\n' "$line" > "$0.input"
printf 'workload-output\n'
printf 'workload-error\n' >&2
exec "$0.py" "$@"
"""


# Start the command with descriptor 2 closed, so ``sys.stderr`` is ``None``.
_NO_STDERR = ("/bin/sh", "-c", 'exec "$@" 2>&-', "sh")
# The launcher starts in the workspace, so the journal is written there.
_UNLEASED = ("--unleased-on-refusal", "journal", "--")


class _Streams(typ.NamedTuple):
    """Stream destinations and optional workload traffic for the launcher."""

    stdout: int = subprocess.PIPE
    stderr: int = subprocess.PIPE
    probe: bool = False


_CAPTURE = _Streams()


def _launch(
    tmp_path: Path,
    *words: str,
    streams: _Streams = _CAPTURE,
    under: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[bytes]:
    """Run the launcher from a workspace whose name is not UTF-8.

    Returns
    -------
    subprocess.CompletedProcess[bytes]
        The finished process.
    """
    workspace = cargo.make_workspace(tmp_path / NAME)
    state, tools = tmp_path / "state", tmp_path / "bin"
    state.mkdir(exist_ok=True)
    tools.mkdir(exist_ok=True)
    code = _STUB.format(
        python=sys.executable, state=str(state), tree=str(workspace / "target")
    )
    if streams.probe:
        (tools / "cargo.py").write_text(code, encoding="utf-8")
        (tools / "cargo.py").chmod(0o700)
        code = _STREAM_PROBE
    (tools / "cargo").write_text(code, encoding="utf-8")
    (tools / "cargo").chmod(0o700)
    search = f"{tools}{os.pathsep}{os.environ['PATH']}"
    variables = {"XDG_STATE_HOME": str(state), "PYTHONIOENCODING": "utf-8:strict"}
    launcher = str(Path(sys.executable).with_name("rust-cleanup-lease"))
    command = [*under, launcher, *words]
    return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - the launcher and fixed words.
        command,
        cwd=workspace,
        env=cargo.cargo_environment(tmp_path, PATH=search, **variables),
        input=b"workload-input\n" if streams.probe else None,
        stdout=streams.stdout,
        stderr=streams.stderr,
        check=False,
        timeout=60,
    )


@contextlib.contextmanager
def _broken_pipe() -> cabc.Generator[int]:
    """Yield a descriptor that every write fails on.

    Yields
    ------
    int
        The write end of a pipe with no reader.
    """
    read_end, write_end = os.pipe()
    os.close(read_end)
    try:
        yield write_end
    finally:
        os.close(write_end)


def _refused_build(tmp_path: Path) -> tuple[str, ...]:
    """Return a build whose refusal message names a file below the workspace.

    Returns
    -------
    tuple[str, ...]
        The command words, whose ``--config`` file cannot be read.
    """
    config = tmp_path / NAME / "broken.toml"
    config.parent.mkdir(parents=True)
    config.write_text("[", encoding="utf-8")
    return ("cargo", "--config", str(config), "build")


def test_print_units_writes_each_paths_own_bytes(tmp_path: Path) -> None:
    """A script gets the real path, not an escaped one."""
    done = _launch(tmp_path, "--print-units", "--", "cargo", "build")

    assert done.returncode == 0, done.stderr
    tree = tmp_path / NAME / "target"
    assert os.fsencode(tree) in done.stdout.split(b"\n"), done.stdout


@given(names=st.lists(_NAMES))
def test_units_are_written_as_their_own_bytes(names: list[bytes]) -> None:
    """One line each, in order, with nothing escaped."""
    stream = io.BytesIO()

    write_units([os.fsdecode(name) for name in names], stream)

    printed = stream.getvalue()
    assert printed == b"".join(name + b"\n" for name in names), printed


@pytest.mark.parametrize("closed", [False, True], ids=["none", "closed"])
def test_a_diagnostic_with_nowhere_to_go_is_dropped(
    capsys: pytest.CaptureFixture[str], *, closed: bool
) -> None:
    """It is lost, without raising or reaching standard output."""
    stream = io.StringIO() if closed else None
    if stream:
        stream.close()

    write_diagnostic("lost", stream)

    captured = capsys.readouterr()
    assert not captured.out + captured.err, captured


def test_a_diagnostic_closes_a_dead_stream() -> None:
    """Nothing is left buffered to fail again at exit."""
    with _broken_pipe() as dead:
        stream = os.fdopen(dead, "w", buffering=1, closefd=False)

        write_diagnostic("lost", stream)

    assert stream.closed, "the stream was left open"


def test_a_diagnostic_is_exactly_its_line() -> None:
    """A working stream gets the line and nothing else."""
    stream = io.StringIO()

    write_diagnostic("rust-cleanup-lease: starting", stream)

    assert stream.getvalue() == "rust-cleanup-lease: starting\n", stream.getvalue()


def test_descriptors_are_kept_open_before_the_exec(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The exec closes anything the step has not yet replaced."""
    order: list[str] = []
    for name in ("keep_standard_descriptors_open", "replace_process"):
        monkeypatch.setattr(
            lease_workload, name, lambda *_, name=name: order.append(name)
        )

    lease_workload.start_workload(("make", "lint"), dict(os.environ))

    assert order == ["keep_standard_descriptors_open", "replace_process"], order


def test_a_refusal_is_one_line_and_keeps_its_status_unwritten(tmp_path: Path) -> None:
    """A dead standard error changes nothing a caller can act on."""
    words = ("--", *_refused_build(tmp_path))

    done = _launch(tmp_path, *words)
    with _broken_pipe() as stderr:
        unwritten = _launch(tmp_path, *words, streams=_Streams(stderr=stderr))

    assert (done.returncode, unwritten.returncode) == (2, 2), done.stderr
    assert done.stderr.count(b"\n") == 1, done.stderr
    assert rb"/a\xffb/broken.toml" in done.stderr, done.stderr


@pytest.mark.parametrize("broken", [False, True], ids=["written", "unwritable"])
def test_an_unleased_start_builds_and_keeps_its_lock(
    tmp_path: Path, *, broken: bool
) -> None:
    """The build runs, and no cleaner can take its tree, message or not."""
    words = (*_UNLEASED, *_refused_build(tmp_path))

    with _broken_pipe() as dead:
        streams = _Streams(stderr=dead) if broken else _CAPTURE
        done = _launch(tmp_path, *words, streams=streams)

    assert done.returncode == 0, "the build was blocked"
    assert (tmp_path / "state" / "seen").read_text("utf-8") == "BUSY", (
        "the tree was not held"
    )


@pytest.mark.parametrize("dead", [False, True], ids=["read", "unwritable"])
def test_without_standard_error_nothing_reaches_standard_output(
    tmp_path: Path, *, dead: bool
) -> None:
    """A refusal keeps its status, and an unleased start still builds."""
    words = _refused_build(tmp_path)

    with _broken_pipe() as broken:
        stdout = broken if dead else subprocess.PIPE
        refused, built = (
            _launch(
                tmp_path,
                *before,
                *words,
                streams=_Streams(stdout=stdout),
                under=_NO_STDERR,
            )
            for before in (("--",), _UNLEASED)
        )

    assert not refused.stdout, refused.stdout
    assert not built.stdout, built.stdout
    assert (refused.returncode, built.returncode) == (2, 0), "a status changed"
    assert (tmp_path / "state" / "seen").read_text("utf-8") == "BUSY", "not held"


@pytest.mark.parametrize("unleased", [False, True], ids=["leased", "unleased"])
@pytest.mark.parametrize("occupied", [False, True], ids=["original", "occupied"])
@pytest.mark.parametrize("missing", [(), *_SUBSETS], ids=str)
def test_a_workload_never_gets_a_lock_as_a_standard_descriptor(
    tmp_path: Path, missing: tuple[int, ...], *, unleased: bool, occupied: bool
) -> None:
    """A missing one is the null device, and the lease is held elsewhere."""
    words = (
        (*_UNLEASED, *_refused_build(tmp_path))
        if unleased
        else ("--", "cargo", "build")
    )
    closing = " ".join(_CLOSING[number] for number in missing)
    under = ("/bin/sh", "-c", f'exec "$@" {closing}', "sh")

    caller = tmp_path / "caller.json"
    if occupied:
        under += (sys.executable, "-I", "-c", _OCCUPY, json.dumps(missing), str(caller))
    done = _launch(tmp_path, *words, under=under, streams=_Streams(probe=occupied))

    assert done.returncode == 0, done.stderr
    held = json.loads((tmp_path / "state" / "descriptors").read_text("utf-8"))
    if occupied:
        original = json.loads(caller.read_bytes())
        expected = [name or "/dev/null" for name in original]
        assert held == expected, held
        tools = tmp_path / "bin"
        assert (tools / "cargo.links").read_text().splitlines() == expected, held
        received = (tools / "cargo.input").read_bytes()
        assert received == (b"absent\n" if 0 in missing else b"workload-input\n"), held
        assert done.stdout == (b"" if 1 in missing else b"workload-output\n"), held
        assert (b"workload-error\n" in done.stderr) == (2 not in missing), held
    assert [held[number] for number in missing] == ["/dev/null"] * len(missing), held
    assert (tmp_path / "state" / "seen").read_text("utf-8") == "BUSY", "not held"


def test_print_units_with_no_standard_output_says_nothing(tmp_path: Path) -> None:
    """There is nowhere to write the units, which is not a failure."""
    under = ("/bin/sh", "-c", 'exec "$@" 1>&-', "sh")

    done = _launch(tmp_path, "--print-units", "--", "cargo", "build", under=under)

    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize("missing", [False, True])
def test_non_inheritable_stdout_at_handover(tmp_path: Path, *, missing: bool) -> None:
    """Repair a present stream that would close, retaining the real stderr."""
    prepare = f"""
import io, os, runpy, sys
assert sys.__stdout__ is not None
os.set_inheritable(1, False)
assert sys.__stderr__ is not None
sys.stderr = None if {missing} else io.StringIO()
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
    done = _launch(
        tmp_path,
        "--",
        "cargo",
        "build",
        under=(sys.executable, "-I", "-c", prepare),
        streams=_Streams(probe=True),
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == b"", "redirected output escaped"
    assert b"workload-error\n" in done.stderr, "caller lost standard error"
    links = (tmp_path / "bin/cargo.links").read_text().splitlines()
    assert links[1] == "/dev/null", links
    assert (tmp_path / "state/seen").read_text() == "BUSY", "not leased"
