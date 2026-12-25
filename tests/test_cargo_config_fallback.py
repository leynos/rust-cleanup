"""Contracts for what is held besides the directories ``--config`` names."""

import stat
import typing as typ

import cargo_resolution_support as support
import pytest

from rust_cleanup import cargo_dirs
from rust_cleanup.cargo_dirs import build_lease_units, resolve_build_directories
from rust_cleanup.lease_identity import LeaseIdentityError

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def test_without_a_manifest_there_is_no_fallback(tmp_path: Path) -> None:
    """Only ``--config`` names a directory, so only it is held."""
    words = ("cargo", "build", "--config", "build.target-dir='named'")

    units = build_lease_units(tmp_path, words, support.cargo_environment(tmp_path))

    assert tmp_path / "named" in units, "the named directory was not leased"
    assert tmp_path / "target" not in units, "a fallback was invented"


def test_an_overridden_template_still_leaves_the_build_leased(tmp_path: Path) -> None:
    """Cargo ignores the file's template; the usual target is still held."""
    workspace = support.make_workspace(tmp_path / "ws")
    support.write_config(workspace, "build.build-dir = '{cargo-cache-home}/x'\n")
    words = ("cargo", "build", "--config", "build.build-dir='{workspace-root}/i'")
    environment = support.cargo_environment(tmp_path)

    units = build_lease_units(workspace, words, environment)

    assert {workspace / "i", workspace / "target"} <= set(units), "too few"
    with pytest.raises(LeaseIdentityError, match="template"):
        build_lease_units(workspace, ("cargo", "build"), environment)


def test_an_overridden_link_loop_still_leaves_the_build_leased(
    tmp_path: Path,
) -> None:
    """A ``target-dir`` Cargo will not use cannot stop the build."""
    workspace = support.make_workspace(tmp_path / "ws")
    (workspace / "loop").symlink_to("loop")
    support.write_config(workspace, "build.target-dir = 'loop/out'\n")
    words = ("cargo", "build", "--config", "build.target-dir='named'")

    units = build_lease_units(workspace, words, support.cargo_environment(tmp_path))

    assert workspace / "named" in units, "the named directory was not leased"


def test_any_other_failure_of_the_fallback_propagates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A configuration that stops being readable between reads is refused."""
    workspace = support.make_workspace(tmp_path / "ws")
    real = cargo_dirs._configured_value
    reads: list[int] = []

    def failing_the_second_read(
        cwd: Path, environment: cabc.Mapping[str, str]
    ) -> object:
        """Read once, then fail.

        Returns
        -------
        object
            The first reading.

        Raises
        ------
        LeaseIdentityError
            From the second read on.
        """
        reads.append(1)
        if len(reads) > 1:
            msg = "cannot read Cargo configuration"
            raise LeaseIdentityError(msg)
        return real(cwd, environment)

    monkeypatch.setattr(cargo_dirs, "_configured_value", failing_the_second_read)
    words = ("cargo", "build", "--config", "build.target-dir='named'")

    with pytest.raises(LeaseIdentityError, match="cannot read"):
        build_lease_units(workspace, words, support.cargo_environment(tmp_path))


def _tree(root: Path) -> dict[str, tuple[int, int, int, int]]:
    """Read every entry's mode, size, and modification and change times.

    Returns
    -------
    dict[str, tuple[int, int, int, int]]
        By path; a link is read, not followed.
    """
    found = {str(path): path.lstat() for path in (root, *root.rglob("*"))}
    return {
        path: (
            stat.S_IMODE(seen.st_mode),
            seen.st_size,
            seen.st_mtime_ns,
            seen.st_ctime_ns,
        )
        for path, seen in found.items()
    }


@pytest.mark.parametrize("resolve", [resolve_build_directories, build_lease_units])
def test_resolving_changes_nothing(
    tmp_path: Path, resolve: cabc.Callable[..., object]
) -> None:
    """Reading ``--config`` creates, changes and removes no entry."""
    workspace = support.make_workspace(tmp_path / "ws")
    support.write_config(workspace, "build.target-dir = 'from-file'\n")
    (workspace / "c.toml").write_text("build.build-dir = 'intermediate'\n", "utf-8")
    words = ("cargo", "build", "--config", "c.toml")
    words += ("--config", "build.target-dir='named'")
    before = _tree(tmp_path)

    resolve(workspace, words, support.cargo_environment(tmp_path))

    assert _tree(tmp_path) == before, "resolution touched the tree"
