"""Real Cargo builds after a removal stopped partway.

Opt in with ``RUST_CLEANUP_CARGO_ACCEPTANCE=1``. ``RUST_CLEANUP_CARGO`` may
name toolchains, such as ``1.99.1,1.100.1``, to cover both layouts. The fixture
crate and :func:`stop_at` are plain functions, so a wider Cargo witness harness
can import them.
"""

import contextlib
import errno
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs real Cargo.
import typing as typ

import pytest
from removal_support import Fault, Killed

from rust_cleanup import CleanupError
from rust_cleanup.removal import delete_directory

if typ.TYPE_CHECKING:
    from pathlib import Path

pytestmark = [
    pytest.mark.skipif(
        os.environ.get("RUST_CLEANUP_CARGO_ACCEPTANCE") != "1",
        reason="set RUST_CLEANUP_CARGO_ACCEPTANCE=1 to build with real Cargo",
    ),
    pytest.mark.timeout(600),
]

TOOLCHAINS = os.environ.get("RUST_CLEANUP_CARGO", "stable").split(",")
_SOURCES = {
    "Cargo.toml": (
        '[package]\nname = "witness"\nversion = "0.0.0"\nedition = "2021"\n'
        "[workspace]\n"
    ),
    "build.rs": (
        'fn main() { let out = std::env::var("OUT_DIR").unwrap();\n'
        'std::fs::write(format!("{out}/gen.rs"), "pub const N: u8 = 1;").unwrap();\n'
        'println!("cargo:rerun-if-changed=build.rs"); }\n'
    ),
    "src/lib.rs": 'include!(concat!(env!("OUT_DIR"), "/gen.rs"));\n',
}


def make_crate(root: Path) -> Path:
    """Write a crate whose build script generates source.

    Returns
    -------
    Path
        The crate directory.
    """
    for name, text in _SOURCES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def build(crate: Path, toolchain: str, *arguments: str) -> None:
    """Build the crate into its own ``target`` and fail on any error."""
    target = str(crate / "target")
    env = os.environ | {
        "CARGO_TARGET_DIR": target,
        "CARGO_BUILD_BUILD_DIR": target,
        "CARGO_BUILD_RUSTC_WRAPPER": "",
        "RUSTUP_AUTO_INSTALL": "0",
    }
    done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv.
        ["cargo", f"+{toolchain}", "build", "--offline", *arguments],  # ruff: ignore[start-process-with-partial-path] - the test wants the toolchain on PATH.
        cwd=crate,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr


def host_triple(toolchain: str) -> str:
    """Return the host triple the toolchain builds for.

    Returns
    -------
    str
        The triple.
    """
    text = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv.
        ["rustc", f"+{toolchain}", "-vV"],  # ruff: ignore[start-process-with-partial-path] - the test wants the toolchain on PATH.
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return next(
        line.split()[1] for line in text.splitlines() if line.startswith("host:")
    )


def stop_at(target: Path, monkeypatch: pytest.MonkeyPatch, fault: Fault) -> None:
    """Remove ``target`` until ``fault`` stops it, if it gets that far."""
    with monkeypatch.context() as patch:
        fault.install(patch)
        with contextlib.suppress(Killed, CleanupError):
            delete_directory(target)


@pytest.mark.parametrize("toolchain", TOOLCHAINS)
@pytest.mark.parametrize(
    "stop",
    [
        ("rename", 1),
        ("rename", 2),
        ("rename", 3),
        ("fsync", 2),
        ("unlink", 1),
        ("unlink", 4),
        ("unlink", 12),
    ],
)
def test_cargo_builds_after_a_stopped_removal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    toolchain: str,
    stop: tuple[str, int],
) -> None:
    """The next ordinary and triple builds succeed."""
    crate = make_crate(tmp_path / "crate")
    triple = ("--target", host_triple(toolchain))
    build(crate, toolchain)
    build(crate, toolchain, *triple)
    build(crate, toolchain, "--release")

    stop_at(
        crate / "target",
        monkeypatch,
        Fault(Killed(), frozenset({stop[1]}), steps=(stop[0],)),
    )

    build(crate, toolchain, *triple)
    build(crate, toolchain)


@pytest.mark.parametrize("toolchain", TOOLCHAINS)
def test_cargo_builds_when_the_triple_cannot_move_and_the_host_has_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, toolchain: str
) -> None:
    """Fingerprints naming the lost host output do not strand the triple."""
    crate = make_crate(tmp_path / "crate")
    triple = host_triple(toolchain)
    build(crate, toolchain, "--target", triple)
    real = os.rename

    def refuse(source: str, destination: str) -> None:
        """Refuse to move the triple directory.

        Raises
        ------
        OSError
            For the triple directory.
        """
        if os.path.basename(source) == triple:  # ruff: ignore[os-path-basename] - os.rename hands over str.
            raise OSError(errno.EBUSY, "busy")
        real(source, destination)

    monkeypatch.setattr(os, "rename", refuse)
    with pytest.raises(CleanupError, match="cannot move"):
        delete_directory(crate / "target")

    assert not (crate / "target/debug").exists(), "the host profile has gone"
    assert (crate / "target" / triple).is_dir(), "the triple profile stayed"
    monkeypatch.setattr(os, "rename", real)
    build(crate, toolchain, "--target", triple)


@pytest.mark.parametrize("toolchain", TOOLCHAINS)
def test_cargo_builds_after_a_full_disk_removal_stopped_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, toolchain: str
) -> None:
    """Fingerprints go first, so a half-deleted unit is rebuilt."""
    crate = make_crate(tmp_path / "crate")
    build(crate, toolchain)
    full = OSError(errno.ENOSPC, "full")
    target = crate / "target"
    records = list(target.rglob("gen.rs"))
    assert records, "the build script generated its source"
    with monkeypatch.context() as patch:
        patch.setattr(
            "rust_cleanup.removal._hold", lambda _target: (_ for _ in ()).throw(full)
        )
        real_rmtree = shutil.rmtree

        def stop_in_place(path: Path) -> None:
            """Lose the generated source, then stop.

            Raises
            ------
            Killed
                When the target is removed.
            """
            if path == target:
                records[0].unlink()
                raise Killed
            real_rmtree(path)

        patch.setattr(shutil, "rmtree", stop_in_place)
        with pytest.raises(Killed):
            delete_directory(target)

    build(crate, toolchain)


@pytest.mark.parametrize("toolchain", TOOLCHAINS)
def test_the_witness_crate_breaks_when_generated_source_alone_is_lost(
    tmp_path: Path, toolchain: str
) -> None:
    """Control: without this failure the cases above would prove nothing."""
    crate = make_crate(tmp_path / "crate")
    build(crate, toolchain)
    for generated in (crate / "target").rglob("gen.rs"):
        generated.unlink()
    (crate / "src/lib.rs").touch()

    with pytest.raises(AssertionError, match=r"gen\.rs"):
        build(crate, toolchain)
