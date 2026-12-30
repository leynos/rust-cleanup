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
from pathlib import Path
from unittest import mock

import pytest
from conftest import recorded_lines
from metrics_invocation_support import run_dry_sweep
from metrics_support import RecordingSender, arrange_stale_target

from rust_cleanup import CleanupOutcome, cli
from rust_cleanup.observability import EVENT_PREFIX
from rust_cleanup.statsd_endpoint import STATSD_ENDPOINT_VARIABLE, StatsdEndpoint

_UNITS = Path("examples/systemd")
_DROP_IN = _UNITS / "rust-cleanup.service.d" / "10-metrics.conf"
_EXPORTER_UNIT = _UNITS / "rust-cleanup-statsd-exporter.service"
_EXAMPLE_ENDPOINT = "127.0.0.1:9125"


@pytest.fixture(autouse=True)
def _isolate_xdg(isolate_xdg: None) -> None:
    """Request the shared XDG isolation for every case in this module."""


def _published(lines: list[str]) -> str:
    """Return the published lines as one string for a leak assertion.

    Returns
    -------
    str
        The lines joined by newlines.
    """
    return "\n".join(lines)


def test_a_configured_command_line_publishes_each_record(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real invocation reaches the exporter as the journal's own records.

    Only the UDP sender is replaced, so the composition under test is the one
    the command line really builds: the journal sink and the export together.
    """
    sender = RecordingSender()
    monkeypatch.setenv(STATSD_ENDPOINT_VARIABLE, "127.0.0.1:9125")
    arrange_stale_target(tmp_path)

    status = run_dry_sweep(tmp_path, sender=sender)

    captured = capsys.readouterr()
    assert status == 0, "the dry run failed"
    assert EVENT_PREFIX not in captured.out, "telemetry reached standard output"
    assert recorded_lines(captured.err), "the journal transcript was lost"
    assert any(
        line.startswith("rust_cleanup.invocation.span:1|c") for line in sender.lines
    ), "the invocation span was not exported"
    assert any(
        line.startswith("rust_cleanup.sweep.span:1|c") for line in sender.lines
    ), "the sweep span was not exported"
    assert str(tmp_path) not in _published(sender.lines), (
        "the scan root reached the exporter"
    )


def test_an_unconfigured_command_line_writes_the_transcript_it_always_did(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without an endpoint the transcript is exactly the former one."""
    monkeypatch.delenv(STATSD_ENDPOINT_VARIABLE, raising=False)
    arrange_stale_target(tmp_path)

    status = run_dry_sweep(tmp_path)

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
    arrange_stale_target(tmp_path)

    status = run_dry_sweep(tmp_path)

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


@pytest.mark.parametrize(
    ("flag", "documented"),
    [
        ("--statsd.listen-udp", "127.0.0.1:9125"),
        ("--web.listen-address", "127.0.0.1:9102"),
    ],
)
def test_the_shipped_exporter_binds_each_listener_to_loopback(
    flag: str, documented: str
) -> None:
    """Both listeners bind explicitly, so removing either restriction fails.

    The exporter's defaults are not relied on: each flag must appear once and
    name its loopback address. A missing flag would otherwise fall back to a
    wildcard bind, and checking only "some argument mentions loopback" would
    let the other listener drift.
    """
    exporter = _EXPORTER_UNIT.read_text(encoding="utf-8")
    # The unit continues its ExecStart over several lines, so each binding
    # carries a trailing backslash that is not part of the argument.
    bindings = [
        line.strip().removesuffix("\\").strip()
        for line in exporter.splitlines()
        if line.strip().startswith(flag)
    ]

    assert bindings == [f"{flag}={documented}"], (
        f"the exporter does not bind {flag} to loopback: {bindings}"
    )


def test_the_command_line_resolves_before_it_takes_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Resolution runs during startup, so a slow resolver cannot hold the lock.

    The first exported record is the lock outcome, emitted while the invocation
    lock is held. If the endpoint were resolved on that send, a slow resolver
    would delay reclamation; the command line therefore resolves first, which
    this orders against the lock entry.
    """
    order: list[str] = []
    sender = RecordingSender()

    def recording_resolve(endpoint: StatsdEndpoint) -> RecordingSender:
        """Record that resolution happened, then return the sender.

        Returns
        -------
        RecordingSender
            The recording sender the export should use.
        """
        order.append("resolve")
        return sender

    def recording_lock(_path: object) -> contextlib.AbstractContextManager[bool]:
        """Record that the lock was entered, then yield it as acquired.

        Returns
        -------
        collections.abc.AbstractContextManager[bool]
            A context manager that records entry and reports the lock held.
        """
        order.append("lock")
        acquired = True
        return contextlib.nullcontext(acquired)

    endpoint_variable = "RUST_CLEANUP_STATSD_ENDPOINT"
    monkeypatch.setenv(endpoint_variable, _EXAMPLE_ENDPOINT)
    arrange_stale_target(tmp_path)
    outcome = CleanupOutcome(
        scanned=0, deleted=0, unresolved_pressure=False, filesystems=()
    )

    with (
        mock.patch.object(cli, "resolve_endpoint", recording_resolve),
        mock.patch.object(cli, "advisory_lock", recording_lock),
        mock.patch.object(cli, "cleanup_selected_roots", return_value=outcome),
    ):
        cli.main(["--config", str(tmp_path / "missing.toml"), str(tmp_path)])

    assert order == ["resolve", "lock"], f"resolution did not precede the lock: {order}"
