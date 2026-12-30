"""Host-free negative controls for the installed recovery comparators."""

import dataclasses
import json
import os
import typing as typ

import pytest
import test_installed_files as files
from hypothesis import given
from hypothesis import strategies as st
from test_installed_cargo_evidence import compare_pairs, dep_info, fresh_pair, parse

if typ.TYPE_CHECKING:
    from pathlib import Path

    from test_installed_cargo_evidence import Build, Row


def _probe(project: Path, kind: str) -> Row:
    """Synthesize a local compiler record, without starting any command.

    Returns
    -------
    dict
        A record referring to an actual owned source and output.
    """
    source = project / "src" / ("lib.rs" if kind == "lib" else "main.rs")
    source.parent.mkdir(exist_ok=True)
    source.touch()
    path = project / "target/debug" / ("libprobe.rlib" if kind == "lib" else "probe")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    return {
        "reason": "compiler-artifact",
        "package_id": f"path+{project.as_uri()}#probe@0.0.0",
        "target": {"kind": [kind], "name": "probe", "src_path": str(source)},
        "profile": {"test": False},
        "fresh": True,
        "filenames": [str(path)],
        "executable": str(path) if kind == "bin" else None,
    }


def _log(*records: Row) -> str:
    """Supply Cargo-shaped successes to the parser.

    Returns
    -------
    str
        One JSON object per line, including the final status.
    """
    complete = {"reason": "build-finished", "success": True}
    return "\n".join(json.dumps(r) for r in (*records, complete))


def test_freshness_requires_the_actual_probe(tmp_path: Path) -> None:
    """An unrelated fresh executable and a success marker prove no recovery."""
    other = _probe(tmp_path, "bin")
    other["target"]["name"] = "unrelated"
    with pytest.raises(AssertionError, match="probe library"):
        parse(_log(other), tmp_path / "target")


def test_an_incomplete_repeat_is_not_fresh(tmp_path: Path) -> None:
    """One non-fresh library invalidates an otherwise identical repeat."""
    target = tmp_path / "target"
    library = _probe(tmp_path, "lib")
    binary = _probe(tmp_path, "bin")
    good = parse(_log(library, binary), target)
    bad = parse(_log(library | {"fresh": False}, binary), target)
    with pytest.raises(AssertionError, match="non-fresh"):
        fresh_pair((good, bad), ({}, {}), {}, target / "debug")


def _rewrite(
    project: Path, filename: str
) -> tuple[Build, Path, files.FileMap, files.FileMap]:
    """Recreate a timestamp-only change beside a successful fresh pair.

    Returns
    -------
    tuple
        Fixture outputs and the two observations of a single output.
    """
    target = project / "target"
    build = parse(_log(_probe(project, "lib"), _probe(project, "bin")), target)
    name = target / "debug" / filename
    name.write_bytes(b"old")
    before = {name: name.stat()}
    os.utime(name, (1, 1))
    return build, name, before, {name: name.stat()}


def test_dep_info_is_tied_to_the_actual_profile_and_bytes(tmp_path: Path) -> None:
    """An allowed rewrite must retain its bytes, even if both pairs do it."""
    build, name, before, after = _rewrite(tmp_path, "probe.d")
    profile = name.parent
    allowed = dep_info(profile, build)
    assert allowed.keys() == {name}, allowed
    observed = fresh_pair((build, build), (before, after), allowed, profile)
    assert observed.rewrites == {name}, observed
    unchanged_pair = fresh_pair((build, build), (after, after), allowed, profile)
    assert unchanged_pair != observed, "one-sided rewrite went unnoticed"
    compare_pairs(profile, unchanged_pair, observed)
    unrelated = dataclasses.replace(
        observed, rewrites=frozenset({profile / "unknown.d"})
    )
    with pytest.raises(AssertionError, match="unpaired rewrite"):
        compare_pairs(profile, unchanged_pair, unrelated)
    unverified = dataclasses.replace(
        observed, rewrites=frozenset({profile / "libprobe.d"})
    )
    with pytest.raises(AssertionError, match="unpaired rewrite"):
        compare_pairs(profile, unchanged_pair, unverified)
    assert dataclasses.replace(observed, rewrites=frozenset()) == unchanged_pair, (
        observed
    )


def test_even_a_repeated_unrelated_rewrite_is_forbidden(tmp_path: Path) -> None:
    """Deriving allowed names from the observed delta would admit this mistake."""
    build, name, before, after = _rewrite(tmp_path, "unrelated.d")
    profile = name.parent
    with pytest.raises(AssertionError, match="unexpected rewrite"):
        fresh_pair((build, build), (before, after), dep_info(profile, build), profile)


@pytest.mark.parametrize("mistake", ["missed", "excess"])
def test_exact_deletion_includes_the_complement(tmp_path: Path, mistake: str) -> None:
    """An incomplete unlink or a lost retained sibling must fail comparison."""
    old = tmp_path / "old"
    kept = tmp_path / "kept"
    old.touch()
    kept.touch()
    before = {p: p.stat() for p in (old, kept)}
    expected = frozenset({old})
    files.unchanged(before, {kept: kept.stat()}, expected)
    with pytest.raises(AssertionError, match="wrong removal set"):
        files.unchanged(before, before if mistake == "missed" else {}, expected)


@given(
    names=st.sets(st.integers(min_value=0, max_value=10), min_size=2),
    marks=st.sets(st.integers(min_value=0, max_value=10)),
    repeat=st.sampled_from(("fresh", "stale", "missing", "wrong-profile")),
)
def test_recovery_needs_exact_effects_and_a_fresh_repeat(
    names: set[int],
    marks: set[int],
    repeat: str,
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """Any omitted or extra deletion and every defective repeat fails independently."""
    project = tmp_path_factory.mktemp("paired")
    before = {}
    for key in names:
        path = project / str(key)
        path.touch()
        before[path] = path.stat()
    removed = frozenset(project / str(k) for k in names & marks)
    after = {path: value for path, value in before.items() if path not in removed}
    files.unchanged(before, after, removed)
    changed = removed.symmetric_difference({project / str(min(names))})
    with pytest.raises(AssertionError, match="wrong removal set"):
        files.unchanged(before, after, changed)

    _verify_repeat(project, after, repeat)


def _verify_repeat(project: Path, after: files.FileMap, repeat: str) -> None:
    """Require the same compiler identities and a fresh real library row."""
    target = project / "target"
    library = _probe(project, "lib")
    binary = _probe(project, "bin")
    good = parse(_log(library, binary), target)
    if repeat == "missing":
        with pytest.raises(AssertionError, match="no compiler output"):
            parse(_log(), target)
        return
    candidate = library | {"fresh": repeat != "stale"}
    if repeat == "wrong-profile":
        candidate["filenames"] = binary["filenames"]
    next_build = parse(_log(candidate, binary), target)
    if repeat == "fresh":
        assert (
            fresh_pair(
                (good, next_build), (after, after), {}, target / "debug"
            ).identities
            == good.identities()
        ), "fresh identities changed"
        return
    reason = "compiler identities changed" if repeat == "wrong-profile" else "non-fresh"
    with pytest.raises(AssertionError, match=reason):
        fresh_pair((good, next_build), (after, after), {}, target / "debug")


def test_rewrite_permission_does_not_transfer_between_cases(tmp_path: Path) -> None:
    """A previous workspace's dep-info names cannot authorize this rewrite."""
    (tmp_path / "old").mkdir()
    (tmp_path / "new").mkdir()
    original, name, _, _ = _rewrite(tmp_path / "old", "probe.d")
    allowed = dep_info(name.parent, original)
    build, new, before, after = _rewrite(tmp_path / "new", "probe.d")
    with pytest.raises(AssertionError, match="unexpected rewrite"):
        fresh_pair((build, build), (before, after), allowed, new.parent)


def _example_records(project: Path, demo: Path) -> tuple[Build, Build]:
    """Issue otherwise identical logs with and without the protected example.

    Returns
    -------
    tuple
        A baseline and the matching example-bearing build.
    """
    target = project / "target"
    library = _probe(project, "lib")
    binary = _probe(project, "bin")
    example = binary | {
        "target": binary["target"] | {"name": "demo", "kind": ["example"]},
        "filenames": [str(demo)],
        "executable": str(demo),
    }
    return parse(_log(library, binary), target), parse(
        _log(library, binary, example), target
    )


def test_example_dep_info_needs_its_own_executable(tmp_path: Path) -> None:
    """An unrelated demo.d must fail even beside another recognized executable."""
    profile = tmp_path / "target/debug"
    demo = profile / "examples/demo"
    demo.parent.mkdir(parents=True)
    demo.write_bytes(b"demo")
    sidecar = demo.with_suffix(".d")
    sidecar.write_bytes(b"dependencies")
    unrelated, observed = _example_records(tmp_path, demo)
    before = {p: p.stat() for p in (demo, sidecar)}
    os.utime(sidecar, (1, 1))
    after = {p: p.stat() for p in (demo, sidecar)}
    with pytest.raises(AssertionError, match="unexpected rewrite"):
        fresh_pair(
            (unrelated, unrelated),
            (before, after),
            dep_info(profile, unrelated),
            profile,
        )
    allowed = dep_info(profile, observed)
    assert set(allowed) == {sidecar}, allowed
    assert fresh_pair(
        (observed, observed), (before, after), allowed, profile
    ).rewrites == {sidecar}, "missing paired example rewrite"


def test_changed_executable_cannot_hide_behind_metadata(tmp_path: Path) -> None:
    """Changing only executable bytes must disqualify the fresh pair."""
    target = tmp_path / "target"
    library = _probe(tmp_path, "lib")
    binary = _probe(tmp_path, "bin")
    output = target / "debug/probe"
    output.write_bytes(b"old")
    original = output.stat()
    first = parse(_log(library, binary), target)
    output.write_bytes(b"new")
    os.utime(output, ns=(original.st_atime_ns, original.st_mtime_ns))
    second = parse(_log(library, binary), target)
    with pytest.raises(AssertionError, match="compiler output changed"):
        fresh_pair(
            (first, second),
            ({output: original}, {output: output.stat()}),
            {},
            target / "debug",
        )


@pytest.mark.parametrize("change", ["contents", "inode"])
def test_only_timestamp_changes_are_allowed(tmp_path: Path, change: str) -> None:
    """Changing either the bytes or the identity invalidates the sidecar."""
    build, name, before, _ = _rewrite(tmp_path, "probe.d")
    profile = name.parent
    allowed = dep_info(profile, build)
    if change == "contents":
        name.write_bytes(b"new")
        reason = "dep-info bytes changed"
    else:
        replacement = profile / "replacement"
        replacement.write_bytes(name.read_bytes())
        replacement.replace(name)
        reason = "replaced file"
    with pytest.raises(AssertionError, match=reason):
        fresh_pair((build, build), (before, {name: name.stat()}), allowed, profile)


def test_missing_reported_executable_disqualifies_the_pair(tmp_path: Path) -> None:
    """Unknown binary provenance cannot grant its top-level rewrite allowance."""
    library = _probe(tmp_path, "lib")
    binary = _probe(tmp_path, "bin") | {"executable": None}
    target = tmp_path / "target"
    build = parse(_log(library, binary), target)
    with pytest.raises(AssertionError, match="missing non-test binary"):
        fresh_pair((build, build), ({}, {}), {}, target / "debug")
