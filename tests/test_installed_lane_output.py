"""Check bounded installed output and isolated command result contracts.

The existing installed_lane_output exports reuse neutral installed_capture and
installed_stream implementations. Real commands and finite generated streams
cover status, environment and overflow without claiming native Cargo recovery.
"""

import io
import json
import os
import sys
import typing as typ

import installed_lane_output as output
import pytest
from cuprum import ExecutionContext, Program, ProgramCatalogue, ProjectSettings, sh
from hypothesis import given
from hypothesis import strategies as st

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cmd_mox import CmdMox


@given(st.text(max_size=64), st.integers(1, 40), st.integers(0, 64))
def test_stream_budget_tracks_lost_utf8_without_retaining_unbounded_text(
    text: str, limit: int, split: int
) -> None:
    """Chunked writes never exceed the byte limit or lose overflow detection."""
    # Surrogate characters are not valid UTF-8 evidence.
    text = text.encode("utf-8", errors="replace").decode("utf-8")
    stream = io.StringIO()
    sink = output.BoundedLog(stream, limit)
    sink.write(text[:split])
    sink.write(text[split:])
    kept = stream.getvalue().encode()
    assert len(kept) <= limit, (
        "Chunked writes never exceed the byte limit or lose overflow detection"
    )
    assert sink.written == len(kept), (
        "Chunked writes never exceed the byte limit or lose overflow detection"
    )
    assert sink.overflow is (len(text.encode()) > limit), (
        "Chunked writes never exceed the byte limit or lose overflow detection"
    )
    if not sink.overflow:
        assert stream.getvalue() == text, (
            "Chunked writes never exceed the byte limit or lose overflow detection"
        )


@pytest.mark.parametrize("limit", [0, -1])
def test_a_nonpositive_stream_budget_is_refused(limit: int) -> None:
    """No command begins with an unavailable output budget."""
    with pytest.raises(ValueError, match="positive output budget"):
        output.BoundedLog(io.StringIO(), limit)


@pytest.mark.parametrize("status", [0, 5])
def test_catalogued_command_keeps_actual_status_and_both_streams(
    tmp_path: Path, cmd_mox: CmdMox, status: int
) -> None:
    """The reused deadline path does not turn a failing command into success."""
    program = Program("qualification-probe")
    catalogue = ProgramCatalogue(
        projects=[ProjectSettings("lane-output", (program,), (), ())]
    )
    cmd_mox.mock(program).with_args("fixed").returns(
        exit_code=status, stdout="actual output\n", stderr="actual diagnostic\n"
    )
    command = sh.make(program, catalogue=catalogue)("fixed")
    path = tmp_path / "command.log"
    with path.open("x", encoding="utf-8") as stream, output.BoundedLog(stream) as sink:
        assert (
            output.logged(
                command,
                ExecutionContext(
                    cwd=tmp_path,
                    env={
                        key: value
                        for key, value in os.environ.items()
                        if key in {"LANG", "PATH"} or key.startswith("CMOX_")
                    },
                ),
                sink,
                5,
            )
            == status
        ), "The reused deadline path does not turn a failing command into success"
    assert "actual output" in path.read_text(), (
        "The reused deadline path does not turn a failing command into success"
    )
    assert "actual diagnostic" in path.read_text(), (
        "The reused deadline path does not turn a failing command into success"
    )


def test_evidence_records_are_immutable_and_explicitly_manifested(
    tmp_path: Path,
) -> None:
    """Only named files receive an auditable hash; existing records survive."""
    path = tmp_path / "result.json"
    output.record(path, {"status": "source-only"})
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        output.record(path, {"status": "replacement"})
    assert path.read_bytes() == before, (
        "Only named files receive an auditable hash; existing records survive"
    )
    (tmp_path / "unrelated").write_bytes(b"not uploaded")
    output.manifest(tmp_path, ("result.json",), {"source": "a" * 40})
    result = json.loads((tmp_path / "manifest.json").read_text())
    assert set(result["files"]) == {"result.json"}, (
        "Only named files receive an auditable hash; existing records survive"
    )
    assert result["files"]["result.json"]["size"] == len(before), (
        "Only named files receive an auditable hash; existing records survive"
    )


@pytest.mark.parametrize("names", [("../foreign",), (".",), ("same", "same")])
def test_manifest_names_cannot_expand_the_evidence_scope(
    tmp_path: Path, names: tuple[str, ...]
) -> None:
    """Parent paths and duplicate entries fail before any read or write."""
    with pytest.raises(ValueError, match="evidence allowlist"):
        output.manifest(tmp_path, names, {})


def test_parent_environment_does_not_reach_the_catalogued_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unselected parent value cannot cross the reused env -i boundary."""
    monkeypatch.setenv("QUALIFICATION_PARENT_SENTINEL", "must-not-survive")
    program = Program(sys.executable)
    catalogue = ProgramCatalogue(
        projects=[ProjectSettings("environment-probe", (program,), (), ())]
    )
    command = sh.make(program, catalogue=catalogue)(
        "-I",
        "-c",
        "import os; print(os.environ.get('QUALIFICATION_PARENT_SENTINEL', 'absent'))",
    )
    path = tmp_path / "environment.log"
    with path.open("x", encoding="utf-8") as stream, output.BoundedLog(stream) as sink:
        status = output.logged(
            command, ExecutionContext(cwd=tmp_path, env={"LANG": "C.UTF-8"}), sink, 5
        )
    assert status == 0, "the real Python environment probe failed"
    assert path.read_text() == "absent\n", (
        "an unselected parent value crossed the child boundary"
    )
