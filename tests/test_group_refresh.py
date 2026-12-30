"""Measure the batch clock and observe warning delivery under pressure."""

import os
import typing as typ

import pytest
from profile_guard_support import REQUIRED, states
from test_artefact_preview import OLD, _sweep, _target, make_group
from test_combined_reclamation import _intact
from test_group_events import BrokenFinish, stages
from test_group_interruptions import WarningProbe, _two_units
from test_group_pressure_faults import RECOVERED, UNAVAILABLE, History, _output
from test_normal_group_interrupt import interrupt_release

from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.observability import EventEmitter
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path


pytestmark = pytest.mark.usefixtures("isolate_xdg")
_LOSS = "Warning: stopping reclamation; filesystem usage is unavailable"


class Timing(typ.NamedTuple):
    """Clock jump, next measurement and expected stop for the second group."""

    seconds: float
    reading: float | None
    reason: str | None


@pytest.mark.parametrize(
    "timing",
    [
        Timing(4.999, 75, None),
        Timing(5.0, 75, "batch-hold-time"),
        Timing(5.1, 75, "batch-hold-time"),
        Timing(5.1, 74, RECOVERED),
        Timing(5.1, None, UNAVAILABLE),
    ],
)
def test_refresh_consumes_the_hold_budget(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    timing: Timing,
) -> None:
    """Give a measured stop priority over a simultaneous batch overrun."""
    first = _target(tmp_path, "first")
    later = _target(tmp_path, "later")
    make_group(first)
    make_group(first, "b", OLD + 1)
    make_group(later, "c", OLD + 2)
    registry = LeaseRegistry(tmp_path / "leases")
    script = History(
        tmp_path,
        {
            tmp_path: (82, timing.reading, 74)
            if timing.reading == 75
            else (82, timing.reading)
        },
    )
    take = script.usage
    clock = 0.0

    def slow_refresh(current: History, mount: Path) -> float:
        """Advance time only on the first post-removal read.

        Returns
        -------
        float
            The next measured value, unless the instrument fails.
        """
        nonlocal clock
        assert current is script, "unexpected script"
        if len(script.reads) == 1:
            assert not _output(first, "a").exists(), first
            assert states(first / "debug") == dict.fromkeys(REQUIRED, "free"), first
            status, shared = registry.acquire_shared(first, wait=False)
            if shared:
                shared.release()
            assert status is LeaseStatus.BUSY, status
            clock = timing.seconds
        return take(mount)

    monkeypatch.setattr(History, "usage", slow_refresh)
    outcome = script.run(monkeypatch, "abc", monotonic=lambda: clock)
    assert outcome.group_records[0].state == "completed", outcome
    b, c = outcome.group_records[1:]
    assert clock == timing.seconds, clock
    assert b.reason == timing.reason, b
    assert b.state == ("preserved" if timing.reason else "completed"), b
    local = timing.reason == "batch-hold-time"
    assert script.leased == ([first, later] if local else [first]), script.leased
    assert c.reason == (None if local else timing.reason or RECOVERED), c
    assert c.state == ("completed" if local else "preserved"), c
    assert outcome.unresolved_pressure == (timing.reading is None), outcome
    if timing.reason:
        _intact(first, "b")
    else:
        assert not _output(first, "b").exists(), first
    if local:
        assert not _output(later, "c").exists(), later
    else:
        _intact(later, "c")


def _loss(tmp_path: Path) -> tuple[Path, Path, WarningProbe, History]:
    """Arrange two units that share one failed reread.

    Returns
    -------
    tuple
        Both targets and their private lock and measurement probes.
    """
    first, later, _, _ = _two_units(tmp_path)
    probe = WarningProbe(LeaseRegistry(tmp_path / "leases"), first)
    script = History(tmp_path, {tmp_path: (82, None)})
    return first, later, probe, script


def test_usage_warning_waits_for_both_guards(tmp_path: Path) -> None:
    """An ordinary lost reread warns once after the unit lease is released."""
    first, later, probe, script = _loss(tmp_path)
    outcome = _sweep(
        tmp_path,
        dry_run=False,
        prune_groups=True,
        usage_getter=script.usage,
        lease_guard=probe.registry,
        warn=probe.warn,
        monotonic=lambda: 0.0,
    )
    assert outcome.unresolved_pressure, outcome
    assert probe.messages == [_LOSS], probe.messages
    assert probe.released == [True], probe.released
    completed, pending = outcome.group_records
    assert completed.state == "completed", completed
    assert pending.reason == UNAVAILABLE, pending
    assert not _output(first, "a").exists(), first
    _intact(later, "b")


def _break_refresh(script: History, monkeypatch: pytest.MonkeyPatch) -> None:
    """Raise a secondary failure when the original cancellation is recorded."""
    take = script.usage

    def broken_usage(current: History, mount: Path) -> float:
        """Lose the read to an unexpected adapter error during unwinding.

        Returns
        -------
        float
            The real initial scripted reading.

        Raises
        ------
        RuntimeError
            Only after the interrupted removal.
        """
        assert current is script, "unexpected script"
        if script.reads:
            script.reads.append((mount, None))
            msg = "secondary adapter error"
            raise RuntimeError(msg)
        return take(mount)

    monkeypatch.setattr(History, "usage", broken_usage)


@pytest.mark.parametrize("interrupt", ["unlink", "release", "record"])
def test_lost_reading_and_broken_sinks_keep_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interrupt: str
) -> None:
    """Keep the original interruption despite two subsequent sink failures."""
    first, later, probe, script = _loss(tmp_path)
    original = KeyboardInterrupt()
    sink = BrokenFinish("artefact_deletion", RuntimeError("finish failed"))
    unlink = os.unlink

    def cancel(name: str, *, dir_fd: int | None = None) -> None:
        """Interrupt just after the output disappears."""
        unlink(name, dir_fd=dir_fd)
        if dir_fd is not None and name == _output(first, "a").name:
            raise original

    def broken_warning(message: str) -> None:
        """Observe lease release before disrupting the warning sink.

        Raises
        ------
        RuntimeError
            Both the usage warning and the interruption summary fail.
        """
        probe.warn(message)
        msg = "warning failed"
        raise RuntimeError(msg)

    if interrupt == "record":
        _break_refresh(script, monkeypatch)
    if interrupt != "release":
        monkeypatch.setattr(os, "unlink", cancel)
    else:
        interrupt_release(monkeypatch, probe.registry, first, original)
    with pytest.raises(KeyboardInterrupt) as raised:
        _sweep(
            tmp_path,
            dry_run=False,
            prune_groups=True,
            usage_getter=script.usage,
            warn=broken_warning,
            lease_guard=probe.registry,
            events=EventEmitter(sink=sink),
            monotonic=lambda: 0.0,
        )
    assert raised.value is original, "secondary error replaced the cancellation"
    assert script.reads == [(tmp_path, 82), (tmp_path, None)], script.reads
    _check_warnings(probe, interrupt)
    _check_finish(sink, interrupt)
    assert not _output(first, "a").exists(), first
    _intact(later, "b")


def _check_warnings(probe: WarningProbe, interrupt: str) -> None:
    """Only a returned lost reading can produce the bounded usage warning."""
    if interrupt == "record":
        probe.check("0 completed, 1 failed, 0 preserved", 0)
    else:
        assert probe.released == [True, True], probe.released
        assert probe.messages[0] == _LOSS, probe.messages
        assert "artefact cleanup interrupted" in probe.messages[1], probe.messages


def _check_finish(sink: BrokenFinish, interrupt: str) -> None:
    """Assert one failed finish containing only confirmed effects."""
    _, _, start, finish = stages(sink)
    assert start["operation"] == finish["operation"] == "artefact_deletion", finish
    assert start["lifecycle"] == "start", start
    assert finish["lifecycle"] == "finish", finish
    assert finish["outcome"] == "failed", finish
    assert finish["groups_preserved"] == 0, finish
    assert finish["groups_completed"] == int(interrupt == "release"), finish
    assert finish["groups_failed"] == int(interrupt != "release"), finish
    assert finish["completed_member_paths"] == (4 if interrupt == "release" else 0), (
        finish
    )
