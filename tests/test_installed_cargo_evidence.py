"""Independent file, unit and Cargo JSON oracles for the installed witness."""

import dataclasses
import json
import stat
import typing as typ
from pathlib import Path

import cargo_removal_support as removal
from test_installed_cargo_port import digest
from test_installed_files import note

if typ.TYPE_CHECKING:
    from test_installed_files import FileMap

type Row = dict[str, typ.Any]


def _reported(value: str, target: Path) -> Path:
    """Confine a Cargo filename before checking its existence.

    Returns
    -------
    Path
        A canonical existing file or directory under the case target.
    """
    path = Path(value)
    assert path.is_absolute(), path
    assert path.is_relative_to(target), path
    assert ".." not in path.parts, path
    assert path.resolve(strict=True) == path, path
    return path


@dataclasses.dataclass(frozen=True, slots=True)
class Build:
    """Nonempty verified compiler observations and build-script outputs."""

    records: tuple[Row, ...]
    generated: tuple[Path, ...]
    products: dict[Path, str]

    def library(self) -> Row:
        """Find the library independently of fingerprint names.

        Returns
        -------
        Row
            The unique non-test library belonging to the probe.
        """
        matches = [
            r
            for r in self.records
            if r["target"]["name"] == "probe"
            and r["target"]["kind"] == ["lib"]
            and not r["profile"]["test"]
        ]
        assert len(matches) == 1, f"expected one probe library, got {len(matches)}"
        return matches[0]

    def identities(self) -> set[tuple]:
        """Separate local identities even when names coincide across targets.

        Returns
        -------
        set
            Distinct package, target, test and output identities.
        """
        return {
            (
                row["package_id"],
                row["target"]["name"],
                tuple(row["target"]["kind"]),
                row["profile"]["test"],
                tuple(row["filenames"]),
            )
            for row in self.records
        }


def _successful_records(output: str) -> list[Row]:
    """Require a single terminal success before trusting any outputs.

    Returns
    -------
    list
        Parsed Cargo records in emission order.
    """
    rows = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
    finishes = [row for row in rows if row["reason"] == "build-finished"]
    assert len(finishes) == 1, finishes
    assert finishes[0] is rows[-1], finishes
    assert rows[-1]["success"] is True, finishes
    return rows


def _verify_artefact(row: Row, target: Path) -> None:
    """Verify local source, flags and confined output names for one compiler result."""
    source = Path(row["target"]["src_path"])
    assert source.is_relative_to(target.parent), source
    assert source.resolve(strict=True) == source, source
    assert row["package_id"].startswith(f"path+{target.parent.as_uri()}"), row[
        "package_id"
    ]
    assert type(row["fresh"]) is bool, row["target"]["name"]
    assert type(row["profile"]["test"]) is bool, row["target"]["name"]
    assert row["filenames"], row["target"]["name"]
    assert all(_reported(n, target).is_file() for n in row["filenames"]), row["target"][
        "name"
    ]
    if row["executable"] is not None:
        assert _reported(row["executable"], target).is_file(), row["target"]["name"]


def _product_digests(artefacts: tuple[Row, ...]) -> dict[Path, str]:
    """Hash each reported compiler product after confinement checks.

    Returns
    -------
    dict
        Digests by output path, including non-executable libraries.
    """
    outputs = {Path(name) for row in artefacts for name in row["filenames"]}
    outputs.update(
        Path(row["executable"]) for row in artefacts if row["executable"] is not None
    )
    return {p: digest(p) for p in outputs}


def parse(output: str, target: Path) -> Build:
    """Require a successful terminal record and confined compiler outputs.

    Returns
    -------
    Build
        Every compiler record, including dependencies.
    """
    rows = _successful_records(output)
    artefacts = tuple(row for row in rows if row["reason"] == "compiler-artifact")
    assert artefacts, "no compiler output"
    for row in artefacts:
        _verify_artefact(row, target)
    generated = tuple(
        _reported(row["out_dir"], target) / "gen.rs"
        for row in rows
        if row["reason"] == "build-script-executed"
    )
    built = Build(artefacts, generated, _product_digests(artefacts))
    assert len(built.identities()) == len(artefacts), "duplicate compiler result"
    library = built.library()
    assert Path(library["target"]["src_path"]) == target.parent / "src/lib.rs", library[
        "target"
    ]["src_path"]
    return built


def _reported_library(build: Build, profile: Path, suffix: str) -> list[Path]:
    """Constrain library results to the profile for this invocation.

    Returns
    -------
    list
        Cargo filenames with the required library suffix.
    """
    reported = [Path(p) for p in build.library()["filenames"] if p.endswith(suffix)]
    assert reported, profile
    assert all(p.is_relative_to(profile) for p in reported), reported
    return reported


def library_unit(profile: Path, build: Build, *, check: bool) -> removal.Unit:
    """Match Cargo's reported library by actual file identity.

    Returns
    -------
    Unit
        A check-only rmeta or compiled rlib, allowing uplifted hard links.
    """
    suffix = ".rmeta" if check else ".rlib"
    reported = _reported_library(build, profile, suffix)
    matches = [
        unit
        for unit in removal.units(profile)
        if unit.kind == "lib"
        and (unit.fingerprint / "lib-probe").is_file()
        and any(
            path.suffix == suffix and any(path.samefile(p) for p in reported)
            for path in unit.members
        )
    ]
    assert len(matches) == 1, f"expected one probe library, got {len(matches)}"
    return matches[0]


def _files(snapshot: FileMap) -> dict[Path, tuple[int, ...]]:
    """Reduce a repeat build to the stable regular file contract.

    Returns
    -------
    dict
        Device, inode, size and mtime by name.
    """
    return {
        p: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
        for p, s in snapshot.items()
        if stat.S_ISREG(s.st_mode)
    }


def _primary_dep_info(profile: Path, build: Build) -> set[Path]:
    """Exclude nested files from the top-level output rule.

    Returns
    -------
    set
        Possible dep-info names beside top-level compiler outputs.
    """
    return {
        Path(name).with_suffix(".d")
        for row in build.records
        for name in row["filenames"]
        if Path(name).parent == profile
        and Path(name).suffix in {"", ".so", ".a", ".rlib"}
    }


def _example_dep_info(profile: Path, build: Build) -> set[Path]:
    """Admit only non-test examples naming their own executable.

    Returns
    -------
    set
        Candidate dep-info names for examples in this profile.
    """
    paths: set[Path] = set()
    for row in build.records:
        if row["target"]["kind"] != ["example"] or row["profile"]["test"]:
            continue
        name = row["target"]["name"]
        example = profile / "examples" / name
        if example.parent != profile / "examples":
            continue
        if str(example) == row["executable"] and str(example) in row["filenames"]:
            paths.add(example.with_suffix(".d"))
    return paths


def dep_info(profile: Path, build: Build) -> dict[Path, str]:
    """Derive permitted dep-info names from this build's top-level outputs.

    Returns
    -------
    dict
        Existing dep-info paths and their expected contents.
    """
    paths = _primary_dep_info(profile, build)
    paths.update(_example_dep_info(profile, build))
    return {p: digest(p) for p in paths if p.is_file()}


@dataclasses.dataclass(frozen=True, slots=True)
class Fresh:
    """A local repeat pair's actual rewrites and the independent dep-info oracle."""

    rewrites: frozenset[Path]
    contents: dict[Path, str]
    identities: set[tuple]


def compare_pairs(profile: Path, initial: Fresh, recovered: Fresh) -> None:
    """Allow only observed timestamp variability on verified probe sidecars."""
    assert initial.identities == recovered.identities, "compiler identities changed"
    assert initial.contents == recovered.contents, "dep-info bytes changed"
    variable = {profile / name for name in ("examples/demo.d", "probe.d", "libprobe.d")}
    delta = initial.rewrites ^ recovered.rewrites
    assert delta <= variable & initial.contents.keys(), f"unpaired rewrite {delta}"


def _reported_binary(build: Build, profile: Path) -> bool:
    """Require the named non-test binary to have an actual reported executable.

    Returns
    -------
    bool
        Whether the binary was produced in this profile.
    """
    return any(
        row["target"]["kind"] == ["bin"]
        and row["target"]["name"] == "probe"
        and not row["profile"]["test"]
        and row["executable"] == str(profile / "probe")
        and row["executable"] in row["filenames"]
        for row in build.records
    )


def fresh_pair(
    builds: tuple[Build, Build],
    snapshots: tuple[FileMap, FileMap],
    dep: dict[Path, str],
    profile: Path,
) -> Fresh:
    """Check the pre- or post-clean no-change pair in isolation.

    Returns
    -------
    Fresh
        Independently qualified pair for cross-comparison.
    """
    initial, repeat = builds
    assert initial.identities() == repeat.identities(), "compiler identities changed"
    assert repeat.library(), "missing non-test library"
    assert all(row["fresh"] for row in repeat.records), "non-fresh repeat"
    assert all(_reported_binary(build, profile) for build in builds), (
        "missing non-test binary"
    )
    assert initial.products == repeat.products, "compiler output changed"
    before, after = map(_files, snapshots)
    assert before.keys() == after.keys(), "wrong removal set"
    changed = frozenset(p for p in before if before[p] != after[p])
    assert changed <= dep.keys(), f"unexpected rewrite {changed}"
    assert all(before[p][:3] == after[p][:3] for p in changed), "replaced file"
    assert dep == dep_info(profile, repeat), "dep-info bytes changed"
    note(
        fresh=len(repeat.records),
        rewritten=sorted(str(p.relative_to(profile)) for p in changed),
        dep_info={str(p.relative_to(profile)): d for p, d in dep.items()},
    )
    return Fresh(changed, dep, repeat.identities())
