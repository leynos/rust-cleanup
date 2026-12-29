"""Retain native input and mount evidence for installed acceptance only.

The existing Cargo port owns admission and command execution. These helpers
only inspect its resolved toolchain and owned case directory, reusing the
cleaner's mount parser and atime predicate. They confer no deletion rights or
independent upstream toolchain authenticity guarantee.
"""

import os
import re
import typing as typ

from installed_wheel import require

from rust_cleanup.atime_mounts import MOUNTINFO, classify_sources, mount_id
from rust_cleanup.bounded_reads import DISCARD, read_prefix
from rust_cleanup.mount_table import parse_mount_entries

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from cargo_witness_support import Toolchain

TABLE_LIMIT = 1024**2
LIBRARY_LIMIT = 8
SHA256 = re.compile(r"[0-9a-f]{64}")


def toolchain_files(tool: Toolchain, digest: cabc.Callable[[Path], str]) -> dict:
    """Record the actual host library files beside the resolved compiler.

    Returns
    -------
    dict
        Canonical toolchain root, host and bounded standard-library hashes.
    """
    root = tool.cargo.parent.parent
    directory = root / "lib/rustlib" / tool.host / "lib"
    paths = sorted(directory.glob("libstd-*.rlib"))
    require(0 < len(paths) <= LIBRARY_LIMIT, "missing or excessive host stdlib")
    require(
        all(path.resolve(strict=True) == path and path.is_file() for path in paths),
        "redirected host stdlib",
    )
    return {
        "version": tool.name,
        "root": str(root),
        "host": tool.host,
        "stdlib": {path.name: digest(path) for path in paths},
    }


def mount(directory: Path, expected: int) -> dict:
    """Observe the owned directory's actual mount entry and kernel flags.

    Returns
    -------
    dict
        One raw mount line, its filesystem, mount ID, flags and atime class.
        Unknown or conflicting evidence refuses the qualification.
    """
    fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        require(mount_id(fd) == expected, "changed qualification mount")
        flags = os.fstatvfs(fd).f_flag
        table = read_prefix(MOUNTINFO, TABLE_LIMIT + 1, DISCARD)
        require(
            table is not None and len(table) <= TABLE_LIMIT, "unavailable mount table"
        )
        data = typ.cast("bytes", table)
        entries = parse_mount_entries(data)
        require(entries is not None, "malformed qualification mount table")
        selected = [
            entry for entry in typ.cast("tuple", entries) if entry.mount_id == expected
        ]
        require(len(selected) == 1, "ambiguous qualification mount")
        line = next(
            line
            for line in data.splitlines(keepends=True)
            if line.split(b" ", 1)[0] == str(expected).encode()
        )
        classified = classify_sources(expected, line, flags)
        require(
            classified.preservation_reason is None, "unsupported qualification atime"
        )
        return {
            "id": expected,
            "flags": flags,
            "filesystem": selected[0].filesystem_type.decode(
                "utf-8", "surrogateescape"
            ),
            "entry": line.decode("utf-8", "surrogateescape"),
            "atime_class": classified.atime_class.value,
        }
    finally:
        os.close(fd)


def validate(data: dict, version: str, expected_mount: int) -> None:
    """Refuse an incomplete native-provenance record before accepting a case.

    For example, standard-library presence without its actual hashes cannot
    substitute for retained provenance in this qualification lane.
    """
    tool = data["toolchain"]
    require(tool["version"] == version, "wrong provenance toolchain")
    require(bool(tool["host"]) and bool(tool["root"]), "missing toolchain origin")
    _hashes(tool["stdlib"])
    rustup = data["rustup"]
    require(
        bool(rustup["path"])
        and rustup["version"].startswith("rustup ")
        and SHA256.fullmatch(rustup["sha256"]) is not None,
        "missing Rustup provenance",
    )
    _mount_record(data["mount"], expected_mount)


def _mount_record(record: dict, expected_mount: int) -> None:
    """Require one raw entry with the declared filesystem and working atime."""
    require(record["id"] == expected_mount, "wrong provenance mount")
    data = record["entry"].encode("utf-8", "surrogateescape")
    entries = parse_mount_entries(data)
    require(entries is not None and len(entries) == 1, "ambiguous provenance mount")
    require(
        typ.cast("tuple", entries)[0].filesystem_type.decode("utf-8", "surrogateescape")
        == record["filesystem"],
        "wrong provenance filesystem",
    )
    classified = classify_sources(expected_mount, data, record["flags"])
    require(
        classified.preservation_reason is None
        and classified.atime_class.value == record["atime_class"],
        "unavailable provenance atime",
    )


def _hashes(files: dict) -> None:
    """Require the bounded host-standard-library identity set."""
    require(0 < len(files) <= LIBRARY_LIMIT, "missing host stdlib provenance")
    require(
        all(
            name.startswith("libstd-") and name.endswith(".rlib") and "/" not in name
            for name in files
        ),
        "unexpected host stdlib name",
    )
    require(
        all(SHA256.fullmatch(value) is not None for value in files.values()),
        "invalid host stdlib digest",
    )
