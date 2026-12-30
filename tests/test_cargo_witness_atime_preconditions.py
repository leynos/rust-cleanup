"""Qualify mount preconditions independently of native Cargo execution.

The suite calls test_cargo_witness_atime._require_moving_times with controlled
stat observations over private probe paths. Optional refusal, required failure
and positive admission are checked separately; actual mount support and Cargo
builds remain obligations of the native witness workflow.
"""

import collections
import typing as typ
from types import SimpleNamespace

import pytest
import test_cargo_witness_atime as witness

if typ.TYPE_CHECKING:
    import os
    from pathlib import Path


def _control_times(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, stationary_directory: bool
) -> collections.Counter[str]:
    """Inject only the two control observations, keeping other facts real.

    Returns
    -------
    collections.Counter[str]
        Observation counts, not evidence of a native mount mode.
    """
    reads: collections.Counter[str] = collections.Counter()
    original = type(tmp_path).lstat

    def observed(path: Path) -> os.stat_result:
        """Return deterministic times for the owned control paths.

        Returns
        -------
        os.stat_result
            A small time-only double; unrelated paths delegate unchanged.
        """
        if path.name not in {"atime-control", "directory-atime-control"}:
            return original(path)
        reads[path.name] += 1
        value = (
            1
            if stationary_directory and path.name == "directory-atime-control"
            else reads[path.name]
        )
        return typ.cast("os.stat_result", SimpleNamespace(st_atime_ns=value))

    monkeypatch.setattr(type(tmp_path), "lstat", observed)
    return reads


@pytest.mark.parametrize("mode", ["optional", "required"])
def test_stationary_directory_refuses_even_when_file_time_moves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """A file-only positive cannot qualify the separate directory observation."""
    _control_times(tmp_path, monkeypatch, stationary_directory=True)
    monkeypatch.setenv(witness.support.MODE_VARIABLE, mode)
    expected = pytest.fail.Exception if mode == "required" else pytest.skip.Exception
    with pytest.raises(expected, match="directory access time"):
        witness._require_moving_times(tmp_path)


@pytest.mark.parametrize("mode", ["optional", "required"])
def test_both_moving_controls_reach_positive_admission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Both actual probe paths must be observed before a mount is accepted."""
    reads = _control_times(tmp_path, monkeypatch, stationary_directory=False)
    monkeypatch.setenv(witness.support.MODE_VARIABLE, mode)
    witness._require_moving_times(tmp_path)
    assert reads == {"atime-control": 2, "directory-atime-control": 2}, (
        "the mount was admitted without both before/after observations"
    )
