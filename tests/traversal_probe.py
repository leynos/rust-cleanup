"""Explicit child-only traversal witness; permanent audit hooks end here."""

import os
import signal
import time
import traceback
from collections import deque
from pathlib import Path

from matrix_contract import require
from traversal_child import source_pins, write_report
from traversal_schedule import run as run_schedule
from traversal_veto import run as run_veto

from rust_cleanup.artefact_vocabulary import GroupLayout


def _source(home: Path, mode: str, layout: str) -> dict:
    """Run a fixed source schedule and retain bounded original failure facts.

    Returns
    -------
    dict
        The unchanged row; a source failure never writes a successful report.
    """
    try:
        run = run_veto if mode == "veto:mutate" else run_schedule
        pins = source_pins(loaded=True)
        row = run(home, GroupLayout(layout), mode)
        require(pins == source_pins(loaded=True), "traversal imports changed")
        return row | {"sources": pins}
    except BaseException as error:
        frames = deque(traceback.walk_tb(error.__traceback__), maxlen=12)
        try:
            write_report(
                home / "failure.json",
                {
                    "exception": type(error).__name__,
                    "arguments": [
                        arg[:512] if isinstance(arg, str) else "bounded"
                        for arg in error.args[:4]
                    ],
                    "frames": [[frame.f_code.co_name, line] for frame, line in frames],
                },
            )
        except BaseException as evidence_error:  # ruff: ignore[catch-exception-or-base-exception] - secondary diagnostic failure must preserve original cancellation.
            # Evidence failure must not replace the original source failure or
            # cancellation. Keep the diagnostic bounded and free of paths.
            error.add_note(
                "failure evidence unavailable: " + type(evidence_error).__name__
            )
        raise


def _held_descendant(home: Path) -> None:
    """Keep a same-group child until the driver's real retirement signal."""
    child = os.fork()
    if child == 0:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        time.sleep(60)
        os._exit(0)

    def reap(_signum: int, _frame: object) -> None:
        """Reap the owned descendant after the driver's group signal.

        Raises
        ------
        SystemExit
            After the owned descendant has actually been reaped.
        """
        os.waitpid(child, 0)
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, reap)
    (home / "timeout-ready").write_text(f"{os.getpid()} {child}", encoding="ascii")
    time.sleep(60)


def _driver(home: Path, mode: str, layout: str) -> dict:
    """Exercise the fixed driver's failure, flooding and report controls.

    Returns
    -------
    dict
        A tiny successful control, except when overflow is deliberately planted.

    Raises
    ------
    ValueError
        For the directed early-failure control.
    """
    if mode == "driver-timeout":
        _held_descendant(home)
    if mode == "driver-fail":
        message = "directed probe failure"
        raise ValueError(message)
    if mode == "driver-flood":
        for _ in range(128):
            os.write(1, b"x" * 65536)
            os.write(2, b"x" * 65536)
    report = {
        "layout": layout,
        "mode": mode,
        "inherited_addopts": os.environ.get("PYTEST_ADDOPTS"),
        "pid": os.getpid(),
    }
    if mode == "driver-overflow":
        report["overflow"] = "x" * (1024 * 1024)
    return report


def test_owned_traversal_probe() -> None:
    """Exercise the declared source row, writing one bounded result."""
    home = Path(os.environ["RUST_CLEANUP_TRAVERSAL_HOME"])
    mode = os.environ["RUST_CLEANUP_TRAVERSAL_MODE"]
    layout = os.environ["RUST_CLEANUP_TRAVERSAL_LAYOUT"]
    run = _driver if mode.startswith("driver-") else _source
    write_report(home / "report.json", run(home, mode, layout))
