"""Own the fixed Python traversal probe and its bounded structured report.

This is deliberately narrower than a general command runner. For example,
run_probe(home, "legacy", "observe") executes only traversal_probe.py, never a
caller-supplied executable. Unknown retirement retains the entire fixture.
"""

import contextlib
import hashlib
import json
import os
import signal
import stat
import subprocess  # ruff: ignore[suspicious-subprocess-import] - owns one fixed isolated Python probe.
import sys
import time
from pathlib import Path

from matrix_contract import require

REPORT_LIMIT = 1024 * 1024
_PROBE = Path(__file__).with_name("traversal_probe.py")


_TEST_MODULES = [
    "phase_claims",
    "phase_observer",
    "traversal_child",
    "traversal_probe",
    "traversal_observer",
    "traversal_schedule",
    "traversal_veto",
    "traversal_inputs",
    "traversal_fixtures",
]
_PRODUCERS = [
    "activity",
    "active_build",
    "artefact_preview",
    "group_batch",
    "group_execution",
    "deletion_checks",
    "discovery",
    "fallback_survey",
    "provenance",
    "provenance_store",
    "sweep",
    "sweep_discovery",
    "sweep_enrolment",
    "running_programs",
]


def source_pins(*, loaded: bool) -> dict[str, list[str]]:
    """Identify the observer and producer files used by this source schedule.

    Returns
    -------
    dict
        Resolved source and digest for each declared module. The child reads
        its module table, whereas the parent uses the checkout layout.
    """
    paths = {name: _PROBE.with_name(name + ".py") for name in _TEST_MODULES}
    package = _PROBE.parents[1] / "rust_cleanup"
    paths.update({
        "rust_cleanup." + name: package / (name + ".py") for name in _PRODUCERS
    })
    result = {}
    for name, expected in paths.items():
        actual = sys.modules[name].__file__ if loaded else str(expected)
        require(bool(actual), ("missing traversal module", name))
        path = Path(actual or "").resolve(strict=True)
        result[name] = [str(path), hashlib.sha256(path.read_bytes()).hexdigest()]
    return result


def check_sources(report: dict, expected: dict[str, list[str]]) -> None:
    """Reject a relocated module even if its bytes match the checkout."""
    require(report.pop("sources", None) == expected, "traversal child sources changed")
    require(source_pins(loaded=False) == expected, "traversal checkout changed")


def write_report(path: Path, report: dict) -> None:
    """Stream a bounded immutable report; overflow leaves an incomplete file.

    For example, a report larger than one MiB cannot acquire its final name.
    """
    partial = path.with_suffix(".partial")
    total = 0
    with partial.open("xb") as stream:
        for piece in json.JSONEncoder(ensure_ascii=True).iterencode(report):
            content = piece.encode("ascii")
            total += len(content)
            require(total <= REPORT_LIMIT, "traversal report overflow")
            stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    os.link(partial, path, follow_symlinks=False)
    partial.unlink()


def read_report(path: Path) -> dict:
    """Read at most the report limit, refusing links and non-regular files.

    Returns
    -------
    dict
        The one completed report, such as a source-only observation row.
    """
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        status = os.fstat(stream.fileno())
        require(stat.S_ISREG(status.st_mode), "traversal report is not regular")
        require(status.st_size <= REPORT_LIMIT, "traversal report overflow")
        content = stream.read(REPORT_LIMIT + 1)
        require(len(content) <= REPORT_LIMIT, "traversal report grew beyond limit")
    report = json.loads(content)
    require(isinstance(report, dict), "traversal report is not an object")
    return report


def absent(group: int) -> bool:
    """Query only; never signal a potentially reused group after reaping.

    Returns
    -------
    bool
        True only for ESRCH, rather than a permission or inspection failure.
    """
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return True
    return False


def _retire(process: subprocess.Popen[bytes]) -> None:
    """Signal only while the owned leader remains unreaped, then verify absence."""
    require(process.returncode is None, "probe was reaped before retirement")
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGTERM)
    time.sleep(0.1)
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=4)
    require(absent(process.pid), "probe group retirement is uncertain")


def _wait(process: subprocess.Popen[bytes], timeout: float) -> int:
    """Preserve the original timeout or cancellation if retirement also fails.

    Returns
    -------
    int
        The actual exit code after a bounded wait and absence query.
    """
    try:
        code = process.wait(timeout=timeout)
    except BaseException as primary:
        try:
            _retire(process)
        except BaseException as retirement:  # ruff: ignore[catch-exception-or-base-exception] - cleanup must retain the primary timeout or cancellation.
            primary.add_note(
                "probe retirement incomplete: " + type(retirement).__name__
            )
        raise
    require(absent(process.pid), "probe left a process group; retain its fixture")
    return code


def run_probe(home: Path, layout: str, mode: str, *, timeout: float = 30) -> dict:
    """Launch the fixed, Python-only probe with no inherited fixture selectors.

    Returns
    -------
    dict
        A bounded report only after actual zero exit and group absence.
    """
    pins = None if mode.startswith("driver-") else source_pins(loaded=False)
    home.mkdir(mode=0o700)
    private_home = home / "home"
    private_home.mkdir(mode=0o700)
    environment = {
        "PATH": os.defpath,
        "HOME": str(private_home),
        "LANG": "C.UTF-8",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "RUST_CLEANUP_TRAVERSAL_HOME": str(home),
        "RUST_CLEANUP_TRAVERSAL_LAYOUT": layout,
        "RUST_CLEANUP_TRAVERSAL_MODE": mode,
    }
    # The session option is required here; the existing Cuprum boundary cannot
    # establish an owned process group. Terminal output cannot accumulate.
    # Popen.__exit__ waits without our deadline. The explicit owner/reap
    # protocol is required by docs/execplans/marathon-4-2-2-traversals.md D4.
    # pylint: disable-next=consider-using-with
    process = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed executable and test file.
        [
            sys.executable,
            "-I",
            "-m",
            "pytest",
            "-q",
            "-s",
            "-o",
            "addopts=",
            "-o",
            "pythonpath=.",
            "-p",
            "pytest_bdd.plugin",
            f"--basetemp={home / 'pytest'}",
            str(_PROBE),
        ],
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    require(_wait(process, timeout) == 0, "traversal probe failed; retain its fixture")
    report = read_report(home / "report.json")
    require(report.get("layout") == layout, "traversal probe layout changed")
    require(report.get("mode") == mode, "traversal probe mode changed")
    if pins is not None:
        check_sources(report, pins)
    return report
