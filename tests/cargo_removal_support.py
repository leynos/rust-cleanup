"""A workspace with one unit of each kind, and the files a removal would take.

Partial cleanup may remove a unit only if real Cargo recovers from the loss of
any one of its files. The witnesses delete them one at a time.
"""

import dataclasses
import re
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs cp to keep hard links.
import typing as typ

import cargo_witness_support as support
import group_removal_support as by_hand
from profile_guard_support import held_guard

from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.group_removal import remove_group

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cargo_witness_support import Crate

    from rust_cleanup.group_relisting import CheckedGroup
    from rust_cleanup.profile_guard import HeldProfile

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


def checked(held: HeldProfile, profile: Path, unit: Unit) -> CheckedGroup:
    """List one unit under the guard, whatever planning would select.

    Returns
    -------
    CheckedGroup
        As the unit is now.
    """
    if unit.fingerprint.name == "fingerprint":
        root = unit.fingerprint.parent
        return by_hand.listed(
            held,
            root.relative_to(profile).as_posix(),
            GroupLayout.PER_UNIT,
            root.name,
        )
    unit_hash = unit.name.rsplit("-", 1)[1]
    return by_hand.listed(held, layout=GroupLayout.LEGACY, unit_hash=unit_hash)


def remove_whole(profile: Path, unit: Unit) -> tuple[set[str], bool]:
    """Remove one unit with the production remover, under its guard.

    Returns
    -------
    tuple[set[str], bool]
        The files and directories that went, relative to the profile, and whether
        the unit held a link group.

    Raises
    ------
    RuntimeError
        If the remover stopped before the whole unit was gone, or did not take
        exactly the unit's files.
    """
    names = {path.relative_to(profile).as_posix() for path in unit.members}
    completed = []
    with held_guard(profile.parent) as held:
        found = checked(held, profile, unit)
        reason = remove_group(found, completed)
    went = {path.relative_to(profile.name).as_posix() for path in completed}
    listed = {path for path in went if not (profile / path).exists()}
    stopped = reason is not None or went != listed
    if stopped or not names <= went:
        msg = f"stopped in {unit.kind}: {reason}, removed {sorted(went)} of {names}"
        raise RuntimeError(msg)
    return went, bool(found.links)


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


def assert_recovered(
    crate: Crate, command: tuple[str, ...], unit: Unit, after: str
) -> None:
    """Require a passing command, and nothing missing beyond what is recorded."""
    assert builds(crate, command), f"{unit.name} after {after}"  # ruff: ignore[assert] - test support.
    lost = {pattern(m, unit) for m in unit.members if not m.is_file()}
    recorded = support.EVERY_ROW["partial_removal"]["absent_after_a_passing_build"]
    missing = lost - set(recorded)
    assert not missing, f"{unit.name} after {after} missing required: {missing}"  # ruff: ignore[assert] - test support.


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
