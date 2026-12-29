"""Check retained native input and mount evidence at the qualification boundary.

Owned file fixtures and controlled observations exercise the
installed_native_provenance adapter and descriptor cleanup. Actual toolchain
and filesystem observations remain in the separately verified hosted packet.
"""

import copy
import os
import types
import typing as typ

import installed_native_provenance as provenance
import pytest
from cargo_witness_support import Toolchain
from test_installed_cargo_port import digest
from test_installed_lane_results import _provenance

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_retained_metadata_has_an_independent_positive_control() -> None:
    """A complete synthetic record remains distinct from native qualification."""
    provenance.validate(_provenance("1.100.1"), "1.100.1", 28)


@pytest.mark.parametrize(
    "changed", ["stdlib", "digest", "rustup", "version", "mount", "atime", "filesystem"]
)
def test_changed_or_missing_native_inputs_are_rejected(changed: str) -> None:
    """A terminal success cannot compensate for absent or contradictory provenance."""
    record = copy.deepcopy(_provenance("1.100.1"))
    match changed:
        case "stdlib":
            record["toolchain"]["stdlib"] = {}
        case "digest":
            record["toolchain"]["stdlib"]["libstd-control.rlib"] = "not-a-digest"
        case "rustup":
            record["rustup"]["sha256"] = "missing"
        case "version":
            record["toolchain"]["version"] = "1.99.1"
        case "mount":
            record["mount"]["id"] = 29
        case "filesystem":
            record["mount"]["filesystem"] = "xfs"
        case _:
            record["mount"]["flags"] = 0
    with pytest.raises(ValueError, match=r"provenance|stdlib"):
        provenance.validate(record, "1.100.1", 28)


@pytest.fixture
def library(tmp_path: Path) -> tuple[Toolchain, Path]:
    """Create one empty owned host-library directory without a toolchain process.

    Returns
    -------
    tuple
        Synthetic resolved toolchain paths and their actual library directory.
    """
    root = tmp_path / "toolchain"
    directory = root / "lib/rustlib/test-host/lib"
    directory.mkdir(parents=True)
    return Toolchain(
        "1.100.1", root / "bin/cargo", root / "bin/rustc", "test-host"
    ), directory


def test_only_actual_host_stdlib_files_are_hashed(
    library: tuple[Toolchain, Path],
) -> None:
    """An adjacent unrelated file cannot replace or expand the host-library set."""
    tool, directory = library
    (directory / "libstd-control.rlib").write_bytes(b"host library")
    (directory / "unrelated").write_bytes(b"not selected")
    actual = provenance.toolchain_files(tool, digest)
    assert actual["stdlib"] == {
        "libstd-control.rlib": digest(directory / "libstd-control.rlib")
    }, "host standard-library identities did not match the actual selected files"
    assert actual["host"] == "test-host", "toolchain host was lost"


def test_linked_stdlib_is_preserved_without_reading_the_foreign_target(
    tmp_path: Path,
    library: tuple[Toolchain, Path],
) -> None:
    """A canonical compiler directory cannot authorize a linked library."""
    tool, directory = library
    sentinel = tmp_path / "sentinel"
    sentinel.write_bytes(b"keep")
    (directory / "libstd-control.rlib").symlink_to(sentinel)
    reads = []
    with pytest.raises(ValueError, match="redirected host stdlib"):
        provenance.toolchain_files(tool, lambda path: reads.append(path) or "unused")
    assert not reads, "linked library reached the hashing callback"
    assert sentinel.read_bytes() == b"keep", "foreign sentinel changed"


@pytest.mark.parametrize("bad", ["none", "truncated", "duplicate", "disabled", "id"])
def test_unknown_or_changed_mount_evidence_refuses_and_closes_the_handle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    """Injected mount-table uncertainty is explicit and leaves no owned fd open."""
    row = _provenance("1.100.1")["mount"]["entry"].encode()
    data = row
    flags = os.ST_RELATIME
    match bad:
        case "none":
            data = None
        case "truncated":
            data = row[:-1]
        case "duplicate":
            data = row + row
        case "disabled":
            flags = os.ST_NOATIME
        case _:
            data = row.replace(b"28 ", b"29 ", 1)
    descriptors = []
    original = os.open

    def opened(
        path: str | Path, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        """Keep the actual descriptor for an independent closure assertion.

        Returns
        -------
        int
            A real descriptor for this test's owned temporary directory.
        """
        fd = original(path, flags, mode, dir_fd=dir_fd)
        descriptors.append(fd)
        return fd

    monkeypatch.setattr(os, "open", opened)
    monkeypatch.setattr(os, "fstatvfs", lambda _: types.SimpleNamespace(f_flag=flags))
    monkeypatch.setattr(provenance, "mount_id", lambda _: 28)
    monkeypatch.setattr(provenance, "read_prefix", lambda *args: data)
    with pytest.raises(ValueError, match=r"mount|atime"):
        provenance.mount(tmp_path, 28)
    assert len(descriptors) == 1, "mount observer opened an unexpected descriptor"
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(descriptors[0])


def test_mount_record_keeps_the_raw_entry_and_kernel_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The positive injected record retains the exact inputs to atime classification."""
    expected = _provenance("1.100.1")["mount"]
    monkeypatch.setattr(provenance, "mount_id", lambda _: 28)
    monkeypatch.setattr(
        os, "fstatvfs", lambda _: types.SimpleNamespace(f_flag=os.ST_RELATIME)
    )
    monkeypatch.setattr(
        provenance, "read_prefix", lambda *args: expected["entry"].encode()
    )
    assert provenance.mount(tmp_path, 28) == expected, (
        "mount source evidence was changed or omitted"
    )


@pytest.mark.parametrize("count", [0, 9])
def test_missing_or_excessive_stdlib_sets_refuse_before_hashing(
    library: tuple[Toolchain, Path], count: int
) -> None:
    """The bounded library-set requirement is tested on both invalid boundaries."""
    tool, directory = library
    for index in range(count):
        (directory / f"libstd-{index}.rlib").touch()
    reads = []
    with pytest.raises(ValueError, match="missing or excessive host stdlib"):
        provenance.toolchain_files(tool, lambda path: reads.append(path) or "unused")
    assert not reads, "invalid library set reached the hashing callback"
