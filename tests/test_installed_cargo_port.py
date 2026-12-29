"""Provide the opt-in serial unmanaged Cargo boundary for installed witnesses.

Admission rejects managed wrappers, inherited Cargo configuration and unsupported
selection before resolving already provisioned toolchains. The bounded command
adapter records real Cargo, rustc and rustdoc identity and invokes
installed_native_provenance for the observed layout. installed_support supplies
owned cases, installed_wheel supplies checked execution, and installed_native_versions
pins the certified Cargo revisions. This adapter supplies no managed admission
or concurrency qualification.
"""

import hashlib
import os
import re
import shutil
import time
import typing as typ
from pathlib import Path

import cargo_witness_support as witness
import installed_native_provenance as provenance
from cargo_witness_profile import waits_for_a_profile
from installed_native_versions import REVISIONS
from installed_wheel import checked, require
from test_installed_files import note

if typ.TYPE_CHECKING:
    from installed_support import Case


def digest(path: Path) -> str:
    """Hash a confirmed file.

    Returns
    -------
    str
        A SHA-256 digest independent of timestamps.
    """
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def admission(case: Case) -> None:
    """Require an explicitly surveyed unmanaged host before toolchain lookup."""
    require(__debug__, "admission requires Python assertions enabled")
    required = {
        witness.MODE_VARIABLE: "required",
        "RUSTUP_AUTO_INSTALL": "0",
        "RUST_CLEANUP_INSTALLED_ADMISSION": "unmanaged-serial",
    }
    for name, expected in required.items():
        require(os.getenv(name) == expected, f"required setting missing: {name}")
    for name in (witness.EXTRA_VARIABLE, "PYTEST_XDIST_WORKER"):
        require(name not in os.environ, f"unsupported selection: {name}")
    project = case.check()
    assert not any(
        shutil.which(tool)
        for tool in ("build-limits-rustc", "build-limits-rustdoc", "guildmaster")
    ), "managed host requires supervised commands"
    rejected = {
        key
        for key in os.environ
        if key.startswith(("CARGO_", "RUSTC", "RUSTDOC", "RUSTFLAGS"))
        and key not in {"CARGO_HOME", "CARGO_TERM_COLOR"}
    }
    assert not rejected, sorted(rejected)
    homes = {Path.home() / ".cargo", Path(os.getenv("CARGO_HOME", ".cargo"))}
    homes.update(p / ".cargo" for p in (project, *project.parents))
    for directory in homes:
        for name in ("config", "config.toml"):
            assert not os.path.lexists(directory / name), directory


def _run(case: Case, argv: tuple[str, ...], environment: dict[str, str]) -> str:
    """Keep Cargo and its children under the same bounded timeout.

    Returns
    -------
    str
        Standard output of a successful, uncontended command.
    """
    command = ("/usr/bin/timeout", "--kill-after=1", "115", *argv)
    project = case.check()
    before = time.monotonic()
    result = checked(project, environment, *command)
    note(
        argv=[Path(argv[0]).name, *argv[1:]],
        status=result.exit_code,
        seconds=round(time.monotonic() - before, 4),
    )
    error = result.stderr or ""
    assert result.exit_code == 0, error[-1600:]
    assert not waits_for_a_profile((error + "\n").encode()), error[-1600:]
    case.check()
    return result.stdout or ""


def _environment(case: Case, tool: witness.Toolchain) -> dict[str, str]:
    """Specify the private Cargo paths and vetted toolchain.

    Returns
    -------
    dict
        The entire process environment after env cleans it.
    """
    return case.environment() | {
        "PATH": f"{tool.cargo.parent}:/usr/bin:/bin",
        "RUSTC": str(tool.rustc),
        "RUSTDOC": str(tool.rustc.with_name("rustdoc")),
        "CARGO_TARGET_DIR": str(case.target),
        "CARGO_BUILD_BUILD_DIR": str(case.target),
        "CARGO_NET_OFFLINE": "true",
        "CARGO_BUILD_JOBS": "1",
        "CARGO_TERM_COLOR": "never",
    }


def resolve(case: Case, version: str) -> witness.Toolchain:
    """Validate all three adjacent tools and their host standard library.

    Returns
    -------
    Toolchain
        The pinned local toolchain with its observed host.
    """
    admission(case)
    assert version in REVISIONS, version
    tool = _installed(case, version)
    for name in ("cargo", "rustc", "rustdoc"):
        path = tool.cargo.with_name(name)
        assert path.resolve(strict=True) == path, path
        assert path.is_file(), path
        text = _run(case, (str(path), "-vV"), _environment(case, tool))
        assert text.startswith(f"{name} {version} "), text
        fields = dict(line.split(": ", 1) for line in text.splitlines() if ": " in line)
        assert fields["host"] == tool.host, fields
        assert fields["release"] == version, fields
        assert re.fullmatch(r"[0-9a-f]{40}", fields["commit-hash"]), fields
        if name == "cargo":
            assert fields["commit-hash"].startswith(REVISIONS[version]), fields
        note(program=name, version=text.strip(), digest=digest(path))
    _provenance(case, tool)
    return tool


def _installed(case: Case, version: str) -> witness.Toolchain:
    """Resolve only provisioned tools through finite output captures.

    Returns
    -------
    Toolchain
        The existing witness value, without automatic installation.
    """
    rustup = shutil.which("rustup")
    require(rustup is not None, "installed Rustup is unavailable")
    environment = {
        key: value
        for key, value in os.environ.items()
        if key in {"PATH", "HOME", "CARGO_HOME", "RUSTUP_HOME", "LANG"}
    } | {"RUSTUP_AUTO_INSTALL": "0"}
    located = checked(
        case.check(), environment, str(rustup), "which", "--toolchain", version, "cargo"
    )
    cargo_path = Path((located.stdout or "").strip())
    require(cargo_path.is_absolute(), "toolchain path is not absolute")
    rustc = cargo_path.with_name("rustc")
    observed = checked(case.check(), environment, str(rustc), "-vV").stdout or ""
    hosts = [
        line.removeprefix("host: ")
        for line in observed.splitlines()
        if line.startswith("host: ")
    ]
    require(
        len(hosts) == 1 and re.fullmatch(r"[a-zA-Z0-9_.-]+", hosts[0]),
        "unknown toolchain host",
    )
    return witness.Toolchain(version, cargo_path, rustc, hosts[0])


def _provenance(case: Case, tool: witness.Toolchain) -> None:
    """Retain actual Rustup, standard-library and mount evidence after admission."""
    rustup = Path(shutil.which("rustup") or "/unavailable/rustup").resolve(strict=True)
    version = _run(
        case,
        (str(rustup), "--version"),
        _environment(case, tool) | {"RUSTUP_AUTO_INSTALL": "0"},
    )
    note(
        native_provenance={
            "rustup": {
                "path": str(rustup),
                "version": version.strip(),
                "sha256": digest(rustup),
            },
            "toolchain": provenance.toolchain_files(tool, digest),
            "mount": provenance.mount(case.root, case.mount_id),
        }
    )


def cargo(case: Case, tool: witness.Toolchain, arguments: tuple[str, ...]) -> str:
    """Invoke a fixed witness command with separate JSON and diagnostic streams.

    Returns
    -------
    str
        Cargo stdout. A clean returns no compiler records.
    """
    require(tool.name in REVISIONS, "unverified toolchain")
    require(re.fullmatch(r"[a-zA-Z0-9_.-]+", tool.host), "unexpected host triple")
    commands = (("build", "--all-targets"), ("check", "--all-targets"), ("test",))
    profiles = ((), ("--target", tool.host), ("--profile", "acceptance"))
    fixed = {command + profile for command in commands for profile in profiles}
    require(
        arguments in fixed | {("build",), ("check",), ("clean",)},
        "unexpected Cargo arguments",
    )
    flags = () if arguments == ("clean",) else ("-j1", "--message-format=json")
    argv = (str(tool.cargo), *arguments, "--offline", *flags)
    output = _run(case, argv, _environment(case, tool))
    nested = {p.parent.parent.name for p in case.target.glob("*/*/.cargo*lock")}
    expected = {tool.host} if "--target" in arguments else set()
    assert nested == expected, "unexpected cross-target output"
    return output


def verify_binary(case: Case, profile: Path) -> None:
    """Execute only the predetermined binary under the owned profile."""
    binary = profile / "probe"
    target = case.check() / "target"
    assert binary.is_relative_to(target), binary
    assert binary.resolve(strict=True) == binary, binary
    assert binary.is_file(), binary
    assert _run(case, (str(binary),), case.environment()).strip() == "1", (
        "wrong program output"
    )
