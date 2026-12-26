"""Stop a Cargo command at chosen moments and look at its profile's locks.

A *gate* is a file a program writes to say it has arrived, and waits on. The
programs are the crate's build script, tests and binary, and wrappers around
``rustc`` and ``rustdoc``.
"""

import dataclasses
import fcntl
import os
import time
import typing as typ

from cargo_witness_profile import lock_names

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from cargo_witness_support import Crate, Toolchain

_PATIENCE_SECONDS = 100
_GATE = """
pub fn gate(stage: &str) {{
    let at = "{gates}";
    std::fs::write(format!("{{at}}/ready-{{stage}}"), "").unwrap();
    let go = std::path::PathBuf::from(format!("{{at}}/go-{{stage}}"));
    for _ in 0..{looks} {{
        if go.exists() {{ return; }}
        std::thread::sleep(std::time::Duration::from_millis(20));
    }}
}}
"""
_WRAPPER = """#!/bin/sh
case " $* " in *" --crate-name probe "*)
    : > "{gates}/ready-{tool}"
    tries=0
    while [ ! -e "{gates}/go-{tool}" ] && [ "$tries" -lt {looks} ]; do
        sleep 0.02
        tries=$((tries + 1))
    done ;;
esac
exec "{real}" "$@"
"""
_SOURCES = {
    "build.rs": 'include!("gate.rs");\nfn main() { gate("build-script"); }\n',
    "src/lib.rs": (
        '//! ```\n//! probe::gate("doctest");\n//! ```\ninclude!("../gate.rs");\n'
        '#[test]\nfn passes() { gate("unit-test"); }\n'
    ),
    "src/main.rs": 'fn main() { probe::gate("run"); }\n',
}


def gated(crate: Crate, gates: Path) -> Crate:
    """Give the crate and its toolchain gates to stop at.

    Returns
    -------
    Crate
        The crate, built through the wrappers.
    """
    looks = _PATIENCE_SECONDS * 50
    (crate.path / "gate.rs").write_text(_GATE.format(gates=gates, looks=looks), "utf-8")
    for name, source in _SOURCES.items():
        (crate.path / name).write_text(source, "utf-8")
    (gates / "bin").mkdir()
    for tool in ("rustc", "rustdoc"):
        real = crate.toolchain.rustc.with_name(tool)
        wrapper = gates / "bin" / tool
        script = _WRAPPER.format(gates=gates, tool=tool, real=real, looks=looks)
        wrapper.write_text(script, "utf-8")
        wrapper.chmod(0o700)
    toolchain: Toolchain = dataclasses.replace(
        crate.toolchain, rustc=gates / "bin/rustc"
    )
    return dataclasses.replace(crate, toolchain=toolchain)


def at_each_gate[Seen](
    crate: Crate,
    arguments: cabc.Sequence[str],
    gates: Path,
    look: cabc.Callable[[], Seen],
) -> tuple[dict[str, Seen], int, str]:
    """Run a command, looking once at every gate it arrives at.

    Returns
    -------
    tuple[dict[str, Seen], int, str]
        What was seen at each stage, the exit status, and the output.
    """
    seen: dict[str, Seen] = {}
    process = crate.start(arguments)
    end = time.monotonic() + _PATIENCE_SECONDS
    try:
        while process.poll() is None and time.monotonic() < end:
            for ready in gates.glob("ready-*"):
                stage = ready.name.removeprefix("ready-")
                if stage not in seen:
                    seen[stage] = look()
                    (gates / f"go-{stage}").touch()
            time.sleep(0.01)
        output = process.communicate(timeout=_PATIENCE_SECONDS)[0]
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()
    return seen, process.returncode, output.decode(errors="replace")


def lock_state(path: Path) -> str:
    """Say how another open file description holds a lock file.

    Returns
    -------
    str
        ``absent``, ``free``, ``shared``, or ``exclusive``.
    """
    try:
        descriptor = os.open(path, os.O_RDWR | os.O_NOFOLLOW)
    except FileNotFoundError:
        return "absent"
    try:
        for operation, found in ((fcntl.LOCK_EX, "free"), (fcntl.LOCK_SH, "shared")):
            try:
                fcntl.flock(descriptor, operation | fcntl.LOCK_NB)
            except BlockingIOError:
                continue
            return found
        return "exclusive"
    finally:
        os.close(descriptor)


def present_locks(profile: Path) -> list[Path]:
    """List the lock files a profile holds, the whole set a guard would take.

    Returns
    -------
    list[pathlib.Path]
        In name order.
    """
    return [profile / name for name in sorted(lock_names(profile))]


def units(profile: Path) -> dict[str, tuple[int, int, int]]:
    """Record every file and directory that belongs to a unit of a profile.

    Returns
    -------
    dict[str, tuple[int, int, int]]
        Path to inode, size, and modification time; uplifted outputs and lock
        files are not units.
    """
    found = {}
    for container in (".fingerprint", "build", "deps"):
        for path in (profile / container).rglob("*"):
            status = path.lstat()
            found[str(path.relative_to(profile))] = (
                status.st_ino,
                status.st_size,
                status.st_mtime_ns,
            )
    return found
