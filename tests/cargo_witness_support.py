"""Run real Cargo against tiny crates while chosen profile locks are held.

The witness modules use this to show which lock files exclude which commands.
Nothing here downloads anything: toolchains are installed beforehand, and the
probe crate has no dependencies.
"""

import contextlib
import dataclasses
import functools
import json
import operator
import os
import selectors
import shutil
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs resolved toolchain binaries without a shell.
import tempfile
import time
import typing as typ
from pathlib import Path

import pytest
from cargo_witness_profile import (
    held,
    is_locked,
    lock_names,
    snapshot,
    waits_for_a_profile,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

ROOT = Path(__file__).parents[1]
MATRIX = json.loads((ROOT / "docs/design/cargo-lock-matrix.json").read_text("utf-8"))
# Not ``target/``: a directory of that name breaks package discovery.
WORK = ROOT / "build/cargo-witness"
MODE_VARIABLE = "RUST_CLEANUP_CARGO_WITNESS"
# Names one more toolchain that must behave as the newest row does.
EXTRA_VARIABLE = "RUST_CLEANUP_CARGO_WITNESS_EXTRA"
EVERY_ROW = MATRIX["every_row"]
# A command that has neither exited nor started waiting by then has hung.
DEADLINE_SECONDS = 120.0


@dataclasses.dataclass(frozen=True, slots=True)
class Toolchain:
    """The binaries of one installed toolchain."""

    name: str
    cargo: Path
    rustc: Path
    host: str


@dataclasses.dataclass(frozen=True, slots=True)
class Witness:
    """What one command did while a set of locks was held."""

    waited: bool
    differed_at_wait: bool
    changed: bool
    returncode: int
    output: str
    # Lock files the harness did not hold, and whether Cargo held each.
    others: dict[str, bool]


def rows() -> list[dict[str, typ.Any]]:
    """Return the certified rows, and the extra toolchain's when one is named.

    Returns
    -------
    list[dict[str, typ.Any]]
        The extra toolchain is held to the newest row.
    """
    certified = MATRIX["certified_rows"]
    listed = [seen for seen in MATRIX["observed"] if seen["cargo"] in certified]
    extra = os.environ.get(EXTRA_VARIABLE)
    return listed + ([listed[-1] | {"cargo": extra}] if extra else [])


def uncertified() -> list[dict[str, typ.Any]]:
    """Return the observed versions that have no certified row.

    Returns
    -------
    list[dict[str, typ.Any]]
        Their observations.
    """
    certified = MATRIX["certified_rows"]
    return [seen for seen in MATRIX["observed"] if seen["cargo"] not in certified]


# One case per certified row, named by its version.
ROWS = pytest.mark.parametrize("row", rows(), ids=operator.itemgetter("cargo"))


def advice(version: str) -> str:
    """Say what to do when a witness for ``version`` fails.

    Returns
    -------
    str
        The next step, for the failure message.
    """
    if version == os.environ.get(EXTRA_VARIABLE):
        return (
            f"{version} behaves differently from the newest certified row. Do not"
            " edit the matrix to make this job pass: rerun `make cargo-witness`"
            " locally, then add a row or change the set and design §11.6 in a"
            " reviewed pull request. Until then the release is not certified."
        )
    return f"Cargo {version} no longer matches docs/design/cargo-lock-matrix.json."


def require(version: str) -> Toolchain:
    """Resolve a toolchain, or skip or fail as the opt-in mode says.

    Returns
    -------
    Toolchain
        The installed toolchain.
    """
    mode = os.environ.get(MODE_VARIABLE)
    if not mode:
        pytest.skip(f"set {MODE_VARIABLE}=1 to witness real Cargo")
    found = installed(version)
    if found is None:
        reason = f"toolchain {version} is missing: make cargo-witness-toolchains"
        if mode == "required":
            pytest.fail(reason)
        pytest.skip(reason)
    return found


@functools.cache
def installed(name: str) -> Toolchain | None:
    """Resolve an installed toolchain without ever installing one.

    Returns
    -------
    Toolchain | None
        The toolchain's binaries, or ``None`` when it is not installed.
    """
    rustup = shutil.which("rustup")
    if rustup is None:
        return None
    found = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed rustup query, no shell.
        [rustup, "which", "--toolchain", name, "cargo"],
        capture_output=True,
        check=False,
        env=os.environ | {"RUSTUP_AUTO_INSTALL": "0"},
        text=True,
        timeout=DEADLINE_SECONDS,
    )
    if found.returncode:
        return None
    cargo = Path(found.stdout.strip())
    rustc = cargo.with_name("rustc")
    version = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - resolved rustc, no shell.
        [str(rustc), "-vV"],
        capture_output=True,
        check=True,
        text=True,
        timeout=DEADLINE_SECONDS,
    ).stdout
    host = next(line for line in version.splitlines() if line.startswith("host: "))
    return Toolchain(name, cargo, rustc, host.removeprefix("host: "))


@dataclasses.dataclass(frozen=True, slots=True)
class Crate:
    """A one-package crate and the toolchain that builds it."""

    path: Path
    toolchain: Toolchain
    build_dir: str = "target"
    target_dir: str = "target"

    @classmethod
    def create(
        cls, path: Path, toolchain: Toolchain, build_dir: str = "target"
    ) -> Crate:
        """Write a crate into an empty directory.

        Returns
        -------
        Crate
            A crate with a library, a binary, and one test.
        """
        (path / "src").mkdir(parents=True)
        (path / "Cargo.toml").write_text(
            '[package]\nname = "probe"\nversion = "0.0.0"\nedition = "2021"\n'
            "[workspace]\n",
            "utf-8",
        )
        (path / "src/main.rs").write_text("fn main() { probe::probe(); }\n", "utf-8")
        crate = cls(path, toolchain, build_dir)
        crate.edit()
        return crate

    def edit(self) -> None:
        """Change the source, so that the next command has to write."""
        (self.path / "src/lib.rs").write_text(
            f"/// Do nothing ({time.monotonic_ns()}).\npub fn probe() {{}}\n"
            "#[test]\nfn passes() {}\n",
            "utf-8",
        )

    def profile(self, name: str = "debug", *, triple: bool = False) -> Path:
        """Locate a profile directory of the target.

        Returns
        -------
        Path
            The directory, which need not exist yet.
        """
        base = self.path / "target"
        return (base / self.toolchain.host if triple else base) / name

    def start(self, arguments: cabc.Sequence[str]) -> subprocess.Popen[bytes]:
        """Start one offline Cargo command with a minimal environment.

        The target and build directories are always given, so that a user's
        Cargo configuration cannot move them. ``build.target`` cannot be
        overridden that way; :meth:`finish` detects it. Cargo leads its own
        session, so that it and its compilers can be stopped together.

        Returns
        -------
        subprocess.Popen[bytes]
            The process, its two streams joined.
        """
        kept = ("PATH", "HOME", "CARGO_HOME", "RUSTUP_HOME", "TMPDIR")
        environment = {key: os.environ[key] for key in kept if key in os.environ}
        environment |= {
            "RUSTC": str(self.toolchain.rustc),
            "RUSTDOC": str(self.toolchain.rustc.with_name("rustdoc")),
            "PATH": f"{self.toolchain.cargo.parent}{os.pathsep}{os.environ['PATH']}",
            "CARGO_TARGET_DIR": str(self.path / self.target_dir),
            "CARGO_BUILD_BUILD_DIR": str(self.path / self.build_dir),
            "CARGO_BUILD_RUSTC_WRAPPER": "",
            "CARGO_TERM_COLOR": "never",
        }
        return subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - resolved cargo, no shell.
            [str(self.toolchain.cargo), *arguments, "--offline"],
            cwd=self.path,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    def finish(self, *arguments: str) -> tuple[int, str]:
        """Run one command to its end, whatever its exit status.

        Returns
        -------
        tuple[int, str]
            The exit status and the output.

        Raises
        ------
        RuntimeError
            If the command waits for a profile lock, or writes elsewhere
            because a configuration file sets ``build.target``.
        """
        process = self.start(arguments)
        try:
            output = process.communicate(timeout=DEADLINE_SECONDS)[0]
        finally:
            _stop(process)
        text = output.decode(errors="replace")
        if waits_for_a_profile(output):
            msg = f"cargo {' '.join(arguments)} waited: {text}"
            raise RuntimeError(msg)
        # A configured target adds ``target/<triple>/<profile>``, while host
        # lock files still appear in ``target/debug``.
        elsewhere = next((self.path / "target").glob("*/*/.cargo*lock"), None)
        if "--target" not in arguments and elsewhere:
            msg = (
                f"Cargo wrote {elsewhere.parent}: a Cargo configuration file sets"
                " build.target; unset it to run the witnesses"
            )
            raise RuntimeError(msg)
        return process.returncode, text

    def cargo(self, *arguments: str) -> None:
        """Run one command that must succeed.

        Raises
        ------
        RuntimeError
            If it fails, or as :meth:`finish` raises.
        """
        status, output = self.finish(*arguments)
        if status:
            msg = f"cargo {' '.join(arguments)}: {output}"
            raise RuntimeError(msg)


def _stop(process: subprocess.Popen[bytes]) -> None:
    """Kill and reap an unfinished Cargo and the compilers it started."""
    if process.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()


@contextlib.contextmanager
def probe_crate(
    toolchain: Toolchain, build_dir: str = "target"
) -> cabc.Generator[Crate]:
    """Lend a crate in a directory of its own, removed when the case passes.

    Yields
    ------
    Crate
        A fresh crate; a failing case leaves it behind to be read.
    """
    WORK.mkdir(parents=True, exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix=f"{toolchain.name}-", dir=WORK))
    # A failing case keeps its crate: deliberately no ``finally``.
    yield Crate.create(path, toolchain, build_dir)  # ruff: ignore[fallible-context-manager]
    shutil.rmtree(path)


def _read_until_waiting(process: subprocess.Popen[bytes]) -> tuple[bool, bytes]:
    """Read output until Cargo waits for a profile lock or exits.

    Returns
    -------
    tuple[bool, bytes]
        Whether Cargo is waiting, and the output so far.

    Raises
    ------
    TimeoutError
        If neither happens before the deadline.
    """
    stream = typ.cast("typ.IO[bytes]", process.stdout)
    output = b""
    end = time.monotonic() + DEADLINE_SECONDS
    with selectors.DefaultSelector() as selector:
        selector.register(stream, selectors.EVENT_READ)
        while selector.select(max(0.0, end - time.monotonic())):
            chunk = os.read(stream.fileno(), 4096)
            if not chunk:
                return False, output
            output += chunk
            if waits_for_a_profile(output):
                return True, output
    msg = f"cargo neither waited nor exited: {output!r}"
    raise TimeoutError(msg)


def witness(
    crate: Crate,
    arguments: cabc.Sequence[str],
    profile: Path,
    locks: cabc.Iterable[Path],
) -> Witness:
    """Run a command while holding ``locks`` and report what it did.

    Returns
    -------
    Witness
        Whether it waited, and whether ``profile`` changed before and after the
        locks were released.
    """
    locks = list(locks)
    before = snapshot(profile)
    with held(locks):
        process = crate.start(arguments)
        try:
            waited, output = _read_until_waiting(process)
            if not waited:
                process.wait(timeout=DEADLINE_SECONDS)
            during = snapshot(profile)
            others = {
                name: is_locked(profile / name)
                for name in lock_names(profile) - {path.name for path in locks}
            }
        except BaseException:
            _stop(process)
            raise
    try:
        output += process.communicate(timeout=DEADLINE_SECONDS)[0]
    finally:
        _stop(process)
    return Witness(
        waited,
        during != before,
        snapshot(profile) != before,
        process.returncode,
        output.decode(errors="replace"),
        others,
    )
