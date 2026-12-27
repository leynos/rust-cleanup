"""The dry-run preview workload, its measured child, and its record."""

import json
import typing as typ

import baseline_admission as admission
import preview_baseline
import pytest
import workload_baseline as baseline

from rust_cleanup import cli

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cmd_mox import CmdMox, Invocation

_HEAD = "a" * 40
_OLD = '{"records": [{"revision": "old"}]}'


def _case(_: str) -> dict[str, float]:
    """Stand in for one case's measurement.

    Returns
    -------
    dict[str, float]
        Counts and figures as a measured child gives them.
    """
    counted = ("groups_planned", "groups_preserved", "planning_scans")
    return dict.fromkeys((*counted, *preview_baseline.FIGURES), 1)


@pytest.fixture
def record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Give the preview measurement a record and a work directory of its own.

    Returns
    -------
    Path
        The record, holding one old entry.
    """
    path = tmp_path / "record.json"
    path.write_text(_OLD, "utf-8")
    monkeypatch.setattr(baseline, "RECORD", path)
    monkeypatch.setattr(admission, "WORK", tmp_path / "work")
    return path


def test_a_preview_entry_is_added_under_its_revision(
    record: Path, monkeypatch: pytest.MonkeyPatch, cmd_mox: CmdMox
) -> None:
    """It joins ``previews``, with each three figures on one line."""
    cmd_mox.stub("git").runs(
        lambda call: ("" if "status" in call.args else f"{_HEAD}\n", "", 0)
    )
    monkeypatch.setattr(preview_baseline, "_run_case", _case)

    preview_baseline.record()

    text = record.read_text("utf-8")
    document = json.loads(text)
    assert document["records"] == [{"revision": "old"}], "the sweeps changed"
    assert [entry["revision"] for entry in document["previews"]] == [_HEAD], text
    assert '"cpu_seconds": [1, 1, 1]' in text, text


def test_a_preview_of_code_that_changed_is_not_recorded(
    record: Path, monkeypatch: pytest.MonkeyPatch, cmd_mox: CmdMox
) -> None:
    """Later cases may have run code the entry's commit does not hold."""
    changes = [""]

    def git(call: Invocation) -> tuple[str, str, int]:
        """Answer as git would.

        Returns
        -------
        tuple[str, str, int]
            The finished query.
        """
        answer = changes[0] if "status" in call.args else f"{_HEAD}\n"
        return answer, "", 0

    def case(name: str) -> dict[str, float]:
        """Edit the tree while measuring.

        Returns
        -------
        dict[str, float]
            The figures.
        """
        changes[0] = " M tests/sweep_events.py"
        return _case(name)

    cmd_mox.stub("git").runs(git)
    monkeypatch.setattr(preview_baseline, "_run_case", case)

    with pytest.raises(ValueError, match="commit before measuring"):
        preview_baseline.record()

    assert record.read_text("utf-8") == _OLD, "it was recorded"


@pytest.mark.usefixtures("isolate_xdg")
def test_the_measured_child_admits_the_tree_it_is_handed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A case runs in a child, which checks the tree before it sweeps."""
    for name, size in {"TARGETS": 4, "UNITS": 2, "BUILD_TREES": 2}.items():
        monkeypatch.setattr(preview_baseline, name, size)

    seen = preview_baseline._run_case("preview")

    assert seen["groups_planned"] > 0, seen


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize(
    "expected",
    [
        ("off", "Would delete 0 of 6 target directories\n"),
        ("preview", "a later release could remove: 90, in 6 kept target(s)"),
        ("vetoed", "60: a whole target in this build tree is to be removed"),
        ("vetoed-interleaved", "60: a whole target in this build tree"),
    ],
)
def test_the_preview_workload_plans_and_drops_as_it_says(
    expected: tuple[str, str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A veto at a tree's last target drops the records of the others."""
    case, line = expected
    monkeypatch.setattr(preview_baseline, "BUILD_TREES", 2)
    vetoed = case.startswith("vetoed")
    preview_baseline.generate(tmp_path, 6, 15, vetoed=vetoed)

    assert cli.main(preview_baseline.command(tmp_path, case)) == 0, "it failed"

    said = capsys.readouterr().out
    assert line in said, said
    assert ("Artefact preview" in said) is (case != "off"), said
