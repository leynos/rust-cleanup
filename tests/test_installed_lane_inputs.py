"""Bind exported installed-candidate inputs to their exact archive bytes.

These controls exercise installed_lane_inputs archive validation and retained
file manifests, independently of subject installation. Changed or unsupported
members must not become accepted build provenance.
"""

import io
import tarfile
import typing as typ

import installed_lane_inputs as inputs
import pytest

if typ.TYPE_CHECKING:
    from pathlib import Path


def _archive(path: Path, names: list[str], *, link: bool = False) -> None:
    """Write harmless controlled archive records.

    For example, the link control has no executable content or external target.
    """
    with tarfile.open(path, "w") as output:
        for name in names:
            info = tarfile.TarInfo(name)
            info.size = 4
            if link:
                info.type = tarfile.SYMTYPE
                info.linkname = "../sentinel"
                info.size = 0
            output.addfile(info, io.BytesIO(b"data") if not link else None)


def test_closed_export_excludes_unlisted_working_files(tmp_path: Path) -> None:
    """Only archived committed inputs reach the fresh build source."""
    archive = tmp_path / "source.tar"
    _archive(archive, ["pyproject.toml", "rust_cleanup/__init__.py"])
    (tmp_path / "ignored-build-input").write_bytes(b"not committed")
    export = tmp_path / "source"
    manifest = inputs.unpack(archive, export)
    assert set(manifest) == {"pyproject.toml", "rust_cleanup/__init__.py"}, (
        "Only archived committed inputs reach the fresh build source"
    )
    assert not (export / "ignored-build-input").exists(), (
        "Only archived committed inputs reach the fresh build source"
    )
    inputs.verify(export, manifest)
    (export / "pyproject.toml").write_bytes(b"edit")
    with pytest.raises(ValueError, match="changed committed input"):
        inputs.verify(export, manifest)


@pytest.mark.parametrize(
    "names", [["../outside"], ["/absolute"], ["same", "same"], ["a/../outside"]]
)
def test_unsafe_paths_refuse_before_export_mutation(
    tmp_path: Path, names: list[str]
) -> None:
    """Neither canonicalization nor repeated entries can widen the closed export."""
    archive = tmp_path / "source.tar"
    _archive(archive, names)
    export = tmp_path / "source"
    with pytest.raises(ValueError, match="input path"):
        inputs.unpack(archive, export)
    assert not export.exists(), (
        "Neither canonicalization nor repeated entries can widen the closed export"
    )


def test_links_are_refused_before_any_export_file_is_created(tmp_path: Path) -> None:
    """A link cannot import ignored or foreign data into a committed build."""
    archive = tmp_path / "source.tar"
    _archive(archive, ["link"], link=True)
    with tarfile.open(archive) as source:
        assert source.getmember("link").linkname == "../sentinel", (
            "link control lost its foreign target"
        )
    with pytest.raises(ValueError, match="input kind"):
        inputs.unpack(archive, tmp_path / "source")
    assert not (tmp_path / "source").exists(), (
        "A link cannot import ignored or foreign data into a committed build"
    )


def test_existing_export_is_preserved_instead_of_reused(tmp_path: Path) -> None:
    """A prior or substituted source tree is not deleted to make the lane pass."""
    archive = tmp_path / "source.tar"
    _archive(archive, ["file"])
    export = tmp_path / "source"
    export.mkdir()
    sentinel = export / "sentinel"
    sentinel.write_bytes(b"retained")
    with pytest.raises(ValueError, match="already exists"):
        inputs.unpack(archive, export)
    assert sentinel.read_bytes() == b"retained", (
        "A prior or substituted source tree is not deleted to make the lane pass"
    )


def test_export_cannot_be_redirected_outside_the_owned_stage(tmp_path: Path) -> None:
    """An alternate parent fails before any directory creation."""
    archive = tmp_path / "source.tar"
    _archive(archive, ["file"])
    destination = tmp_path / "elsewhere" / "source"
    with pytest.raises(ValueError, match="escaped its stage"):
        inputs.unpack(archive, destination)
    assert not destination.parent.exists(), (
        "An alternate parent fails before any directory creation"
    )


def test_equal_bytes_through_a_replaced_parent_are_not_original_inputs(
    tmp_path: Path,
) -> None:
    """Post-build verification refuses a parent link even when hashes still match."""
    archive = tmp_path / "source.tar"
    _archive(archive, ["package/file"])
    export = tmp_path / "source"
    manifest = inputs.unpack(archive, export)
    (export / "package").rename(tmp_path / "replacement")
    (export / "package").symlink_to(tmp_path / "replacement", target_is_directory=True)
    with pytest.raises(ValueError, match="redirected committed input"):
        inputs.verify(export, manifest)
    assert (tmp_path / "replacement/file").read_bytes() == b"data", (
        "Post-build verification refuses a parent link even when hashes still match"
    )
