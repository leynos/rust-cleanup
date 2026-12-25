"""Making room never reaches into what a build script generated."""

import typing as typ

import pytest
from removal_support import contents, record_order

from rust_cleanup.freeing import free_rebuildable_space

if typ.TYPE_CHECKING:
    from pathlib import Path

NAMES = ("fingerprint", ".fingerprint", "deps", "incremental", "build")
TRIPLES = ("", "x86_64-unknown-linux-gnu/")

# The unit's fingerprint and ``OUT_DIR``, below a profile.
LAYOUTS = {
    "legacy": (".fingerprint/pkg-0123/lib", "build/pkg-0123/out"),
    "per-unit": ("build/pkg/0123/fingerprint/run", "build/pkg/0123/out"),
    "package-named-build": (
        "build/build/0123/fingerprint/run",
        "build/build/0123/out",
    ),
}


def _write(target: Path, names: list[str]) -> None:
    """Create each file below ``target``."""
    for name in names:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_text(name, encoding="utf-8")


@pytest.mark.parametrize("profile", ["debug", "out"])
@pytest.mark.parametrize("triple", TRIPLES, ids=["host", "triple"])
@pytest.mark.parametrize("layout", LAYOUTS)
def test_generated_output_survives_making_room(
    tmp_path: Path, layout: str, triple: str, profile: str
) -> None:
    """Directory names a build script chose are not Cargo's to us."""
    fingerprint, out = LAYOUTS[layout]
    below = f"{triple}{profile}/"
    generated = [f"{below}{out}/{name}/generated.rs" for name in NAMES]
    _write(tmp_path, [below + fingerprint, *generated])

    free_rebuildable_space(tmp_path)

    assert contents(tmp_path) == set(generated), "only the fingerprint goes"


def test_the_profile_fingerprints_are_durably_gone_before_build_is_touched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The legacy layout's script reruns because ``.fingerprint`` is gone."""
    _write(
        tmp_path,
        ["debug/.fingerprint/a-1/lib", "debug/build/pkg/0123/fingerprint/run"],
    )
    log = record_order(tmp_path, monkeypatch)

    free_rebuildable_space(tmp_path)

    assert log.index(("sync", tmp_path / "debug")) < log.index((
        "delete",
        tmp_path / "debug/build/pkg/0123/fingerprint",
    )), f"wrong order: {log}"
