"""Qualify the fixed probe's bounded output, private selectors and retirement."""

import subprocess  # ruff: ignore[suspicious-subprocess-import] - checks the driver's timeout contract.
import typing as typ
from unittest import mock

import pytest
import traversal_child
from traversal_child import REPORT_LIMIT, absent, read_report, run_probe

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_terminal_flood_does_not_accumulate_and_options_are_private(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both terminal pipes discard sixteen MiB; inherited options cannot run."""
    monkeypatch.setenv("PYTEST_ADDOPTS", "--this-option-must-not-reach-the-child")
    seen = run_probe(tmp_path / "case", "legacy", "driver-flood")
    assert seen["inherited_addopts"] is None, "caller pytest options reached probe"
    assert absent(seen["pid"]), "successful child left a process group"
    assert (tmp_path / "case/report.json").stat().st_size < 1024, (
        "terminal output leaked"
    )


@pytest.mark.parametrize("mode", ["driver-fail", "driver-overflow"])
def test_failed_or_overflowing_probe_cannot_publish_a_report(
    tmp_path: Path, mode: str
) -> None:
    """A completed report is absent after either directed failure."""
    home = tmp_path / "case"
    with pytest.raises(AssertionError, match="probe failed"):
        run_probe(home, "legacy", mode)
    assert not (home / "report.json").exists(), "failed probe published completion"
    assert home.is_dir(), "failure evidence was removed"


def test_timeout_is_retired_before_the_original_error_returns(tmp_path: Path) -> None:
    """A sleeping real child cannot turn timeout into qualification success."""
    home = tmp_path / "case"
    with pytest.raises(subprocess.TimeoutExpired) as caught:
        run_probe(home, "legacy", "driver-timeout", timeout=5)
    assert not getattr(caught.value, "__notes__", []), "retirement was uncertain"
    pid, descendant = map(
        int, (home / "timeout-ready").read_text(encoding="ascii").split()
    )
    assert absent(pid), "timed-out owned group remains"
    with pytest.raises(ProcessLookupError):
        traversal_child.os.kill(descendant, 0)
    assert home.is_dir(), "timeout evidence changed"
    assert not (home / "report.json").exists(), "timeout evidence changed"


def test_report_reader_refuses_a_link_and_oversized_file(tmp_path: Path) -> None:
    """Stored reports receive independent bounded no-link inspection."""
    huge = tmp_path / "huge"
    huge.write_bytes(b"x" * (REPORT_LIMIT + 1))
    with pytest.raises(AssertionError, match="report overflow"):
        read_report(huge)
    linked = tmp_path / "linked"
    linked.symlink_to(huge)
    with pytest.raises(OSError, match="Too many levels of symbolic links"):
        read_report(linked)


def test_a_zero_exit_cannot_override_uncertain_group_retirement(tmp_path: Path) -> None:
    """A directed absence-query failure rejects an otherwise completed real probe."""
    with (
        mock.patch.object(traversal_child, "absent", return_value=False),
        pytest.raises(AssertionError, match="left a process group"),
    ):
        run_probe(tmp_path / "case", "legacy", "driver-flood")
    assert (tmp_path / "case/report.json").is_file(), "positive child did not finish"


def test_retirement_failure_cannot_replace_primary_cancellation() -> None:
    """Keep the exact caller interruption while reporting unknown retirement."""
    failure = KeyboardInterrupt("owned primary")
    process = mock.Mock(wait=mock.Mock(side_effect=failure))
    with (
        mock.patch.object(
            traversal_child, "_retire", side_effect=OSError("incomplete")
        ),
        pytest.raises(KeyboardInterrupt) as caught,
    ):
        traversal_child._wait(process, 1)
    assert caught.value is failure, "retirement replaced cancellation"
    assert failure.__notes__ == ["probe retirement incomplete: OSError"], (
        "uncertainty vanished"
    )


@pytest.mark.parametrize("change", ["missing", "location", "digest", "checkout"])
def test_child_sources_must_match_the_original_checkout(
    change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reject changed origins or bytes even with otherwise matching evidence."""
    expected = traversal_child.source_pins(loaded=False)
    actual = {name: pair.copy() for name, pair in expected.items()}
    name = "rust_cleanup.sweep"
    match change:
        case "missing":
            del actual[name]
        case "location":
            actual[name][0] += ".other"
        case _:
            actual[name][1] = "0" * 64
    diagnostic = "traversal child sources changed"
    if change == "checkout":
        monkeypatch.setattr(traversal_child, "source_pins", lambda **_: actual)
        diagnostic = "traversal checkout changed"
    report = {"sources": expected if change == "checkout" else actual}
    with pytest.raises(AssertionError, match=diagnostic):
        traversal_child.check_sources(report, expected)
