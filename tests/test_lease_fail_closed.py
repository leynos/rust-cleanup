"""What the lease helpers answer when the host will not cooperate.

A descriptor, marker or directory that cannot be examined must never be taken
for a lease, a compatible registry or an unchanged environment.
"""

import argparse
import os
import select
from pathlib import Path

import pytest
from fault_support import fail_io, open_descriptors

from rust_cleanup import lease_refusal
from rust_cleanup.cargo_dirs import build_lease_units
from rust_cleanup.lease_handoff import LEASE_FDS_VARIABLE, inherited_lease_descriptors
from rust_cleanup.lease_identity import LeaseIdentityError, is_regular_file_following
from rust_cleanup.lease_marker import create_marker, open_regular_file, read_marker
from rust_cleanup.lease_refusal import RefusalChannel
from rust_cleanup.lease_revalidation import outputs_changed, working_directory_changed

_REFUSED = 2


def _closed_descriptor() -> int:
    """Return a number that no longer names an open file.

    Returns
    -------
    int
        The write end of a pipe already closed.
    """
    read_end, write_end = os.pipe()
    os.close(read_end)
    os.close(write_end)
    return write_end


def test_a_closed_marker_descriptor_names_no_lease(tmp_path: Path) -> None:
    """There is nothing to collide with."""
    lock = os.open(tmp_path / "lock", os.O_CREAT | os.O_RDWR)
    try:
        assert not lease_refusal.names_a_lease(_closed_descriptor(), [lock]), (
            "a closed descriptor collided"
        )
    finally:
        os.close(lock)


def test_a_marker_descriptor_sharing_a_standard_stream_is_refused() -> None:
    """The workload would hold the marker open as its own output."""
    duplicate = os.dup(1)
    try:
        with pytest.raises(argparse.ArgumentTypeError, match="standard stream"):
            lease_refusal.descriptor_argument(str(duplicate))
    finally:
        os.close(duplicate)


@pytest.mark.parametrize("fault", ["cannot-poll", "writes-nothing"])
def test_a_marker_that_cannot_be_written_keeps_the_refusal_status(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """The status stands, no marker appears, and nothing loops."""
    read_end, write_end = os.pipe()
    os.set_blocking(read_end, False)
    try:
        with monkeypatch.context() as broken:
            if fault == "cannot-poll":
                broken.setattr(select, "poll", fail_io)
            else:
                broken.setattr(os, "write", lambda *_: 0)
            status = RefusalChannel(write_end).report(
                lease_refusal.RefusalClass.BUSY, "held", _REFUSED
            )
        with pytest.raises(BlockingIOError):
            os.read(read_end, 64)
    finally:
        os.close(read_end)
        os.close(write_end)

    assert status == _REFUSED, "the refusal status changed"


def test_an_uninspectable_entry_is_not_opened_as_a_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failing ``fstat`` rejects the entry and closes it."""
    path = tmp_path / "marker"
    path.write_text("x", encoding="utf-8")
    before = open_descriptors()

    with monkeypatch.context() as broken:
        broken.setattr(os, "fstat", fail_io)
        outcome = open_regular_file(path)

    assert outcome is None, "an uninspectable entry was accepted"
    assert open_descriptors() == before, "the entry was left open"


def test_an_absent_marker_reads_as_no_marker(tmp_path: Path) -> None:
    """Absence is not an error."""
    assert read_marker(tmp_path / "absent") is None, "absence was not read as no marker"


def test_a_marker_that_cannot_be_prepared_leaves_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither a descriptor nor a temporary file survives the failure."""
    before = open_descriptors()

    with monkeypatch.context() as broken:
        broken.setattr(os, "fchmod", fail_io)
        created = create_marker(tmp_path / "marker")

    assert not created, "a marker was reported"
    assert not list(tmp_path.iterdir()), "a temporary file was left"
    assert open_descriptors() == before, "a descriptor was left open"


def test_an_unlistable_registry_validates_no_inherited_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A descriptor that cannot be matched to a lock is not forwarded."""
    lock = os.open(tmp_path / "unit.lock", os.O_CREAT | os.O_RDWR)
    environment = {LEASE_FDS_VARIABLE: str(lock)}
    try:
        assert inherited_lease_descriptors(environment, tmp_path) == (lock,), (
            "the fixture's lock was not accepted"
        )
        with monkeypatch.context() as broken:
            broken.setattr(Path, "glob", fail_io)
            outcome = inherited_lease_descriptors(environment, tmp_path)
    finally:
        os.close(lock)

    assert not outcome, "an unverified descriptor was forwarded"


def test_an_entry_that_cannot_be_inspected_stops_resolution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A manifest that cannot be looked at is not an absent one."""
    with monkeypatch.context() as broken:
        broken.setattr(os, "lstat", fail_io)
        with pytest.raises(LeaseIdentityError, match="cannot inspect"):
            is_regular_file_following(tmp_path / "Cargo.toml")


def test_a_removed_working_directory_has_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory that cannot be read cannot be the one resolved from."""
    directory = tmp_path / "gone"
    directory.mkdir()
    monkeypatch.chdir(directory)
    directory.rmdir()

    assert working_directory_changed(directory), "a removed directory passed"


def test_outputs_that_can_no_longer_be_named_are_refused(tmp_path: Path) -> None:
    """Resolution failing after the wait is a change."""
    command = ["cargo", "build", "--config", "a=b"]

    refusal = outputs_changed(tmp_path, command, (), {})

    assert refusal is not None, "an unresolvable build was allowed to start"


@pytest.mark.parametrize(
    "command",
    [
        ["env", "--no-such-option", "cargo", "build"],
        ["env", "--unset"],
    ],
    ids=["unknown-option", "missing-value"],
)
def test_an_env_prefix_that_cannot_be_read_stops_resolution(
    tmp_path: Path, command: list[str]
) -> None:
    """Skipping it could lease a tree the build does not write."""
    with pytest.raises(LeaseIdentityError, match="managed invocation"):
        build_lease_units(tmp_path, command, {})
