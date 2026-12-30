"""Exercise the waiting caller; the existing driver owns pidfds and fallback."""

import contextlib
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - fixed timeout type.
import time
import typing as typ
from pathlib import Path
from unittest import mock

import cargo_witness_group_cases as groups
import cargo_witness_process as fixture
import cargo_witness_support as support
import test_cargo_witness_running as waiting
from held_process import nested

from rust_cleanup.reclaim import BuildStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from multiprocessing.connection import Connection


@contextlib.contextmanager
def arranged(
    process: object, root: Path, observation: mock.Mock
) -> cabc.Generator[None]:
    """Replace only external observation/creation ports of the actual waiting case.

    For example, a fixed owned Python child substitutes for launching Cargo.

    Yields
    ------
    None
        The caller remains responsible for communication and final teardown.
    """
    crate = mock.Mock(path=root, start=mock.Mock(return_value=process))
    detector = mock.Mock()
    detector.detect.configure_mock(side_effect=[BuildStatus.FREE, BuildStatus.ACTIVE])
    with (
        mock.patch.multiple(
            support,
            require=mock.Mock(),
            probe_crate=mock.Mock(return_value=contextlib.nullcontext(crate)),
            read_until_waiting=observation,
        ),
        mock.patch.object(waiting.holding, "present_locks", return_value=[]),
        mock.patch.object(waiting, "held", return_value=contextlib.nullcontext()),
        mock.patch.object(
            waiting.ProcActiveBuildDetector, "snapshot", return_value=detector
        ),
    ):
        yield


def invoke() -> None:
    """Invoke the fixed waiting case; for example, with an arranged Python child."""
    waiting.test_the_detector_sees_a_build_that_waits_for_held_locks({"cargo": "owned"})


def run(connection: Connection, fault: str) -> None:
    """Observe teardown before fallback; a missing retirement receipt fails."""
    original_leaf = groups._leaf
    selected = [0]

    def leaf(process: subprocess.Popen[bytes]) -> int:
        """Remember the driver's original unreaped child for a read-only check.

        Returns
        -------
        int
            Its fixed descendant PID, still owned by the existing driver.
        """
        selected[0] = original_leaf(process)
        return selected[0]

    def exercise(process: subprocess.Popen[bytes], _case: str, receipt: dict) -> None:
        """Call the repaired witness and observe outcomes before fallback."""
        fixture.wait_exited(process, 2)
        stream = process.stdout
        _invoke_case(process, fault, receipt)
        receipt["caller_reaped_leader"] = process.returncode is not None
        # The fixed driver owns one merged output pipe and no input pipe.
        receipt["caller_closed_pipes"] = stream is not None and stream.closed
        deadline = time.monotonic() + 1
        while (
            outcome := os.waitid(
                os.P_PID, selected[0], os.WEXITED | os.WNOHANG | os.WNOWAIT
            )
        ) is None and time.monotonic() < deadline:
            time.sleep(0.005)
        receipt["caller_killed_descendant"] = (
            outcome is not None
            and outcome.si_code == os.CLD_KILLED
            and outcome.si_status == signal.SIGKILL
        )

    with (
        mock.patch.object(groups, "_leaf", leaf),
        mock.patch.object(groups, "_exercise", exercise),
    ):
        groups.run(connection, "closed" if fault == "nested" else "pipe")


def _invoke_case(process: subprocess.Popen[bytes], fault: str, receipt: dict) -> None:
    """Drive a nested command or the original waiting case."""
    if fault == "nested":
        crate = mock.Mock(path=Path.cwd(), _launch=mock.Mock(return_value=process))
        nested(crate, "clean")
    else:
        observation = mock.Mock(return_value=(True, b"waiting"))
        if fault == "observation":
            observation.configure_mock(side_effect=ValueError("observation failed"))
        with (
            arranged(process, Path.cwd(), observation),
            mock.patch.object(support, "DEADLINE_SECONDS", 0.05),
        ):
            try:
                invoke()
            except (ValueError, subprocess.TimeoutExpired) as error:
                receipt["error"] = type(error).__name__
