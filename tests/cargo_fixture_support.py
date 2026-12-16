"""Builders for hand-written Cargo artefacts used by the fallback contracts.

The fallback validates artefact *content* rather than names, so the tests need
files whose bytes match what Cargo and rustc actually write. These builders
write the smallest faithful shapes: a fingerprint JSON record with Cargo's
keys, an ``.rmeta`` prefix carrying rustc's metadata magic, an incremental
session carrying the ``RSIC`` cache magic, and a dep-info file naming Rust
sources. They never invoke a toolchain.

Every builder mirrors a byte pattern observed on a real target directory; the
magic constants are duplicated here on purpose so a change to the production
constant cannot silently make both sides agree.
"""

import json
import typing as typ

if typ.TYPE_CHECKING:
    import pathlib

# rustc writes b"rust" followed by a little-endian metadata format version.
RUSTC_METADATA_MAGIC = b"rust\0\0\0\x0a"

# rustc's incremental cache files all begin with this magic.
INCREMENTAL_MAGIC = b"RSIC"

FINGERPRINT_DOCUMENT = {
    "deps": [[12420170719622730392, "gimli", False, 14433177812979860062]],
    "local": [{"CheckDepInfo": {"checksum": False, "dep_info": "debug/x.d"}}],
    "path": 14097766643396806437,
    "profile": 9040414061990298552,
    "rustc": 5391851738765093524,
    "target": 7709716332375371761,
}


def write_fingerprint_record(
    profile: pathlib.Path, name: str = "lib-demo.json"
) -> pathlib.Path:
    """Write one valid Cargo fingerprint record below ``profile``.

    Parameters
    ----------
    profile : pathlib.Path
        Profile directory, such as ``target/debug``.
    name : str, default="lib-demo.json"
        Record file name; its enclosing directory is the crate record folder.

    Returns
    -------
    pathlib.Path
        The written record file.
    """
    record_dir = profile / ".fingerprint" / "demo-0123456789abcdef"
    record_dir.mkdir(parents=True, exist_ok=True)
    record = record_dir / name
    record.write_text(json.dumps(FINGERPRINT_DOCUMENT), encoding="utf-8")
    return record


def write_rmeta(
    profile: pathlib.Path, name: str = "libdemo-0123.rmeta"
) -> pathlib.Path:
    """Write one rustc metadata file carrying the metadata magic.

    Parameters
    ----------
    profile : pathlib.Path
        Profile directory whose ``deps`` folder receives the file.
    name : str, default="libdemo-0123.rmeta"
        File name inside ``deps``.

    Returns
    -------
    pathlib.Path
        The written metadata file.
    """
    deps = profile / "deps"
    deps.mkdir(parents=True, exist_ok=True)
    rmeta = deps / name
    rmeta.write_bytes(RUSTC_METADATA_MAGIC + b"\x00" * 24)
    return rmeta


def write_dep_info(profile: pathlib.Path, name: str = "demo-0123.d") -> pathlib.Path:
    """Write one dep-info file naming Rust sources.

    rustc writes one target line per artefact, each followed by its dependency
    list, so the opening line is ``"<targets>: <sources>"``.

    Parameters
    ----------
    profile : pathlib.Path
        Profile directory whose ``deps`` folder receives the file.
    name : str, default="demo-0123.d"
        File name inside ``deps``.

    Returns
    -------
    pathlib.Path
        The written dep-info file.
    """
    deps = profile / "deps"
    deps.mkdir(parents=True, exist_ok=True)
    dep_info = deps / name
    dep_info.write_text(
        "/work/target/deps/libdemo-0123.rmeta: /work/src/lib.rs /work/src/util.rs\n",
        encoding="utf-8",
    )
    return dep_info


def write_incremental_session(
    profile: pathlib.Path,
    *,
    crate: str = "demo-0123456789abcdef",
    session: str = "s-hp57kd7g8m-1n5isau-0123456789abcdef",
    cache_file: str = "dep-graph.bin",
) -> pathlib.Path:
    """Write one rustc incremental session carrying the cache magic.

    Parameters
    ----------
    profile : pathlib.Path
        Profile directory whose ``incremental`` folder receives the session.
    crate : str, default="demo-0123456789abcdef"
        Crate directory name Cargo derives from the package name and hash.
    session : str, default="s-hp57kd7g8m-1n5isau-0123456789abcdef"
        Session directory name rustc derives from its stamp and hash.
    cache_file : str, default="dep-graph.bin"
        Cache file whose content carries the magic.

    Returns
    -------
    pathlib.Path
        The written cache file.
    """
    directory = profile / "incremental" / crate / session
    directory.mkdir(parents=True, exist_ok=True)
    cache = directory / cache_file
    cache.write_bytes(INCREMENTAL_MAGIC + b"\x00%" + b"\x00" * 32)
    return cache
