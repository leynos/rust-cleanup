"""One isolated dry-run invocation shared by the metrics contracts.

The CLI suites all need the same arrangement: one cache-marked target, free
space pinned so the retention mode does not depend on the runner, build
ownership scripted as inactive, and optionally a recording sender in place of
the UDP adapter. Keeping it here means the contracts differ only in what they
assert, not in the run they assert against.
"""

import contextlib
import typing as typ
from unittest import mock

from conftest import InactiveBuilds

from rust_cleanup import cli, metrics, sweep
from rust_cleanup.active_build import ProcActiveBuildDetector

if typ.TYPE_CHECKING:
    from pathlib import Path

    from metrics_support import RecordingSender

# Free space that selects normal mode under the default watermarks. A runner
# past the default pressure threshold would otherwise pin a different mode and
# with it a different sweep.
_DRY_RUN_USAGE_PERCENT = 50.0


def run_dry_sweep(tmp_path: Path, *, sender: RecordingSender | None = None) -> int:
    """Run one dry sweep with the host's usage, builds, and sender replaced.

    When ``sender`` is given, only the UDP sender is replaced, so the
    composition under test is still the journal sink and the export together.

    The caller supplies the targets it wants walked, so a suite can arrange
    the exact tree its assertions describe.

    Parameters
    ----------
    tmp_path : Path
        Root directory the sweep walks.
    sender : RecordingSender | None, default=None
        Sender to publish through, or ``None`` to keep the default one.

    Returns
    -------
    int
        The exit status the command line reported.
    """
    with contextlib.ExitStack() as stack:
        stack.enter_context(
            mock.patch.object(
                sweep, "usage_percent", return_value=_DRY_RUN_USAGE_PERCENT
            )
        )
        stack.enter_context(
            mock.patch.object(
                ProcActiveBuildDetector, "snapshot", return_value=InactiveBuilds()
            )
        )
        if sender is not None:
            # Replace the resolved sender, so the composition still builds the
            # journal sink and the export together and only the UDP path is faked.
            stack.enter_context(
                mock.patch.object(metrics, "_resolved_sender", return_value=sender)
            )
        return cli.main([
            "--dry-run",
            "--config",
            str(tmp_path / "missing.toml"),
            str(tmp_path),
        ])
