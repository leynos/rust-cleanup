"""A workspace with one unit of each kind, and the files a removal would take.

Partial cleanup may remove a unit only if real Cargo recovers from the loss of
any one of its files. The witnesses delete them one at a time.
"""

import dataclasses
import re
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs cp to keep hard links.
import typing as typ

import removal_harness as harness
from cargo_witness_profile import lock_names

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cargo_witness_support import Crate

BUILD = ("build", "--all-targets")
# The commands whose units are deleted from, and what they are saved as.
COMMANDS = (BUILD, ("check", "--all-targets"), ("doc",))
# Unit kinds by the prefix Cargo gives a fingerprint file, longest match first.
KINDS = (
    "run-build-script",
    "build-script",
    "test-integration-test",
    "test-lib",
    "test-bin",
    "doc-lib",
    "test-bench",
    "example",
    "bin",
    "lib",
)
_HASHED = re.compile(r"[^.]*-([0-9a-f]{16})(\..*)?")
_UNIT = re.compile(r"[0-9a-f]{16}")
_PACKAGE = '[package]\nname = "{}"\nversion = "0.0.0"\nedition = "2021"\n[lib]\n{}\n'
_FILES = {
    # Writes a source file that the library includes: the OUT_DIR case.
    "build.rs": (
        'fn main() { let out = std::env::var("OUT_DIR").unwrap();\n'
        'std::fs::write(format!("{out}/gen.rs"), "pub const N: u8 = 1;").unwrap();\n'
        'println!("cargo:rerun-if-changed=build.rs"); }\n'
    ),
    "src/lib.rs": (
        'include!(concat!(env!("OUT_DIR"), "/gen.rs"));\n'
        "#[macros::keep]\npub fn kept() {}\n"
        "#[test]\nfn passes() {}\n"
    ),
    "src/main.rs": 'fn main() { println!("{}", probe::N); }\n',
    "examples/demo.rs": "fn main() { probe::kept(); }\n",
    "tests/it.rs": "#[test]\nfn integrates() { probe::kept(); }\n",
    "benches/b.rs": "#[test]\nfn measures() {}\n",
    "macros/src/lib.rs": (
        "use proc_macro::TokenStream;\n"
        "#[proc_macro_attribute]\n"
        "pub fn keep(_: TokenStream, item: TokenStream) -> TokenStream { item }\n"
    ),
    "shared/src/lib.rs": '#[no_mangle]\npub extern "C" fn shared() {}\n',
    "fixed/src/lib.rs": '#[no_mangle]\npub extern "C" fn fixed() {}\n',
}


@dataclasses.dataclass(frozen=True, slots=True)
class Unit:
    """One unit of a profile: what Cargo calls it and what removal takes."""

    name: str
    fingerprint: Path
    members: tuple[Path, ...]

    @property
    def kind(self) -> str:
        """The kind, from the file Cargo names after the unit's target."""
        names = [path.name for path in self.fingerprint.iterdir()]
        return next(
            (kind for kind in KINDS if any(n.startswith(f"{kind}-") for n in names)),
            "unknown",
        )


def write_workspace(path: Path) -> None:
    """Write the workspace over a freshly created probe crate."""
    for name, text in _FILES.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(text, "utf-8")
    (path / "Cargo.toml").write_text(
        _PACKAGE.format("probe", "") + '[dependencies]\nmacros = { path = "macros" }\n'
        '[workspace]\nmembers = ["macros", "shared", "fixed"]\n'
        'default-members = [".", "shared", "fixed"]\n',
        "utf-8",
    )
    for name, target in (
        ("macros", "proc-macro = true"),
        ("shared", 'crate-type = ["cdylib"]'),
        ("fixed", 'crate-type = ["staticlib"]'),
    ):
        (path / name / "Cargo.toml").write_text(_PACKAGE.format(name, target), "utf-8")


def _files(entry: Path) -> list[Path]:
    """List the files at or below an entry.

    Returns
    -------
    list[Path]
        The entry itself when it is a file.
    """
    return [entry] if entry.is_file() else [p for p in entry.rglob("*") if p.is_file()]


def units(profile: Path) -> list[Unit]:
    """Group a profile's files as design §11.2 does, in either layout.

    Returns
    -------
    list[Unit]
        Every unit, with the files partial cleanup would remove.

    Raises
    ------
    ValueError
        If a fingerprint directory has no hash in its name.
    """
    found = []
    for directory in sorted(profile.glob(".fingerprint/*")):
        match = _HASHED.fullmatch(directory.name)
        if match is None:
            msg = f"unhashed fingerprint directory: {directory}"
            raise ValueError(msg)
        entries = [
            entry
            for container in ("build", "deps", "native", ".")
            for entry in (profile / container).glob("*")
            if (other := _HASHED.fullmatch(entry.name)) and other[1] == match[1]
        ]
        members = [p for entry in [*entries, directory] for p in _files(entry)]
        found.append(Unit(directory.name, directory, tuple(sorted(members))))
    for unit in sorted(profile.glob("build/*/*")):
        if _UNIT.fullmatch(unit.name) and (unit / "fingerprint").is_dir():
            name = f"{unit.parent.name}-{unit.name}"
            members = tuple(sorted(_files(unit)))
            found.append(Unit(name, unit / "fingerprint", members))
    return found


def own_directories(profile: Path, unit: Unit) -> list[Path]:
    """List the directories only this unit uses, the deepest first.

    A legacy unit owns each directory named for its hash under a shared one; a
    per-unit one owns its hash directory. Shared directories stay.

    Returns
    -------
    list[Path]
        Those that are still directories.
    """
    if unit.fingerprint.name == "fingerprint":
        roots = [unit.fingerprint.parent]
    else:
        unit_hash = unit.name.rsplit("-", 1)[1]
        roots = [
            entry
            for container in (".fingerprint", "build", "deps", "native", ".")
            for entry in (profile / container).glob(f"*-{unit_hash}*")
        ]
    found = {d for r in roots for d in (r, *r.rglob("*")) if d.is_dir()}
    return sorted(found, key=lambda d: (-len(d.parts), d))


def remove_whole(profile: Path, unit: Unit) -> tuple[set[str], bool]:
    """Remove every file of one unit as the protocol does, then its directories.

    Returns
    -------
    tuple[set[str], bool]
        The files and directories that went, relative to the profile, and whether
        the unit held a link group.

    Raises
    ------
    RuntimeError
        If the protocol stopped before the whole unit was gone.
    """
    names = [str(path.relative_to(profile)) for path in unit.members]
    with harness.held_unit(profile, profile, lock_names(profile)) as held:
        members = {n: harness.identity(n, held.directory) for n in names}
        removed = harness.remove_members(
            held, members, fingerprint=str(unit.fingerprint.relative_to(profile))
        )
    if sorted(removed) != sorted(names):
        msg = f"stopped in {unit.kind}: removed {removed} of {names}"
        raise RuntimeError(msg)
    directories = own_directories(profile, unit)
    for directory in directories:
        directory.rmdir()
    names += [str(directory.relative_to(profile)) for directory in directories]
    return set(names), len({m.inode for m in members.values()}) < len(members)


def builds(crate: Crate, command: tuple[str, ...] = BUILD) -> bool:
    """Report whether an ordinary command succeeds.

    Returns
    -------
    bool
        ``False`` when Cargo fails.
    """
    try:
        crate.cargo(*command)
    except RuntimeError:
        return False
    return True


def pattern(member: Path, unit: Unit) -> str:
    """Name a member without what differs between units.

    Returns
    -------
    str
        The suffix or stem that the matrix records.
    """
    if member.suffix in {".d", ".json"}:
        return f"*{member.suffix}"
    if member.parent == unit.fingerprint and member.name.startswith("output-"):
        return "output-*"
    return member.name


def _copy(source: Path, destination: Path) -> None:
    """Copy a tree with its hard links and times, which ``copytree`` cannot."""
    cp = shutil.which("cp") or "cp"
    subprocess.run([cp, "-a", str(source), str(destination)], check=True)  # ruff: ignore[subprocess-without-shell-equals-true] - fixed copy.


def save(crate: Crate) -> Path:
    """Keep a copy of the built target, times and links included.

    Returns
    -------
    Path
        The copy, for :func:`restore`.
    """
    saved = crate.path / "saved"
    shutil.rmtree(saved, ignore_errors=True)
    _copy(crate.path / "target", saved)
    return saved


def restore(crate: Crate, saved: Path) -> None:
    """Put the target back as it was saved."""
    shutil.rmtree(crate.path / "target")
    _copy(saved, crate.path / "target")
