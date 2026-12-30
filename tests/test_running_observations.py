"""Ordered process observations stop on the first veto without changing files."""

import typing as typ
from unittest import mock

import pytest

from rust_cleanup.proc_reader import KERNEL
from rust_cleanup.running_programs import Observation, runs_within

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("sequence", "expected", "reads"),
    [
        ("outside-match", Observation.MATCH, 2),
        ("failure-match", Observation.UNKNOWN, 1),
        ("match-failure", Observation.MATCH, 1),
    ],
)
def test_first_decisive_observation(
    tmp_path: Path, sequence: str, expected: Observation, reads: int
) -> None:
    """Drive the reader in order independently of directory enumeration."""
    target = tmp_path / "debug"
    target.mkdir()
    program = target / "tool"
    program.write_bytes(b"unchanged")
    table = tmp_path / "proc"
    table.mkdir()
    for pid in ("1", "2"):
        (table / pid).mkdir()
    results = {
        "outside": str(tmp_path / "other"),
        "match": str(program),
        "failure": OSError(),
    }
    link = mock.Mock(side_effect=[results[key] for key in sequence.split("-")])
    original = program.stat()

    observed = runs_within(target, table, KERNEL._replace(read_link=link))
    assert observed is expected, sequence
    assert link.call_count == reads, sequence
    assert program.stat() == original, program
    assert program.read_bytes() == b"unchanged", program
    assert set(tmp_path.rglob("*")) == {
        target,
        program,
        table,
        table / "1",
        table / "2",
    }, tmp_path
