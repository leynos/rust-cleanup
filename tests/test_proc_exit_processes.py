"""The same contracts against real processes and the kernel's own entries.

Each case snapshots a table holding links to only the processes it made, so
that nothing else running on the host reaches the verdict.
"""

import contextlib
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - makes real processes to inspect.
import sys
import time
import typing as typ
from pathlib import Path

from conftest import make_target
from proc_exit_support import skip_unless_refused

from rust_cleanup.active_build import BuildStatus, ProcActiveBuildDetector

if typ.TYPE_CHECKING:
    import collections.abc as cabc

DEADLINE_SECONDS = 30.0
# Name this process, say so, and then do what follows.
_NAMED = "import os, sys\nopen('/proc/self/comm', 'w').write(sys.argv[1])\n"
_SLEEP = "import time\ntime.sleep(60)\n"
_SAY = "print(os.getpid(), flush=True)\n"


@contextlib.contextmanager
def _started(
    program: str, name: str, cwd: Path
) -> cabc.Generator[tuple[subprocess.Popen[str], str]]:
    """Run ``program`` under ``name``, yielding the process and its first line.

    The process is left unreaped until the block ends.

    Yields
    ------
    tuple[subprocess.Popen[str], str]
        The process and the first line written.
    """
    process = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - the program is the test's own.
        [sys.executable, "-c", _NAMED + program, name],
        cwd=cwd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None, "no pipe"
        yield process, process.stdout.readline()
    finally:
        process.kill()
        process.wait(DEADLINE_SECONDS)


def _await_state(pid: int, state: str) -> None:
    """Wait until the main thread of ``pid`` reports ``state``."""
    end = time.monotonic() + DEADLINE_SECONDS
    stat = Path(f"/proc/{pid}/stat")
    while stat.read_text(encoding="utf-8").rpartition(")")[2].split()[0] != state:
        assert time.monotonic() < end, f"process never reached state {state}"
        time.sleep(0.01)


def _snapshot(tmp_path: Path, *pids: int) -> ProcActiveBuildDetector:
    """Snapshot a table of links to ``pids``.

    Returns
    -------
    ProcActiveBuildDetector
        The snapshot.
    """
    table = tmp_path / "proc"
    table.mkdir(parents=True)
    for pid in pids:
        (table / str(pid)).symlink_to(f"/proc/{pid}")
    return ProcActiveBuildDetector.snapshot(table)


def test_an_unreaped_build_protects_nothing(tmp_path: Path) -> None:
    """A zombie is a real exited process, still listed under its name."""
    target = make_target(tmp_path, "crate", 1)

    with _started(_SAY, "cargo", target.parent) as (process, _line):
        pid = process.pid
        _await_state(pid, "Z")
        detector = _snapshot(tmp_path, pid)

    assert detector.detect(target) is BuildStatus.FREE, "a zombie kept the target"


def test_a_main_thread_that_left_its_workers_stays_uncertain(tmp_path: Path) -> None:
    """The process reads as a zombie while another thread can still write."""
    target = make_target(tmp_path, "crate", 1)
    program = (
        "import ctypes, threading, time\n"
        "threading.Thread(target=time.sleep, args=(60,)).start()\n"
        f"{_SAY}"
        "ctypes.CDLL(None).pthread_exit(None)\n"
    )

    with _started(program, "cargo", target.parent) as (process, _line):
        pid = process.pid
        _await_state(pid, "Z")
        detector = _snapshot(tmp_path, pid)

    assert detector.detect(target) is BuildStatus.UNCERTAIN, "its worker was missed"


def test_a_worker_that_execs_after_the_main_thread_left_stays_uncertain(
    tmp_path: Path,
) -> None:
    """The new program takes the ended leader's id and start time."""
    target = make_target(tmp_path, "crate", 1)
    removed = tmp_path / "removed"
    removed.mkdir()
    after = _NAMED + "print('ran', flush=True)\n" + _SLEEP
    program = (
        "import ctypes, threading\n"
        "def replace():\n"
        "    sys.stdin.readline()\n"
        f"    os.execv(sys.executable, [sys.executable, '-c', {after!r}, 'cargo'])\n"
        "threading.Thread(target=replace).start()\n"
        f"{_SAY}"
        "ctypes.CDLL(None).pthread_exit(None)\n"
    )

    with _started(program, "cargo", removed) as (process, _line):
        pid = process.pid
        _await_state(pid, "Z")
        removed.rmdir()
        before = _snapshot(tmp_path / "before", pid).detect(target)
        print("go", file=process.stdin, flush=True)
        assert process.stdout is not None, "no pipe"
        assert process.stdout.readline() == "ran\n", "the worker did not exec"
        answer = _snapshot(tmp_path / "after", pid).detect(target)

    assert before is BuildStatus.UNCERTAIN, "its worker was missed"
    assert answer is BuildStatus.UNCERTAIN, "the new program was taken for exited"


def test_a_build_with_a_removed_cwd_stays_uncertain(tmp_path: Path) -> None:
    """A live process whose directory is gone is not an exited one."""
    target = make_target(tmp_path, "crate", 1)
    removed = tmp_path / "removed"
    removed.mkdir()

    with _started(_SAY + _SLEEP, "cargo", removed) as (process, _line):
        pid = process.pid
        removed.rmdir()
        detector = _snapshot(tmp_path, pid)

    assert detector.detect(target) is BuildStatus.UNCERTAIN, "taken for exited"


def test_a_real_name_cut_inside_a_character_is_read(tmp_path: Path) -> None:
    """The kernel keeps such a name as the bytes it was cut to."""
    for name, status in (
        (b"x" * 14 + b"\xc3", BuildStatus.FREE),
        (b"cargo-abcdefgh\xc3", BuildStatus.ACTIVE),
    ):
        case = tmp_path / status.name
        target = make_target(case, "crate", 1)
        program = f"open('/proc/self/comm', 'wb').write({name!r})\n{_SAY}{_SLEEP}"

        with _started(program, "python", target.parent) as (process, _line):
            pid = process.pid
            assert Path(f"/proc/{pid}/comm").read_bytes() == name + b"\n", "renamed"
            detector = _snapshot(case, pid)

        assert detector.detect(target) is status, f"{name!r} was misjudged"


def test_a_child_of_an_exited_cargo_is_found_in_its_own_right(tmp_path: Path) -> None:
    """A compiler outlives the Cargo that started it and still protects."""
    target = make_target(tmp_path, "crate", 1)
    child = _NAMED + _SAY + _SLEEP
    program = (
        "import subprocess\n"
        f"subprocess.Popen([sys.executable, '-c', {child!r}, 'rustc'])\n"
        "os._exit(0)\n"
    )

    with _started(program, "cargo", target.parent) as (process, line):
        parent = process.pid
        rustc = int(line)
        try:
            _await_state(parent, "Z")
            detector = _snapshot(tmp_path, parent, rustc)
        finally:
            os.kill(rustc, signal.SIGKILL)

    assert detector.detect(target) is BuildStatus.ACTIVE, "the orphan was missed"


def test_a_live_build_that_is_not_dumpable_stays_uncertain(tmp_path: Path) -> None:
    """Its ``environ`` is refused as an exiting one's is, but it has memory."""
    target = make_target(tmp_path, "crate", 1)
    # PR_SET_DUMPABLE is option 4.
    program = f"import ctypes\nctypes.CDLL(None).prctl(4, 0)\n{_SAY}{_SLEEP}"
    pauses: list[float] = []

    with _started(program, "cargo", target.parent) as (process, _line):
        environ = f"/proc/{process.pid}/environ"
        skip_unless_refused(Path(environ))
        table = tmp_path / "proc"
        table.mkdir()
        (table / str(process.pid)).symlink_to(f"/proc/{process.pid}")
        detector = ProcActiveBuildDetector.snapshot(table, sleep=pauses.append)

    assert detector.detect(target) is BuildStatus.UNCERTAIN, "taken for exited"
    assert not pauses, f"the snapshot waited for a live process: {pauses}"
