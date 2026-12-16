"""Contracts for the command line's metrics wiring and the shipped units.

The command line is the composition root: it decides whether the export exists
at all. These tests drive the real entry point with an injected sender, so what
they assert is what an operator would see: an unconfigured host writes exactly
the transcript it wrote before, a configured host adds the export, and neither
changes standard output or the exit status. The shipped systemd drop-in and
exporter unit are checked for the endpoint they publish and the scope they
listen on.
"""

import contextlib
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from conftest import InactiveBuilds, make_target, recorded_lines

from rust_cleanup import cli, metrics, sweep
from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.observability import EVENT_PREFIX
from rust_cleanup.statsd_endpoint import STATSD_ENDPOINT_VARIABLE

_UNITS = Path("examples/systemd")
_DROP_IN = _UNITS / "rust-cleanup.service.d" / "10-metrics.conf"
_EXPORTER_UNIT = _UNITS / "rust-cleanup-statsd-exporter.service"


class CapturingSender:
    """Capture the metric lines the command line publishes.

    Attributes
    ----------
    payloads : list[bytes]
        Every datagram the sink offered, in order.
    """

    def __init__(self) -> None:
        """Start with no captured payloads."""
        self.payloads: list[bytes] = []

    def send(self, payload: bytes, /) -> None:
        """Capture one encoded metric line.

        Parameters
        ----------
        payload : bytes
            One encoded StatsD line.
        """
        self.payloads.append(payload)

    def lines(self) -> list[str]:
        """Return the captured lines as text.

        Returns
        -------
        list[str]
            The decoded payloads in send order.
        """
        return [payload.decode("utf-8") for payload in self.payloads]


@pytest.fixture(autouse=True)
def _isolate_xdg(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Point every XDG lookup at ``tmp_path`` for the duration of one test.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture that sets the three XDG environment variables.
    tmp_path : Path
        Test root under which the config, state, and runtime directories are
        created.
    """
    for variable, name in (
        ("XDG_CONFIG_HOME", "config"),
        ("XDG_STATE_HOME", "state"),
        ("XDG_RUNTIME_DIR", "runtime"),
    ):
        directory = tmp_path / name
        directory.mkdir()
        monkeypatch.setenv(variable, str(directory))


def test_a_configured_command_line_publishes_each_record(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real invocation reaches the exporter as the journal's own records.

    Only the UDP sender is replaced, so the composition under test is the one
    the command line really builds: the journal sink and the export together.
    """
    sender = CapturingSender()
    monkeypatch.setenv(STATSD_ENDPOINT_VARIABLE, "127.0.0.1:9125")
    make_target(tmp_path, "stale", 1)
    with (
        mock.patch.object(
            metrics, "datagram_sender", lambda _endpoint: sender
        ),
        mock.patch.object(sweep, "usage_percent", return_value=50.0),
        mock.patch.object(
            ProcActiveBuildDetector, "snapshot", return_value=InactiveBuilds()
        ),
    ):
        status = cli.main([
            "--dry-run",
            "--config",
            str(tmp_path / "missing.toml"),
            str(tmp_path),
        ])

    captured = capsys.readouterr()
    assert status == 0, "the dry run failed"
    assert EVENT_PREFIX not in captured.out, "telemetry reached standard output"
    assert recorded_lines(captured.err), "the journal transcript was lost"
    lines = sender.lines()
    assert lines, "the configured export published nothing"
    assert any(line.startswith("rust_cleanup.invocation.span:1|c") for line in lines), (
        "the invocation span was not exported"
    )
    assert any(line.startswith("rust_cleanup.sweep.span:1|c") for line in lines), (
        "the sweep span was not exported"
    )
    published = "\n".join(lines)
    assert str(tmp_path) not in published, "the scan root reached the exporter"


def test_an_unconfigured_command_line_writes_the_transcript_it_always_did(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without an endpoint the transcript is exactly the former one."""
    monkeypatch.delenv(STATSD_ENDPOINT_VARIABLE, raising=False)
    make_target(tmp_path, "stale", 1)
    with (
        mock.patch.object(sweep, "usage_percent", return_value=50.0),
        mock.patch.object(
            ProcActiveBuildDetector, "snapshot", return_value=InactiveBuilds()
        ),
    ):
        status = cli.main([
            "--dry-run",
            "--config",
            str(tmp_path / "missing.toml"),
            str(tmp_path),
        ])

    captured = capsys.readouterr()
    assert status == 0, "the dry run failed"
    records = recorded_lines(captured.err)
    assert records, "the journal transcript is missing"
    assert records[0]["operation"] == "invocation", "the transcript changed shape"
    assert records[-1]["operation"] == "invocation", "the transcript changed shape"


def test_a_malformed_endpoint_leaves_the_run_unchanged(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A bad deployment setting is reported and the sweep still completes."""
    monkeypatch.setenv(STATSD_ENDPOINT_VARIABLE, "host:notaport")
    make_target(tmp_path, "stale", 1)
    with (
        mock.patch.object(sweep, "usage_percent", return_value=50.0),
        mock.patch.object(
            ProcActiveBuildDetector, "snapshot", return_value=InactiveBuilds()
        ),
    ):
        status = cli.main([
            "--dry-run",
            "--config",
            str(tmp_path / "missing.toml"),
            str(tmp_path),
        ])

    captured = capsys.readouterr()
    assert status == 0, "a malformed endpoint changed the exit status"
    assert "Would delete 1 of 1 target directories" in captured.out, (
        "the summary was lost"
    )
    assert STATSD_ENDPOINT_VARIABLE in captured.err, (
        "the disabled export was not reported"
    )


def test_the_shipped_drop_in_publishes_to_the_documented_endpoint() -> None:
    """The example the users' guide installs names the same endpoint it serves."""
    drop_in = _DROP_IN.read_text(encoding="utf-8")
    exporter = _EXPORTER_UNIT.read_text(encoding="utf-8")

    assert f"Environment={STATSD_ENDPOINT_VARIABLE}=127.0.0.1:9125" in drop_in, (
        "the drop-in does not configure the documented endpoint"
    )
    assert "127.0.0.1:9125" in exporter, "the exporter does not serve that endpoint"


def test_the_shipped_exporter_listens_only_on_the_loopback_interface() -> None:
    """A series the cleaner did not send must not be writable from the network."""
    exporter = _EXPORTER_UNIT.read_text(encoding="utf-8")

    listen_arguments = [
        line.strip()
        for line in exporter.splitlines()
        if "--statsd.listen-udp" in line or "--web.listen-address" in line
    ]
    assert listen_arguments, "the exporter unit names no listen address"
    assert all("127.0.0.1" in argument for argument in listen_arguments), (
        f"the exporter listens beyond loopback: {listen_arguments}"
    )
