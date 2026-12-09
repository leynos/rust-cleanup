"""Contracts for the positive evidence that admits unmarked Cargo output.

An unmarked candidate must hold ``.rustc_info.json`` as a regular file and a
Cargo profile that does not pass through a checkout. These contracts extend
the discovery cases in :mod:`test_cargo_discovery`.
"""

import typing as typ

from test_cargo_discovery import _CARGO_LOCK, _profile, _reasons

from rust_cleanup import TARGET_DIR
from rust_cleanup.discovery import scan_target_dirs

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_a_rustc_info_directory_is_not_evidence(tmp_path: Path) -> None:
    """A directory merely named like Cargo's metadata is not evidence."""
    lookalike = tmp_path / TARGET_DIR
    lookalike.mkdir()
    (lookalike / ".rustc_info.json").mkdir()
    _profile(lookalike, "debug", artefacts=(_CARGO_LOCK, "deps"))

    scan = scan_target_dirs(tmp_path)

    assert not scan.targets, "a metadata directory was accepted as evidence"
    assert _reasons(scan) == {lookalike: "unmarked-no-evidence"}, (
        "the metadata directory was not declined with its fixed reason"
    )


def test_a_nested_source_tree_does_not_supply_profile_evidence(
    tmp_path: Path,
) -> None:
    """A checkout that contains a build directory is not disposable output."""
    outer = tmp_path / TARGET_DIR
    outer.mkdir()
    (outer / ".rustc_info.json").touch()
    crate = outer / "crate"
    _profile(crate, "build", artefacts=(_CARGO_LOCK,))
    (crate / "Cargo.toml").write_text("[package]\n", encoding="utf-8")

    scan = scan_target_dirs(tmp_path)

    assert not scan.targets, "a nested source tree supplied profile evidence"
    assert _reasons(scan).get(outer) == "lookalike", (
        "the parent was not declined as a lookalike"
    )
