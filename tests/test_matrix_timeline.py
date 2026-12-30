"""Negative controls for the interaction matrix outside its receipt nodes."""

import contextlib
import typing as typ
from unittest import mock

import pytest
from matrix_contract import generate
from matrix_subject import Subject
from matrix_trace import Probe
from test_mixed_policy import Lab

from rust_cleanup import group_execution, reclamation
from rust_cleanup.usage import refresh_usage

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.filesystem import UsageGetter
    from rust_cleanup.plans import FilesystemPlan

pytestmark = pytest.mark.usefixtures("isolate_xdg")


def _subject(lab: Lab, key: str) -> Subject:
    """Plant a named interaction with a post-removal observation.

    Returns
    -------
    Subject
        The independently pinned inputs for this row.
    """
    row = generate()[key]
    return Subject(lab, row["setup"], row["trace"])


@pytest.mark.parametrize(
    "case",
    [
        ("whole", "74593d88e123"),
        ("group", "74593d88e123"),
        ("whole", "d5d30d134189"),
        ("group", "7027e27f4d5e"),
        ("group", "929383be3c76"),
        ("group", "c87bf93cb19a"),
    ],
)
def test_premature_read(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, str],
) -> None:
    """Prepay one read while leaving counts, status and actual losses unchanged."""
    stage, key = case
    subject = _subject(Lab(tmp_path, capsys), key)
    original = reclamation.Reclaimer.reclaim
    cached: mock.Mock

    def prepay(owner: reclamation.Reclaimer, plan: FilesystemPlan) -> None:
        """Supply an earlier sample instead of measuring the removal."""
        nonlocal cached
        try:
            value = owner.usage_getter(plan.diagnostics.identity.mount_point)
        except OSError as error:
            cached = mock.Mock(side_effect=error)
        else:
            cached = mock.Mock(return_value=value)

        def replay(
            current: FilesystemPlan,
            _getter: UsageGetter,
            *,
            warn: cabc.Callable[[str], None],
            after_group: bool = False,
        ) -> None:
            """Return the same value without asking the real meter again."""
            refresh_usage(current, cached, warn=warn, after_group=after_group)

        module = reclamation if stage == "whole" else group_execution
        monkeypatch.setattr(module, "refresh_usage", replay)
        original(owner, plan)

    monkeypatch.setattr(reclamation.Reclaimer, "reclaim", prepay)
    with contextlib.ExitStack() as release:
        probe = Probe(subject, release)
        with pytest.raises(AssertionError, match="operation timeline"):
            probe.execute()
    cached.assert_called_once_with(tmp_path / "a")
    assert [v for _, v in subject.lab.history.reads] == list(subject.clocks()), stage
    assert subject.lab.result.unresolved_pressure == (subject.mode != "normal"), stage
    subject.check_disk()


def test_wider_selection(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Prove the out-of-scope target really would be removed if included."""
    subject = _subject(Lab(tmp_path, capsys), "74593d88e123")
    with contextlib.ExitStack() as release:
        assert Probe(subject, release).execute() == 3, "expected unresolved pressure"
    subject.check_disk()
    expanded = Lab(tmp_path, capsys)
    expanded.state = tmp_path / "expanded.json"
    expanded.command({"a": (70,), "b": (70,)})
    assert not subject.outside.exists(), "the widened root must expose the stale target"
    with pytest.raises(AssertionError, match="outside scan roots"):
        subject.check_disk()


@pytest.mark.parametrize("removal", ["success", "refusal", "partial"])
def test_normal_group_loss_after_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], removal: str
) -> None:
    """Each normal removal path can lose its observation without status 3."""
    subject = _subject(Lab(tmp_path, capsys), "c87bf93cb19a")
    subject.trace["removal"] = removal
    with contextlib.ExitStack() as release:
        probe = Probe(subject, release)
        assert probe.execute() == 0, probe.seen
    assert probe.seen == subject.trace, probe.seen
    assert subject.lab.errors.count("filesystem usage is unavailable") == 1, (
        subject.lab.errors
    )
    subject.check_disk()
