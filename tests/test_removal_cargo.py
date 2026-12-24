"""Real Cargo builds after a removal stopped partway.

Opt in with ``RUST_CLEANUP_CARGO_ACCEPTANCE=1``. ``RUST_CLEANUP_CARGO`` may
name toolchains, such as ``1.99.1,1.100.1``, to cover both layouts. The fixture
crate here and ``removal_support.stop_at`` are plain functions, so a wider Cargo
witness harness can import them.
"""

import errno
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs real Cargo.
import typing as typ

import pytest
from removal_support import Fault, Killed, stop_at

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
        # Like a script that skips generation when its directory is there.
        'let dir = std::path::Path::new(&out).join("gen");\n'
        "if !dir.exists() { std::fs::create_dir(&dir).unwrap();\n"
        'std::fs::write(dir.join("gen.rs"), "pub const N: u8 = 1;").unwrap(); }\n'
        'println!("cargo:rerun-if-changed=build.rs"); }\n'
    ),
    "src/lib.rs": 'include!(concat!(env!("OUT_DIR"), "/gen/gen.rs"));\n',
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


def _lose_half(directory: Path) -> None:
    """Delete every other file below ``directory``, as a stop partway would."""
    files = sorted(path for path in directory.rglob("*") if path.is_file())
    for path in files[::2]:
        path.unlink()


@pytest.mark.parametrize("toolchain", TOOLCHAINS)
@pytest.mark.parametrize("stop", ["fingerprints", "bulk", "no-room"])
def test_cargo_builds_after_a_removal_without_room(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, toolchain: str, stop: str
) -> None:
    """A stop while freeing space, or giving up, leaves a buildable target."""
    crate = make_crate(tmp_path / "crate")
    build(crate, toolchain)
    target = crate / "target"
    real_rmtree = shutil.rmtree
    reached: list[Path] = []

    def remove_tree(path: Path) -> None:
        """Stop partway through the first tree of the chosen step.

        Raises
        ------
        Killed
            At the chosen step.
        """
        kind = "fingerprints" if "fingerprint" in path.name else "bulk"
        if kind == stop:
            _lose_half(path)
            reached.append(path)
            raise Killed
        real_rmtree(path)

    with monkeypatch.context() as patch:
        Fault(
            OSError(errno.ENOSPC, "full"), frozenset({1, 2}), steps=("mkdir",)
        ).install(patch)
        patch.setattr(shutil, "rmtree", remove_tree)
        with pytest.raises((Killed, CleanupError)):
            delete_directory(target)

    assert bool(reached) == (stop != "no-room"), "the requested stop happened"
    assert target.is_dir(), "the target remains"
    (crate / "src/lib.rs").touch()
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
